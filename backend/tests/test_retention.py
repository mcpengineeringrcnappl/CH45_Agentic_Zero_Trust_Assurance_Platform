from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from psycopg.conninfo import conninfo_to_dict

from companion import retention
from companion.api import store


@pytest.fixture(autouse=True)
def reset_retention_state():
    assert conninfo_to_dict(store.dsn)["dbname"] == "companion_test"
    with store.connect() as connection:
        connection.execute("TRUNCATE legal_holds,feedback,evidence,requests RESTART IDENTITY CASCADE")
        connection.execute("UPDATE retention_policies SET enabled=false,terminal_request_days=365")


def old_request(identifier):
    with store.connect() as connection:
        connection.execute(
            """INSERT INTO requests(id,actor,workspace,record_id,key,payload_hash,status,data,trace_id,created_at)
               VALUES(%s,'demo-operator','workspace-east','opaque-record',%s,'hash','completed','{}','trace',now()-interval '40 days')""",
            (identifier, str(uuid4())),
        )


def test_retention_defaults_disabled_and_plan_is_non_destructive():
    with store.connect() as connection:
        before = retention.plan(connection)
    assert before[0]["workspace"] == "workspace-east"
    assert not before[0]["enabled"]
    retention.set_policy(store, "workspace-east", 30, "CHG-RETENTION-002")
    identifier = str(uuid4())
    old_request(identifier)
    with store.connect() as connection:
        after = retention.plan(connection)
        assert after[0]["eligible"] == 1
        assert connection.execute("SELECT 1 FROM requests WHERE id=%s", (identifier,)).fetchone()


def test_apply_preserves_held_records_and_audits_deletion():
    retention.set_policy(store, "workspace-east", 30, "CHG-RETENTION-001")
    delete_id, held_id = str(uuid4()), str(uuid4())
    old_request(delete_id)
    old_request(held_id)
    retention.add_hold(store, held_id, "Legal review requires preservation.", "privacy-owner")
    assert retention.apply_retention(store, 10) == 1
    with store.connect() as connection:
        assert not connection.execute("SELECT 1 FROM requests WHERE id=%s", (delete_id,)).fetchone()
        assert connection.execute("SELECT 1 FROM requests WHERE id=%s", (held_id,)).fetchone()
    result = store.evidence("demo-admin", "workspace-east")
    assert result["chain_verified"]
    assert any(event["body"]["action"] == "request.retention_deleted" and event["body"]["resource"] == delete_id for event in result["events"])


def test_approval_reference_is_strictly_validated():
    try:
        retention.approved_reference("not valid whitespace")
    except ValueError:
        return
    raise AssertionError("Invalid approval reference was accepted")