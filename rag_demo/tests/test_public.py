"""Offline checks for the hosted demo: visitors, limits, uploads and error messages."""
from contextlib import contextmanager
from dataclasses import replace
import json
from pathlib import Path
import time
import unittest
from unittest.mock import MagicMock, patch
import uuid

from fastapi.testclient import TestClient
import httpx

from rag_demo.pipeline import GeminiProvider, ProviderBusy, ProviderUnavailable, chunk_pages, extract_pages
from rag_demo.public.app import create_public_app
from rag_demo.public.repository import SAMPLE_OWNER, LimitReached
from rag_demo.public.service import SAMPLES, PublicService
from rag_demo.public.settings import PublicSettings, from_environment, validate_hosted_database
from rag_demo.tests.fakes import MemoryRepository, SyntheticProvider

SETTINGS = PublicSettings(dimensions=128, database_url="postgresql://rag_app:synthetic@db.neon.tech/rag_public_demo")
URL = "https://demo.example"


class MemoryPublicRepository(MemoryRepository):
    def __init__(self, settings):
        super().__init__(settings)
        self.usage = {}

    def create_visitor(self, digest, expires):
        owner = str(uuid.uuid4())
        self.create_session(owner, digest, expires)
        return owner

    def purge(self):
        return 0

    def consume(self, limits):
        for scope, limit in limits:
            if self.usage.get(scope, 0) >= limit:
                raise LimitReached(scope)
        for scope, _ in limits:
            self.usage[scope] = self.usage.get(scope, 0) + 1

    def used_today(self, scopes):
        return [self.usage.get(scope, 0) for scope in scopes]

    @contextmanager
    def seed_lock(self):
        yield True


class BatchProvider(SyntheticProvider):
    def embed_documents(self, texts):
        return [self.embed(text) for text in texts]


