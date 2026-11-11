# Agentic Zero-Trust Assurance Platform

Chapter 45: **Capstones III & IV — Agentic MCP Platform and Zero-Trust MCP Platform**. This specification/review companion uses the [chapter PRD](../../MCP_Chapterwise_Project_PRDs_Python_React_v1/PRDs/CH45_Agentic_Zero_Trust_Assurance_Platform.md) and the [shared standards](../../MCP_Chapterwise_Project_PRDs_Python_React_v1/Architecture/Shared_Architecture_and_Engineering_Standards.md).

> Synthetic data only. No external-system operation, professional decision, regulatory certification or production qualification. The PRD-only capstone boundary is preserved: this is a specification validation/review workbench, not an operational capstone deployment.

## Backend Ownership

This chapter owns its full [backend/](backend/) runtime: [API](backend/companion/api.py), [models](backend/companion/models.py), [persistence](backend/companion/store.py), [policy](backend/companion/policy.py), [MCP adapter](backend/companion/adapter.py), [domain computation](backend/domain.py), [LangGraph agent](backend/review_agent.py), [tests](backend/tests/), [lockfile](backend/requirements.lock), [packaged profile](backend/profile.json) and [Dockerfile](backend/Dockerfile). Compose builds `./backend` with its own image tag. There is no shared application runtime dependency.

Independent packaged-image imports without project volumes, 30 database/MCP checks and 19 browser checks passed; see [backend-verification.json](docs/backend-verification.json). The optional verification base used is explicitly recorded there.

## Frontend Ownership

This chapter owns a real [frontend/](frontend/) folder with [React source](frontend/src/App.tsx), [entry point](frontend/src/main.tsx), [styles](frontend/src/styles.css), [package manifest](frontend/package.json), [dependency lock](frontend/package-lock.json), [Dockerfile](frontend/Dockerfile) and nginx/Vite/TypeScript configuration. Compose builds `./frontend` with a chapter-specific image tag. These are ordinary editable files, not symlinks or imports of a shared runtime UI. Only optional verification tooling remains in `_tooling`; application runtimes are chapter-owned.

The local production build, 12 frontend unit tests and 19 live browser checks are recorded in [frontend-verification.json](docs/frontend-verification.json). The frontend can be changed independently of other chapters.

## Verification Status

30 backend checks; 12 local frontend tests; 19 browser checks; 18 working screenshots. See [recorded verification](docs/verification.md) for what was and was not checked.

## Run with Docker Compose

All application services, dependencies, tests and browser tooling run in containers. No Homebrew, host Python installation, host virtual environment or host npm installation is required. Prerequisites: Docker Desktop/Engine with Compose v2 and available disk capacity.

From this chapter directory:

```bash
# First run only if .env is absent; refuses to overwrite credentials.
PROJECT_DIR="$PWD" docker compose -f ../_tooling/compose.bootstrap.yaml \
  run --rm --user "$(id -u):$(id -g)" bootstrap
docker compose up --build -d --wait
docker compose ps
```

