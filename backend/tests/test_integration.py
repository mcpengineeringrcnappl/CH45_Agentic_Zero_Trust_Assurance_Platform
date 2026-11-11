import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict

from companion.api import adapter, app, store
from companion.config import PROFILE
from companion.models import WorkflowInput
from companion.policy import DomainError

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="Requires the isolated Compose test database")


@pytest.fixture(scope="module")
def client():
    with TestClient(app, raise_server_exceptions=False) as instance:
        yield instance


@pytest.fixture(autouse=True)
def reset(client):
    assert conninfo_to_dict(store.dsn)["dbname"] == "companion_test"
    with store.connect() as conn:
        conn.execute("TRUNCATE feedback,evidence,requests,records,capabilities,quotas RESTART IDENTITY CASCADE")
    store.initialize()


def headers(actor="demo-operator", key=None):
    return {"Authorization": "Bearer " + actor, "Idempotency-Key": key or str(uuid4())}


def body(intent="inspect"):
    return {"workspace": "workspace-east", "record_id": PROFILE["records"][0]["id"], "parameters": PROFILE["example_parameters"], "reason": "Review the synthetic source context and domain policy", "intent": intent}


def request(client, intent="inspect", key=None):
    response = client.post("/api/v1/requests", headers=headers(key=key), json=body(intent))
    assert response.status_code == 200, response.text
    return response.json()


def test_health_contract_and_safe_auth(client):
    assert client.get("/api/v1/health").json()["chapter"] == PROFILE["chapter"]
    schema = client.get("/openapi.json").json()
    assert len(schema["paths"]) == 19
    assert schema["paths"]["/api/v1/requests"]["post"]["responses"]["422"]["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorEnvelope")
    response = client.get("/api/v1/workspaces")
    assert response.status_code == 401
    assert response.headers["X-Correlation-ID"]


def test_tenant_subject_and_encounter_boundaries(client):
    assert client.get("/api/v1/records?workspace=workspace-west", headers=headers()).status_code == 403
    records = client.get("/api/v1/records?workspace=workspace-east", headers=headers("demo-subject")).json()["records"]
    assert len(records) == 1
    other = PROFILE["records"][1]["id"]
    assert client.get(f"/api/v1/records/{other}/resource?workspace=workspace-east", headers=headers("demo-subject")).status_code == 404
    identifier = PROFILE["records"][0]["id"]
    assert client.get(f"/api/v1/records/{identifier}/resource?workspace=workspace-east&encounter=wrong-encounter", headers=headers()).status_code == 404


def test_real_mcp_discovery_resources_and_prompt(client):
    response = client.get("/api/v1/capabilities?workspace=workspace-east", headers=headers())
    assert response.status_code == 200, response.text
    items = response.json()["capabilities"]
    assert {item["name"] for item in PROFILE["capabilities"]}.issubset({item["name"] for item in items})
    assert all(item["protocol_version"] == "2026-07-28" for item in items)
    for item in items:
        if item["kind"] == "tool":
            assert item["output_schema"]
    identifier = PROFILE["records"][0]["id"]
    resource = client.get(f"/api/v1/records/{identifier}/resource?workspace=workspace-east&encounter=encounter-alpha", headers=headers())
    assert resource.status_code == 200, resource.text
    assert resource.json()["source"].startswith("sandbox://")
    assert client.get(f"/api/v1/records/{identifier}/prompt?workspace=workspace-east", headers=headers()).json()["version"] == "1.0"


def test_complete_workflow_idempotency_history_feedback(client):
    key = str(uuid4())
    first = request(client, key=key)
    assert first["status"] == "completed"
    assert len(first["data"]["evaluations"]) == len(PROFILE["capabilities"])
    assert request(client, key=key)["id"] == first["id"]
    changed = {**body(), "reason": "A different synthetic request reason"}
    assert client.post("/api/v1/requests", headers=headers(key=key), json=changed).status_code == 409
    assert "payload_hash" not in first and "key" not in first
    assert client.get("/api/v1/history?workspace=workspace-east&limit=1", headers=headers()).json()["requests"][0]["id"] == first["id"]
    assert client.post(f"/api/v1/requests/{first['id']}/feedback?workspace=workspace-east", headers=headers(), json={"rating": 4, "reason": "Useful cited domain context", "unsafe": False}).json()["saved"]


def test_read_only_or_atomic_independent_approval(client):
    if PROFILE["read_only"]:
        response = client.post("/api/v1/requests", headers=headers(), json=body("propose"))
        assert response.status_code == 403
        return
    proposal = request(client, "propose")
    with pytest.raises(DomainError):
        store.decide("demo-operator", "workspace-east", proposal["id"], "approve", uuid4().hex)
    with ThreadPoolExecutor(max_workers=3) as executor:
        rows = list(executor.map(lambda _: store.decide("demo-reviewer", "workspace-east", proposal["id"], "approve", uuid4().hex), range(3)))
    assert {row["data"]["applied_version"] for row in rows} == {2}
    response = client.post(f"/api/v1/approvals/{proposal['id']}/decision", headers=headers("demo-reviewer"), json={"workspace": "workspace-east", "decision": "approve"})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    assert store.read("demo-operator", "workspace-east", body()["record_id"])["version"] == 2


def test_domain_denial_or_strict_parameter_error(client):
    response = client.post("/api/v1/requests", headers=headers(), json={**body(), "parameters": {"unexpected_authority": True}})
    assert response.status_code == 422, response.text
    if PROFILE["denied_parameters"]:
        response = client.post("/api/v1/requests", headers=headers(), json={**body(), "parameters": PROFILE["denied_parameters"]})
        assert response.status_code == 200, response.text
        assert not response.json()["data"]["evaluations"][0]["allowed"]


def test_admin_enforcement_and_hash_linked_evidence(client):
    name = PROFILE["capabilities"][0]["name"]
    url = f"/api/v1/admin/capabilities/{name}"
    assert client.patch(url, headers=headers(), json={"workspace": "workspace-east", "enabled": False}).status_code == 403
    assert client.patch(url, headers=headers("demo-admin"), json={"workspace": "workspace-east", "enabled": False}).status_code == 200
    response = client.post("/api/v1/requests", headers=headers(), json=body())
    assert response.status_code == 409, response.text
    assert client.get("/api/v1/audit?workspace=workspace-east", headers=headers("demo-admin")).json()["chain_verified"]
    with store.connect() as conn:
        conn.execute("UPDATE evidence SET body=jsonb_set(body,'{decision}','\"tampered\"') WHERE id=(SELECT max(id) FROM evidence)")
    assert not client.get("/api/v1/audit?workspace=workspace-east", headers=headers("demo-admin")).json()["chain_verified"]


@pytest.mark.asyncio
async def test_mcp_rejects_malformed_parameters_and_foreign_resource(client):
    descriptor = PROFILE["capabilities"][0]
    async with adapter.connect("demo-operator", "workspace-east", uuid4().hex, descriptor["server"]) as session:
        response = await session.call_tool(descriptor["name"], {"record_id": body()["record_id"], "parameters": {"unregistered": True}})
        assert response.is_error
        with pytest.raises(Exception):
            await session.read_resource(f"context://workspace-west/records/{PROFILE['records'][-1]['id']}")