"""Apply migrations as the owner and grant the API a restricted database role."""

import os

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from companion.store import Store

OWNER_DSN = os.environ["DATABASE_URL"]
RUNTIME_PASSWORD = os.environ["APP_DB_PASSWORD"]
RUNTIME_ROLE = "companion_app"
TABLES = ("records", "capabilities", "requests", "evidence", "feedback", "quotas")


def provision_runtime_role(connection):
    exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (RUNTIME_ROLE,)).fetchone()
    statement = sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}" if exists else "CREATE ROLE {} LOGIN PASSWORD {}").format(
        sql.Identifier(RUNTIME_ROLE), sql.Literal(RUNTIME_PASSWORD))
    connection.execute(statement)
    connection.execute("GRANT CONNECT ON DATABASE companion TO companion_app")
    connection.execute("GRANT USAGE ON SCHEMA public TO companion_app")
    connection.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC, companion_app")
    for table in TABLES:
        connection.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE ON TABLE {} TO companion_app").format(sql.Identifier(table)))
    connection.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO companion_app")


if __name__ == "__main__":
    os.environ["RUN_MIGRATIONS"] = "true"
    Store(OWNER_DSN).initialize()
    with psycopg.connect(OWNER_DSN, autocommit=True) as database:
        provision_runtime_role(database)
    with psycopg.connect(make_conninfo(OWNER_DSN, dbname="postgres"), autocommit=True) as server:
        exists = server.execute("SELECT 1 FROM pg_database WHERE datname='companion_test'").fetchone()
        if not exists:
            server.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier("companion_test")))
    Store(make_conninfo(OWNER_DSN, dbname="companion_test")).initialize()
    print("Migrations applied and restricted runtime grants provisioned.")