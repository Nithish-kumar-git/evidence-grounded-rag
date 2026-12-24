"""Hosted API. Visitors get an anonymous, short-lived session instead of an account."""
import hashlib
import hmac
import logging
import secrets
import time
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from ..app import BodyLimit
from ..auth import token_hash
from ..pipeline import GeminiProvider, InvalidDocument, ProviderBusy, ProviderUnavailable
from ..repository import Conflict
from .repository import SAMPLE_OWNER, LimitReached, PublicRepository
from .service import PublicService
from .settings import from_environment

logger = logging.getLogger(__name__)

LIMIT_MESSAGES = {
    "questions": "The demo has answered all the questions it can today. It resets at midnight Pacific time.",
    "uploads": "The demo has accepted all the uploads it can today. The sample documents still work.",
    "sessions": "The demo is full for today. It resets at midnight Pacific time.",
}
VISITOR_MESSAGES = {
    "questions": "You have used all your questions for today. They reset at midnight Pacific time.",
    "uploads": "You have used all your uploads for today. The sample documents still work.",
    "sessions": "Too many visits from this network today. They reset at midnight Pacific time.",
}
BUSY = "The free AI quota is busy right now. Wait a minute and try again."
UNAVAILABLE = "The AI service did not respond. Try again in a moment."


class PublicQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=500)
    source: Literal["samples", "mine"]


def create_public_app(settings=None, repository=None, provider=None):
    configuration_error = False
    if settings is None:
        try:
            settings = from_environment()
        except (ValueError, TypeError):
            configuration_error = True
    repo = service = None
    if settings:
        repo = repository or PublicRepository(settings)
        service = PublicService(repo, provider or GeminiProvider(settings), settings)
        visitor_key = hashlib.sha256(b"visitor-limits:" + settings.database_url.encode()).digest()
    app = FastAPI(title="Evidence Grounded RAG", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(BodyLimit, limit=settings.max_bytes if settings else 2 * 1024 * 1024)
    bearer = HTTPBearer(auto_error=False)

    @app.middleware("http")
    async def same_origin(request, call_next):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Origin not allowed"}, 403)
        if configuration_error:
            return JSONResponse({"detail": "The demo is not configured yet."}, 503)
        try:
            response = await call_next(request)
        except Exception as error:
            # Type only: messages can contain connection details or document text.
            logger.error("%s %s failed: %s", request.method, request.url.path, type(error).__name__)
            response = JSONResponse({"detail": "The demo is temporarily unavailable. Try again in a moment."}, 503)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        return JSONResponse({"detail": "That request is not valid. Questions can be up to 500 characters."}, 422)

    @app.exception_handler(ProviderUnavailable)
    async def provider_unavailable(request, error):
        busy = isinstance(error, ProviderBusy)
        return JSONResponse({"detail": BUSY if busy else UNAVAILABLE}, 503)

    @app.exception_handler(LimitReached)
    async def limit_reached(request, error):
        name, _, visitor = str(error).partition(":")
        return JSONResponse({"detail": (VISITOR_MESSAGES if visitor else LIMIT_MESSAGES)[name]}, 429)

    @app.exception_handler(Conflict)
    async def conflict(request, error):
        return JSONResponse({"detail": str(error)}, 409)

    @app.exception_handler(InvalidDocument)
    async def invalid_document(request, error):
        return JSONResponse({"detail": str(error)}, 422)

    def owner(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if credentials and len(credentials.credentials) <= 128:
            identity = repo.session_owner(token_hash(credentials.credentials), int(time.time()))
            if identity:
                return identity
        raise HTTPException(401, "Your session has ended. Reload the page to start a new one.")

    def scopes(request, name):
        """The shared counter and this visitor's counter. No address is stored."""
        # Vercel sets this header itself; a value sent by the client is replaced.
        address = request.headers.get("x-vercel-forwarded-for") or (request.client.host if request.client else "local")
        day = time.strftime("%Y-%m-%d", time.gmtime())
        digest = hmac.new(visitor_key, f"{day}|{address}".encode(), hashlib.sha256).hexdigest()[:32]
        return name, f"{name}:{digest}"

    def count(request, name):
        shared, visitor = scopes(request, name)
        repo.consume([(visitor, getattr(settings, name + "_per_visitor")), (shared, getattr(settings, name + "_per_day"))])

    def questions_left(request):
        shared, visitor = scopes(request, "questions")
        used_shared, used_visitor = repo.used_today([shared, visitor])
        return max(0, min(settings.questions_per_day - used_shared, settings.questions_per_visitor - used_visitor))

    @app.get("/rag/status")
    def status():
        samples = repo.list_documents(SAMPLE_OWNER)
        return {"database": True, "model_key": bool(settings.api_key), "samples_indexed": len(samples)}

    @app.post("/rag/session", status_code=201)
    def session(request: Request):
        count(request, "sessions")
        token = secrets.token_urlsafe(32)
        repo.create_visitor(token_hash(token), int(time.time()) + settings.session_seconds)
        return {"token": token, "expires_in": settings.session_seconds, "questions_left": questions_left(request),
                "max_documents": settings.max_documents}

    @app.get("/rag/samples")
    def samples(identity=Depends(owner)):
        return {"documents": service.samples()}

    @app.get("/rag/documents")
    def documents(identity=Depends(owner)):
        return {"documents": repo.list_documents(identity)}

    @app.post("/rag/documents", status_code=201)
    async def upload(request: Request, filename: str, identity=Depends(owner)):
        if request.headers.get("x-upload-consent") != "true":
            raise HTTPException(400, "Confirm that the file contains nothing private.")
        content = await request.body()
        content_type = request.headers.get("content-type", "").split(";")[0]

        def store():
            if len(repo.list_documents(identity)) >= settings.max_documents:
                raise Conflict(f"You can keep {settings.max_documents} documents at a time. Delete one first.")
            count(request, "uploads")
            return service.upload(identity, filename, content_type, content)
        return await run_in_threadpool(store)

    @app.delete("/rag/documents/{document}")
    def delete(document: UUID, identity=Depends(owner)):
        if not repo.delete_document(identity, str(document)):
            raise HTTPException(404, "That document is no longer available.")
        return {"deleted": True}

    @app.post("/rag/ask")
    def ask(body: PublicQuestion, request: Request, identity=Depends(owner)):
        question = body.question.strip()
        if not question:
            raise HTTPException(422, "Type a question first.")
        target = SAMPLE_OWNER if body.source == "samples" else identity
        if not repo.list_documents(target):
            raise HTTPException(409, "There is no document to search yet.")
        count(request, "questions")
        return service.ask_with_scores(target, question) | {"questions_left": questions_left(request)}

    @app.post("/rag/cleanup")
    def cleanup():
        # called hourly by Vercel. Safe for anyone to call: it only removes expired sessions.
        return {"removed": repo.purge()}

    return app


app = create_public_app()