A private ignored .env was already generated in this workspace. For a fresh checkout, the [Compose-only bootstrap](../_tooling/README.md#bootstrap) creates credentials before application services are loaded. Keep the same password when resuming an existing volume. UI and API bind to loopback. PostgreSQL is not published to the host. The explicit private network and named volume belong to this chapter only.

| Surface | URL |
| --- | --- |
| Application | <http://127.0.0.1:5218> |
| Guided review | <http://127.0.0.1:5218/workflow> |
| API Explorer | <http://127.0.0.1:5218/api> |
| Swagger | <http://127.0.0.1:5218/docs> |
| Readiness | <http://127.0.0.1:8045/api/v1/health> |

```bash
docker compose logs --tail=80 backend
docker compose stop       # preserve credentials and volume
docker compose up -d      # resume
```

## Domain Workflow

1. Select an authorized workspace and inspect a source-labeled opaque resource.
2. Open Guided review. Supply the actual chapter parameters and a reason.
3. The host retrieves the resource through a real MCP session, invokes the declared chapter tools, validates structured results, and runs a fixed LangGraph review.
4. Review the computed facts, citations, policy result, limitations and correlation ID.
5. A maker may propose a sandbox metadata update. A different authorized reviewer must explicitly acknowledge and approve an unexpired unchanged snapshot. The database atomically updates only sandbox metadata; no external system is changed.
6. Inspect history and hash-linked audit evidence; rate the result or flag it as unsafe.

Domain entities: **Agent, workload identity, tool, action, risk score, policy decision, approval, evidence**.

Policy: PRD only no autonomous production deployment or implementation code is included.

### Chapter-specific computation

The named evaluator in [backend/domain.py](backend/domain.py) computes actual synthetic-domain facts from the [profile and strict schemas](profile.json). It is not a live external-system integration. The [coverage notes](docs/verification.md) name remaining production gates.

## Stack and Source

Python 3.13, FastAPI, Pydantic/JSON Schema, official MCP Python SDK 2.3.0 (protocol baseline 2026-07-28), PostgreSQL 17/Psycopg 3, LangChain PromptTemplate, deterministic LangGraph, React 19/TypeScript/Router/Vite, Lucide, bundled fonts, OpenTelemetry, nginx, pytest, Vitest, Playwright and axe. The chapter-owned [Python lock](backend/requirements.lock) and [frontend lock](frontend/package-lock.json) pin the tested dependency set.

- [backend/review_agent.py](backend/review_agent.py): one chapter agent entry.
- [backend/domain_mcp.py](backend/domain_mcp.py): one primary MCP-server entry.
- [backend/test_domain.py](backend/test_domain.py): chapter-specific domain checks.
- [Optional verification tooling](../_tooling/README.md): optional verification utilities, not an application runtime dependency.

No external model, cloud tracing or secret-bearing browser storage is required. Demo identities are intentionally public fixtures, not production OAuth/OIDC.

## Knowledge Base

Dedicated left-menu topics: About this Project, Chapter Concept, Explain the Code, Tools & Frameworks, Term Glossary, and Safety & Governance. Each includes seven scored questions and explanations: **42 questions** per chapter. Check My Understanding stays at the bottom of left navigation. Control-flow infographics animate and honor reduced-motion preferences.

## Durable Review Lifecycle

Reviews persist before work starts. The UI polls running requests and offers requester-only cancellation and explicit stable-ID retry after failure, partial completion or cancellation. Successful partial facts remain visible and incomplete proposals cannot be approved. A single-instance restart records interrupted work as failed; explicit retry is required. [Versioned SQL migrations](backend/migrations/) reject changed applied checksums. See the [requirement coverage](../REQUIREMENT_COVERAGE.md).

## API and Tests

All 19 application operations appear in the live API Explorer and Swagger. See [API reference](docs/API.md), [architecture](docs/architecture.md) and [verification matrix](docs/verification.md).

```bash
docker compose exec -T backend python -m pytest -q -p no:cacheprovider -o asyncio_default_fixture_loop_scope=function tests /project/backend/test_domain.py
# Browser tests and working screenshots also run in Compose.
# Run from the implementations directory:
# IMPLEMENTATIONS_ROOT="$PWD" START_CHAPTER=45 END_CHAPTER=45 \
#   docker compose -f _tooling/compose.tools.yaml run --rm suite
```

Backend tests reset only a guarded companion_test database. Browser checks create synthetic requests and may update approved sandbox metadata. They do not erase interactive data.

## Working Screenshots

![Working chapter workspace](docs/screenshots/01-workspace.png)

- [01 workspace](docs/screenshots/01-workspace.png)
- [02 guided review](docs/screenshots/02-guided-review.png)
- [03 resource template](docs/screenshots/03-resource-template.png)
- [04 approval](docs/screenshots/04-approval.png)
- [05 mcp capabilities](docs/screenshots/05-mcp-capabilities.png)
- [06 about project](docs/screenshots/06-about-project.png)
- [07 chapter concept](docs/screenshots/07-chapter-concept.png)
- [08 explain code](docs/screenshots/08-explain-code.png)
- [09 tools frameworks](docs/screenshots/09-tools-frameworks.png)
- [10 term glossary](docs/screenshots/10-term-glossary.png)
- [11 safety governance](docs/screenshots/11-safety-governance.png)
- [12 understanding](docs/screenshots/12-understanding.png)
- [13 api explorer](docs/screenshots/13-api-explorer.png)
- [14 swagger](docs/screenshots/14-swagger.png)
- [15 evidence](docs/screenshots/15-evidence.png)
- [16 administration](docs/screenshots/16-administration.png)
- [17 workspace mobile](docs/screenshots/17-workspace-mobile.png)
- [18 knowledge mobile](docs/screenshots/18-knowledge-mobile.png)

## Limits

Synthetic learning companion only. Production gates remain: TLS, managed secrets, distributed job leasing, least-privilege database identities, protected immutable evidence, privacy retention/deletion, externally exported telemetry and alerting, revocation qualification, external connector certification and workload-based SLOs. Migration checks, explicit lifecycle recovery and local browser verification are not substitutes for those gates.
