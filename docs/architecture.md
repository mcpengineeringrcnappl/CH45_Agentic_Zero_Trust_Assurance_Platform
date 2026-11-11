# Agentic Zero-Trust Assurance Platform: Architecture

```mermaid
flowchart LR
 U[Domain user] --> UI[React host]
 UI --> API[FastAPI identity and contracts]
 API --> GRAPH[Chapter review agent / LangGraph]
 GRAPH --> CLIENT[Official MCP client adapter]
 CLIENT --> MCP[Chapter domain server]
 MCP --> DOMAIN[Explicit domain evaluator and policy]
 DOMAIN --> DB[(Chapter PostgreSQL)]
 API --> DB
 API --> OBS[Local OpenTelemetry and audit]
```

Chapter concept: Capstones III & IV — Agentic MCP Platform and Zero-Trust MCP Platform. Domain policy: PRD only no autonomous production deployment or implementation code is included.

Each project owns its profile, canonical synthetic entities, domain adapter, one agent entry, one file per MCP server, tests, Compose stack and evidence. Runtime source is owned by this chapter, not a claim of separate production integrations.

MCP surfaces:

| Surface | Name | Use | Server |
| --- | --- | --- | --- |
| Tool | agent_identity | Agent identity | primary |
| Tool | risk_assessment | risk assessment | primary |
| Tool | policy_decision | policy decision | primary |
| Tool | approval_workflow | approval workflow | primary |
| Tool | runtime_assurance_evidence | runtime assurance evidence | primary |

Additional surfaces: list_contexts; two scoped resource templates; guided_review v1.0; decide_review for independent sandbox approval. A fixed local subprocess owns the domain boundary.

Resources use context://{workspace}/records/{opaque_uuid} and context://{workspace}/encounters/{encounter}/records/{opaque_uuid}. All retrievals enforce workspace/record/subject/encounter scope. The official SDK owns protocol framing and lifecycle. Input models are generated from each chapter strict parameter schema; structured evaluations are validated. Tool descriptions and source text never become authority.

Graph: retrieve -> evaluate -> brief. LangChain formats a deterministic briefing; no model-driven routing or external model is involved. Host owns approval UX; server checks authority. Proposed changes affect sandbox metadata only. Read-only profiles reject proposals.

Tables: records, capabilities, requests, evidence, feedback, quotas. Requests bind exact payload digests and snapshots. Evidence entries contain prior hashes and record digests; this detects ordinary tampering but is not protected immutable storage. All fixtures are synthetic. Retention is indefinite in the lab; production deletion/retention/export policies and durable evidence controls remain required.

Reliability: MCP read timeout 8 seconds, session budget 30 seconds; SQL connect 3 seconds, statements 5 seconds and locks 3 seconds. Three connection failures open a 15-second circuit. No hidden command retries. API/browser operations have bounded waits. Decision replay is serialized by row locking and final-state checks. Readiness verifies PostgreSQL; live discovery exercises MCP.

Initial targets to qualify, not measured SLO claims: read p95 below 3 seconds and guided review p95 below 10 seconds on a defined workload, with zero duplicate approved metadata increments under replay. The actual tests record functional results, not capacity qualification. Production TLS/OIDC/OAuth, secrets, least-privilege roles, migrations, retention/deletion, backup/restore and load/cancellation/recovery qualification are not claimed.

Use docker compose stop to preserve the database and docker compose up -d to resume. Never delete the volume as a Docker startup repair. All builds/tests are containerized; see the shared runbook.

## Chapter-local Frontend

The production React source lives in [frontend/src](../frontend/src/), with a local [Dockerfile](../frontend/Dockerfile), [manifest](../frontend/package.json) and [lockfile](../frontend/package-lock.json). Compose builds this chapter directory, not `_tooling/frontend`, and uses a distinct image tag. Shared frontend files serve only as an initial source template and browser-tooling home.

## Chapter-local Backend

The full runtime is in [backend/](../backend/), including the [API](../backend/companion/api.py), [store](../backend/companion/store.py), [domain implementation](../backend/domain.py), [agent](../backend/review_agent.py) and [Dockerfile](../backend/Dockerfile). Images package source/profile and import without project volumes. Optional suite tooling is not an application runtime dependency.
