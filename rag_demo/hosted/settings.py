"""Configuration for the hosted demo. Separate from the loopback-only local demo."""
from dataclasses import dataclass
import os
from urllib.parse import parse_qsl, unquote, urlsplit

from ..config import Settings


@dataclass(frozen=True)
class PublicSettings(Settings):
    # Tighter than the local demo, so one visitor cannot use up the free quota.
    max_chunks: int = 40
    # Set from live Gemini scores on the sample documents: answerable questions reached 0.62 or
    # more and off-topic ones stayed near 0.5. The model still abstains on what gets through.
    min_score: float = 0.55
    max_documents: int = 3
    upload_seconds: float = 45
    session_seconds: int = 2 * 3600
    # Per day, counted in Pacific time because that is when Gemini quotas reset.
    questions_per_day: int = 150
    questions_per_visitor: int = 25
    uploads_per_day: int = 15
    uploads_per_visitor: int = 4
    sessions_per_day: int = 2000
    sessions_per_visitor: int = 40

    def __post_init__(self):
        super().__post_init__()
        limits = (self.questions_per_day, self.questions_per_visitor, self.uploads_per_day,
                  self.uploads_per_visitor, self.sessions_per_day, self.sessions_per_visitor)
        if any(type(value) is not int or not 0 <= value <= 100_000 for value in limits):
            raise ValueError("Invalid daily limits")


def validate_hosted_database(url):
    """Accept only the dedicated Neon database, its limited role and TLS."""
    try:
        parsed = urlsplit(url)
        query = parse_qsl(parsed.query, strict_parsing=True)
        valid = (parsed.scheme == "postgresql" and (parsed.hostname or "").endswith(".neon.tech")
                 and parsed.username == "rag_app" and bool(parsed.password)
                 and unquote(parsed.path) == "/rag_public_demo" and not parsed.fragment
                 and ("sslmode", "require") in query
                 and all(name in {"sslmode", "channel_binding"} for name, _ in query))
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("The public demo needs its own Neon database, the rag_app role and TLS")
    return url


def from_environment():
    limits = {}
    for name in ("questions_per_day", "questions_per_visitor", "uploads_per_day", "uploads_per_visitor"):
        value = os.getenv("RAG_PUBLIC_" + name.upper())
        if value:
            limits[name] = int(value)
    score = os.getenv("RAG_PUBLIC_MIN_SCORE")
    if score:
        limits["min_score"] = float(score)
    return PublicSettings(
        database_url=validate_hosted_database(os.getenv("RAG_PUBLIC_DATABASE_URL", "")),
        api_key=os.getenv("RAG_GEMINI_API_KEY", "").strip(),
        answer_model=os.getenv("RAG_ANSWER_MODEL") or PublicSettings.answer_model,
        **limits,
    )
