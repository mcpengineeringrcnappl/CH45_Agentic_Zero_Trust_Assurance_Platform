import os

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

dsn = os.environ.get("TEST_DATABASE_URL")
if dsn:
    if conninfo_to_dict(dsn).get("dbname") != "companion_test":
        raise RuntimeError("Tests require the dedicated companion_test database")
    with psycopg.connect(make_conninfo(dsn, dbname="postgres"), autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname='companion_test'").fetchone():
            conn.execute("CREATE DATABASE companion_test")
    os.environ["DATABASE_URL"] = dsn