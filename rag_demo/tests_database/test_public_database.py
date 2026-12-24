"""Real PostgreSQL + pgvector checks for the hosted demo's SQL and isolation.

RAG_TEST_ADMIN_URL must point at a throwaway server's superuser database. The
test creates its own database there and drops it again. Gemini is not called.
"""
from dataclasses import replace
import os
from pathlib import Path
import secrets
import time
import unittest

import psycopg
from psycopg import conninfo, errors, sql

from rag_demo.auth import token_hash
from rag_demo.pipeline import Chunk
from rag_demo.hosted.repository import SAMPLE_OWNER, LimitReached, PublicRepository
from rag_demo.hosted.settings import PublicSettings

ADMIN = os.environ["RAG_TEST_ADMIN_URL"]
ROOT = Path(__file__).resolve().parents[1]


def vector(position):
    return [1.0 if index == position else 0.0 for index in range(768)]


class PublicDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name, password = "rag_test_" + secrets.token_hex(6), secrets.token_hex(12)
        cls.admin = psycopg.connect(ADMIN, autocommit=True)
        if not cls.admin.execute("SELECT 1 FROM pg_roles WHERE rolname = 'rag_app'").fetchone():
            cls.admin.execute("CREATE ROLE rag_app")
        cls.admin.execute(sql.SQL("ALTER ROLE rag_app LOGIN NOBYPASSRLS PASSWORD {}").format(sql.Literal(password)))
        cls.admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(cls.name)))
        cls.owner_url = conninfo.make_conninfo(ADMIN, dbname=cls.name)
        with psycopg.connect(cls.owner_url) as conn:
            conn.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
            conn.execute((ROOT / "hosted" / "schema_public.sql").read_text(encoding="utf-8"))
        url = conninfo.make_conninfo(ADMIN, dbname=cls.name, user="rag_app", password=password)
        cls.repo = PublicRepository(replace(PublicSettings(), database_url=url))

    @classmethod
    def tearDownClass(cls):
        cls.admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(cls.name)))
        cls.admin.close()

    def visitor(self, lifetime=600):
        return self.repo.create_visitor(token_hash(secrets.token_urlsafe(8)), int(time.time()) + lifetime)

    def add(self, owner, position=0, text="A passage."):
        return self.repo.add_document(owner, "note.txt", [Chunk(text, 1, 0)], [vector(position)])["id"]

    def test_search_returns_only_the_owners_closest_passages(self):
        first, second = self.visitor(), self.visitor()
        self.add(first, 0, "first"); self.add(first, 1, "other"); self.add(second, 0, "second")
        found = self.repo.search(first, vector(0), None, 5, 0.5)
        self.assertEqual([(row["text"], round(row["score"], 3)) for row in found], [("first", 1.0)])

    def test_row_level_security_blocks_a_query_without_an_owner_filter(self):
        first, second = self.visitor(), self.visitor()
        self.add(first)
        for owner, expected in [(first, 1), (second, 0), (None, 0)]:
            with self.repo.connection(owner) as conn:
                self.assertEqual(conn.execute("SELECT count(*) AS n FROM rag_demo.chunks").fetchone()["n"], expected)

    def test_expired_visitors_are_removed_with_their_files_and_nothing_else(self):
        kept, sample = self.visitor(), self.add(SAMPLE_OWNER)
        self.add(kept)
        gone = self.visitor(lifetime=-1)
        self.add(gone)
        self.assertGreaterEqual(self.repo.purge(), 1)
        with psycopg.connect(self.owner_url) as conn:
            left = {str(row[0]) for row in conn.execute("SELECT id FROM rag_demo.accounts")}
            owners = {str(row[0]) for row in conn.execute("SELECT DISTINCT owner_id FROM rag_demo.chunks")}
        self.assertNotIn(gone, left | owners)
        self.assertLessEqual({kept, SAMPLE_OWNER}, left & owners)
        self.assertTrue(self.repo.delete_document(SAMPLE_OWNER, sample))

    def test_daily_limits_count_all_or_nothing(self):
        shared, visitor = "t" + secrets.token_hex(4), "v" + secrets.token_hex(4)
        self.repo.consume([(visitor, 1), (shared, 5)])
        with self.assertRaises(LimitReached):
            self.repo.consume([(shared, 5), (visitor, 1)])
        self.assertEqual(self.repo.used_today([shared, visitor, "unused"]), [1, 1, 0])
        with self.assertRaises(LimitReached):
            self.repo.consume([("zero", 0)])

    def test_app_role_cannot_delete_accounts_or_reset_limits(self):
        for statement in ("DELETE FROM rag_demo.accounts", "DELETE FROM rag_demo.usage", "DROP TABLE rag_demo.usage"):
            with self.subTest(statement=statement), self.assertRaises(errors.InsufficientPrivilege), \
                    self.repo.connection() as conn:
                conn.execute(statement)

    def test_only_one_instance_holds_the_sample_lock(self):
        with self.repo.seed_lock() as first, self.repo.seed_lock() as second:
            self.assertEqual((first, second), (True, False))


if __name__ == "__main__":
    unittest.main()
