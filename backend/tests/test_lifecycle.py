from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict

from companion.api import app, runner, store
from companion.config import PROFILE
from companion.models import WorkflowInput
from companion.policy import DomainError


@pytest.fixture(scope="module")
def client():
    with TestClient(app, raise_server_exceptions=False) as instance:
        yield instance


@pytest.fixture(autouse=True)
def reset(client):
    assert conninfo_to_dict(store.dsn)["dbname"] == "companion_test"
    with store.connect() as connection:
        connection.execute("TRUNCATE feedback,evidence,requests,records,capabilities,quotas RESTART IDENTITY CASCADE")
    store.initialize()


def payload():
    return WorkflowInput(workspace="workspace-east", record_id=PROFILE["records"][0]["id"],
                         parameters=PROFILE["example_parameters"], reason="Review synthetic failure and recovery behavior")


def headers():
    return {"Authorization": "Bearer demo-operator", "Idempotency-Key": str(uuid4())}


def test_failure_history_and_explicit_retry(client, monkeypatch):
    original = runner.agent.run

    async def unavailable(*args):
        raise DomainError("dependency_unavailable", "Synthetic dependency outage.", 503)

    monkeypatch.setattr(runner.agent, "run", unavailable)
    response = client.post("/api/v1/requests", headers=headers(), json=payload().model_dump())
    assert response.status_code == 503
    identifier = response.json()["error"]["request_id"]
    assert store.request("demo-operator", "workspace-east", identifier)["status"] == "failed"
    monkeypatch.setattr(runner.agent, "run", original)
    retry = client.post(f"/api/v1/requests/{identifier}/retry?workspace=workspace-east", headers=headers())
    assert retry.status_code == 200, retry.text
    assert retry.json()["id"] == identifier
    assert retry.json()["data"]["attempts"] == 2


def test_cancellation_rejects_late_completion_and_cross_actor(client):
    row, _ = runner.prepare("demo-operator", payload(), str(uuid4()), uuid4().hex)
    assert client.post(f"/api/v1/requests/{row['id']}/cancel?workspace=workspace-east", headers={"Authorization": "Bearer demo-admin"}).status_code == 403
    assert runner.cancel("demo-operator", "workspace-east", row["id"], uuid4().hex)["status"] == "cancelled"
    assert runner.finish("demo-operator", "workspace-east", row["id"], "completed", uuid4().hex)["status"] == "cancelled"


def test_restart_recovery_retains_original_request(client):
    row, _ = runner.prepare("demo-operator", payload(), str(uuid4()), uuid4().hex)
    runner.recover_interrupted()
    recovered = store.request("demo-operator", "workspace-east", row["id"])
    assert recovered["status"] == "failed"
    assert recovered["data"]["failure"]["category"] == "interrupted"


def test_async_request_has_a_durable_identifier_and_can_be_cancelled(client, monkeypatch):
    import asyncio

    async def blocked(*args):
        await asyncio.Event().wait()

    monkeypatch.setattr(runner.agent, 'run', blocked)
    response = client.post('/api/v1/requests', headers={**headers(), 'Prefer': 'respond-async'}, json=payload().model_dump())
    assert response.status_code == 200
    assert response.json()['status'] == 'running'
    identifier = response.json()['id']
    cancelled = client.post(f'/api/v1/requests/{identifier}/cancel?workspace=workspace-east', headers=headers())
    assert cancelled.status_code == 200
    assert cancelled.json()['status'] == 'cancelled'


def test_partial_results_survive_one_capability_outage(client, monkeypatch):
    original = runner.agent.adapter.invoke
    failing = PROFILE["capabilities"][1]["name"]

    async def invoke(session, actor, workspace, name, arguments, trace):
        if name == failing:
            raise DomainError("dependency_unavailable", "Synthetic single-capability outage.", 503)
        return await original(session, actor, workspace, name, arguments, trace)

    monkeypatch.setattr(runner.agent.adapter, "invoke", invoke)
    response = client.post("/api/v1/requests", headers=headers(), json=payload().model_dump())
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "partial"
    assert response.json()["data"]["evaluations"]
    assert response.json()["data"]["failures"][0]["capability"] == failing


def test_versioned_migrations_are_idempotent_and_checksum_guarded(client):
    with store.connect() as connection:
        row = connection.execute("SELECT revision,checksum FROM schema_migrations ORDER BY revision LIMIT 1").fetchone()
        assert row
        connection.execute("UPDATE schema_migrations SET checksum='tampered' WHERE revision=%s", (row["revision"],))
    try:
        with pytest.raises(DomainError) as failure:
            store.initialize()
        assert failure.value.category == "migration_conflict"
    finally:
        with store.connect() as connection:
            connection.execute("UPDATE schema_migrations SET checksum=%s WHERE revision=%s", (row["checksum"], row["revision"]))
    store.initialize()