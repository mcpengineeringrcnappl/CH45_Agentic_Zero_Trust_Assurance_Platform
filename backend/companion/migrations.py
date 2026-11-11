import hashlib

from .config import PROJECT
from .policy import DomainError


def apply_migrations(connection):
    connection.execute("SELECT pg_advisory_xact_lock(12046)")
    connection.execute("CREATE TABLE IF NOT EXISTS schema_migrations(revision text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())")
    for path in sorted((PROJECT / "backend/migrations").glob("*.sql")):
        source = path.read_text()
        checksum = hashlib.sha256(source.encode()).hexdigest()
        existing = connection.execute("SELECT checksum FROM schema_migrations WHERE revision=%s", (path.name,)).fetchone()
        if existing:
            if existing["checksum"] != checksum:
                raise DomainError("migration_conflict", "An applied migration changed; restore it and add a new revision.", 503)
            continue
        connection.execute(source)
        connection.execute("INSERT INTO schema_migrations(revision,checksum) VALUES(%s,%s)", (path.name, checksum))