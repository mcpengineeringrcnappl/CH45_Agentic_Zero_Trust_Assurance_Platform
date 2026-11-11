"""Verify app reads work and schema mutation is refused by the runtime role."""

import os

import psycopg


with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
    user = connection.execute("SELECT current_user").fetchone()[0]
    assert user == "companion_app", f"Unexpected application database identity: {user}"
    connection.execute("SELECT count(*) FROM records").fetchone()

try:
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        connection.execute("CREATE TABLE public.runtime_ddl_probe(id integer)")
except psycopg.errors.InsufficientPrivilege:
    print("Runtime role verified: application query allowed; schema DDL denied.")
else:
    raise AssertionError("Application database role unexpectedly created a table.")