class PublicApiTests(unittest.TestCase):
    def setUp(self):
        self.start(SETTINGS)

    def start(self, settings):
        self.repo, self.provider = MemoryPublicRepository(settings), BatchProvider()
        self.client = TestClient(create_public_app(settings, self.repo, self.provider), base_url=URL,
                                 raise_server_exceptions=False)

    def visit(self, address="203.0.113.1"):
        network = {"x-vercel-forwarded-for": address}
        response = self.client.post("/rag/session", headers=network)
        self.assertEqual(response.status_code, 201)
        return network | {"Authorization": "Bearer " + response.json()["token"]}

    def upload(self, headers, text=b"My insurance note.", name="note.txt", **extra):
        return self.client.post("/rag/documents", params={"filename": name}, content=text,
                                headers=headers | {"Content-Type": "text/plain", "X-Upload-Consent": "true"} | extra)

    def ask(self, headers, source="samples", question="What does the insurance cover?"):
        return self.client.post("/rag/ask", headers=headers, json={"question": question, "source": source})

    def test_everything_except_status_and_cleanup_needs_a_session(self):
        for method, path in [("GET", "/rag/samples"), ("GET", "/rag/documents"), ("POST", "/rag/ask"),
                             ("POST", "/rag/documents?filename=x.txt"), ("DELETE", f"/rag/documents/{uuid.uuid4()}")]:
            body = {"question": "insurance?", "source": "samples"} if path == "/rag/ask" else None
            self.assertEqual(self.client.request(method, path, json=body).status_code, 401, path)

    def test_samples_are_indexed_once_and_answer_with_scores(self):
        visitor = self.visit()
        names = {d["filename"] for d in self.client.get("/rag/samples", headers=visitor).json()["documents"]}
        self.assertEqual(names, {path.name for path in SAMPLES.glob("*.pdf")})
        with patch.object(self.provider, "embed_documents") as embed:
            self.client.get("/rag/samples", headers=visitor)
            embed.assert_not_called()
        answer = self.ask(visitor).json()
        self.assertFalse(answer["abstained"])
        self.assertTrue(answer["retrieval"][0]["used"])
        self.assertEqual(answer["questions_left"], SETTINGS.questions_per_visitor - 1)

    def test_weak_matches_are_shown_but_never_reach_the_model(self):
        visitor = self.visit()
        self.upload(visitor)
        answer = self.ask(visitor, "mine", "How fast do planets move?").json()
        self.assertTrue(answer["abstained"])
        self.assertEqual(self.provider.answer_calls, 0)
        self.assertFalse(any(item["used"] for item in answer["retrieval"]))

    def test_visitors_cannot_see_ask_or_delete_each_others_files(self):
        first, second = self.visit(), self.visit("203.0.113.2")
        document = self.upload(first).json()["id"]
        self.assertEqual(self.client.get("/rag/documents", headers=second).json()["documents"], [])
        self.assertEqual(self.ask(second, "mine").status_code, 409)
        self.assertEqual(self.client.delete(f"/rag/documents/{document}", headers=second).status_code, 404)
        self.assertFalse(self.ask(first, "mine").json()["abstained"])
        self.assertEqual(self.client.delete(f"/rag/documents/{document}", headers=first).status_code, 200)

    def test_visitors_cannot_delete_samples(self):
        visitor = self.visit()
        sample = self.client.get("/rag/samples", headers=visitor).json()["documents"][0]["id"]
        self.assertEqual(self.client.delete(f"/rag/documents/{sample}", headers=visitor).status_code, 404)

    def test_upload_needs_consent_and_a_supported_file(self):
        visitor = self.visit()
        self.assertEqual(self.upload(visitor, **{"X-Upload-Consent": "false"}).status_code, 400)
        self.assertEqual(self.upload(visitor, name="x.exe").status_code, 422)
        too_long = self.upload(visitor, b"insurance " * 9000)
        self.assertEqual(too_long.status_code, 422)
        self.assertIn("too long", too_long.json()["detail"])
        self.assertEqual(self.repo.documents, {})

    def test_document_limit_is_checked_before_a_daily_upload_is_used(self):
        self.start(replace(SETTINGS, max_documents=1))
        visitor = self.visit()
        self.assertEqual(self.upload(visitor).status_code, 201)
        response = self.upload(visitor)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.repo.usage["uploads"], 1)

    def test_visitor_and_shared_daily_limits(self):
        self.start(replace(SETTINGS, questions_per_visitor=1, questions_per_day=2))
        first, second, third = (self.visit(f"203.0.113.{n}") for n in (1, 2, 3))
        self.client.get("/rag/samples", headers=first)
        self.assertEqual(self.ask(first).status_code, 200)
        again = self.ask(first)
        self.assertEqual(again.status_code, 429); self.assertIn("You have used", again.json()["detail"])
        self.assertEqual(self.ask(second).status_code, 200)
        full = self.ask(third)
        self.assertEqual(full.status_code, 429); self.assertIn("The demo has answered", full.json()["detail"])

    def test_a_new_session_does_not_reset_the_visitor_limit(self):
        self.start(replace(SETTINGS, questions_per_visitor=1))
        self.client.get("/rag/samples", headers=self.visit())
        self.assertEqual(self.ask(self.visit()).status_code, 200)
        self.assertEqual(self.ask(self.visit()).status_code, 429)

    def test_network_addresses_are_not_stored(self):
        self.visit("203.0.113.77")
        self.assertNotIn("203.0.113.77", json.dumps(self.repo.usage))

    def test_other_origins_are_refused(self):
        self.assertEqual(self.client.post("/rag/session", headers={"Origin": "https://other.example"}).status_code, 403)
        self.assertEqual(self.client.post("/rag/session", headers={"Origin": URL}).status_code, 201)

    def test_provider_failures_are_explained_without_details(self):
        visitor = self.visit()
        self.client.get("/rag/samples", headers=visitor)
        for failure, text in [(ProviderBusy("private"), "quota is busy"), (ProviderUnavailable("private"), "did not respond"),
                              (RuntimeError("private"), "temporarily unavailable")]:
            self.provider.embed = MagicMock(side_effect=failure)
            response = self.ask(visitor)
            self.assertEqual(response.status_code, 503)
            self.assertIn(text, response.json()["detail"]); self.assertNotIn("private", response.text)

    def test_expired_session_is_refused(self):
        visitor = self.visit()
        self.repo.sessions = {digest: (owner, int(time.time()) - 1) for digest, (owner, _) in self.repo.sessions.items()}
        self.assertEqual(self.client.get("/rag/documents", headers=visitor).status_code, 401)

    def test_unconfigured_app_answers_503(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(TestClient(create_public_app(), base_url=URL).get("/rag/status").status_code, 503)


class PublicSettingsTests(unittest.TestCase):
    def test_only_the_dedicated_hosted_database_is_accepted(self):
        good = "postgresql://rag_app:synthetic@ep-x-pooler.ap-southeast-1.aws.neon.tech/rag_public_demo?sslmode=require"
        self.assertEqual(validate_hosted_database(good), good)
        for bad in [good.replace("rag_app", "neondb_owner"), good.replace("/rag_public_demo", "/neondb"),
                    good.replace("neon.tech", "neon.tech.example"), good.replace("?sslmode=require", ""),
                    good + "&host=elsewhere.example", good.replace(":synthetic", ""), ""]:
            with self.subTest(url=bad), self.assertRaises(ValueError):
                validate_hosted_database(bad)

    def test_limits_can_be_changed_from_the_environment(self):
        environment = {"RAG_PUBLIC_DATABASE_URL": "postgresql://rag_app:s@x.neon.tech/rag_public_demo?sslmode=require",
                       "RAG_PUBLIC_QUESTIONS_PER_DAY": "7", "RAG_PUBLIC_MIN_SCORE": "0.6"}
        with patch.dict("os.environ", environment, clear=True):
            settings = from_environment()
        self.assertEqual((settings.questions_per_day, settings.min_score), (7, 0.6))


class BatchEmbeddingTests(unittest.TestCase):
    def test_batch_request_and_response_count(self):
        transport = MagicMock(return_value={"embeddings": [{"values": [1.0] * 128}] * 2})
        provider = GeminiProvider(SETTINGS, transport)
        self.assertEqual(len(provider.embed_documents(["one", "two"])), 2)
        _, operation, body = transport.call_args.args
        self.assertEqual(operation, "batchEmbedContents")
        self.assertEqual({item["taskType"] for item in body["requests"]}, {"RETRIEVAL_DOCUMENT"})
        with self.assertRaises(ProviderUnavailable):
            provider.embed_documents(["one", "two", "three"])

    def test_quota_errors_are_distinguished(self):
        provider = GeminiProvider(replace(SETTINGS, api_key="synthetic"))
        for status, expected in [(429, ProviderBusy), (500, ProviderUnavailable)]:
            response = httpx.Response(status, request=httpx.Request("POST", "https://example.invalid"))
            with patch("httpx.Client.post", return_value=response), self.assertLogs("rag_demo.pipeline", "WARNING"), \
                    self.assertRaises(ProviderUnavailable) as failure:
                provider.embed("x")
            self.assertIs(type(failure.exception), expected)

    def test_sample_documents_fit_the_public_limits(self):
        for path in SAMPLES.glob("*.pdf"):
            chunks = chunk_pages(extract_pages(path.name, "application/pdf", path.read_bytes(), SETTINGS), SETTINGS)
            self.assertEqual({chunk.page for chunk in chunks}, {1, 2, 3})
