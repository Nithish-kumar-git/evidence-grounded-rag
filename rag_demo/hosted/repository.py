"""Hosted storage: visitors, daily limits and sample documents on top of the core SQL."""
from contextlib import contextmanager
import uuid

from ..repository import PostgresRepository

SAMPLE_OWNER = "00000000-0000-4000-8000-000000000001"
_SEED_LOCK = 7_240_611


class LimitReached(Exception):
    """Carries the counter name, so the API can say which limit was reached."""


class PublicRepository(PostgresRepository):
    def __init__(self, settings):
        # The URL is validated when it is read from the environment.
        self.url, self.settings = settings.database_url, settings

    @contextmanager
    def connection(self, owner=None):
        import psycopg
        from psycopg.rows import dict_row
        # Neon's pooler rejects startup options and shares server connections, so
        # settings are transaction-local and prepared statements are off.
        with psycopg.connect(self.url, connect_timeout=10, row_factory=dict_row, prepare_threshold=None) as conn:
            conn.execute("SELECT set_config('statement_timeout', '8000', true), set_config('rag.owner', %s, true)",
                         (owner or "",))
            yield conn

    def create_visitor(self, digest, expires):
        owner = str(uuid.uuid4())
        with self.connection() as conn:
            conn.execute("SELECT rag_demo.purge_expired()")
            conn.execute("INSERT INTO rag_demo.accounts (id, username, password_hash, expires) VALUES (%s, %s, '!', %s)",
                         (owner, "v" + owner.replace("-", "")[:31], expires))
            conn.execute("INSERT INTO rag_demo.sessions (digest, owner_id, expires) VALUES (%s, %s, %s)",
                         (digest, owner, expires))
        return owner

    def purge(self):
        with self.connection() as conn:
            return conn.execute("SELECT rag_demo.purge_expired() AS removed").fetchone()["removed"]

    def consume(self, limits):
        """Count one use against every (scope, limit) pair, or against none of them."""
        with self.connection() as conn:
            for scope, limit in limits:
                row = conn.execute(
                    "INSERT INTO rag_demo.usage AS u (day, scope, used) "
                    "SELECT (now() AT TIME ZONE 'America/Los_Angeles')::date, %s, 1 WHERE %s::int > 0 "
                    "ON CONFLICT (day, scope) DO UPDATE SET used = u.used + 1 WHERE u.used < %s::int RETURNING used",
                    (scope, limit, limit)).fetchone()
                if row is None:
                    raise LimitReached(scope)  # Leaving the block with an error rolls back.

    def used_today(self, scopes):
        with self.connection() as conn:
            rows = conn.execute("SELECT scope, used FROM rag_demo.usage WHERE scope = ANY(%s) "
                                "AND day = (now() AT TIME ZONE 'America/Los_Angeles')::date", (list(scopes),)).fetchall()
        found = {row["scope"]: row["used"] for row in rows}
        return [found.get(scope, 0) for scope in scopes]

    @contextmanager
    def seed_lock(self):
        """Yield True for one instance at a time; the lock ends with the transaction."""
        with self.connection() as conn:
            yield conn.execute("SELECT pg_try_advisory_xact_lock(%s) AS held", (_SEED_LOCK,)).fetchone()["held"]
