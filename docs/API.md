# Agentic Zero-Trust Assurance Platform: API Reference

The [packaged OpenAPI document](openapi.json) is generated from this chapter's actual API. Its 19 operations also appear in API Explorer and Swagger.

| Method | Path | Operation |
| --- | --- | --- |
| GET | `/health/live` | Live |
| GET | `/api/v1/health` | Health |
| GET | `/api/v1/project` | Project |
| GET | `/api/v1/workspaces` | Workspaces |
| GET | `/api/v1/records` | Records |
| GET | `/api/v1/records/{record_id}/resource` | Resource |
| GET | `/api/v1/records/{record_id}/prompt` | Prompt |
| GET | `/api/v1/capabilities` | Capabilities |
| POST | `/api/v1/requests` | Create |
| GET | `/api/v1/requests/{request_id}` | Get Request |
| POST | `/api/v1/approvals/{approval_id}/decision` | Decide |
| GET | `/api/v1/history` | History |
| GET | `/api/v1/audit` | Audit |
| POST | `/api/v1/requests/{request_id}/feedback` | Feedback |
| GET | `/api/v1/admin/capabilities` | Configuration |
| PATCH | `/api/v1/admin/capabilities/{name}` | Configure |
| GET | `/api/v1/metrics` | Metrics |
| POST | `/api/v1/requests/{request_id}/retry` | Retry Review |
| POST | `/api/v1/requests/{request_id}/cancel` | Cancel Review |

## Durable Workflow

POST requests require Idempotency-Key. Prefer: respond-async returns the persisted running request before tool work completes. GET its request URL to poll. POST retry keeps the original identity and parameters; POST cancel prevents late results from publishing. Only the requester can retry/cancel. Partial facts remain available and incomplete proposals cannot become approvable. Expired and stale proposal checks remain enforced.

Errors expose category, message, retryable, correlation_id and optional request_id; never secrets or stack traces. Workspace, record, subject and encounter scope are enforced server-side.

Public demo aliases are local fixtures, not verified production authentication.
