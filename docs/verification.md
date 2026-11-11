# Chapter 45: Verification

Scope: reliability-v2 bounded sandbox companion. Recorded 2026-11-10T17:46:49.886Z.

30 backend checks; 12 local frontend tests; 19 browser checks; 18 working screenshots. Local production images and packaged backend imports without project volumes passed. Database runtime role verified: application DML allowed; schema DDL denied. Verification base: python:3.13-slim. This is an explicit cached dependency-base exception, not evidence of a clean registry build.

Evidence: [verification.json](verification.json), [backend checks](backend-tests.txt), [frontend checks](frontend-tests.txt), [database role](database-role-verification.txt), [browser checks](browser-verification.json), [packaged import](backend-packaged.txt), [production build](production-build.txt), [OpenAPI](openapi.json).

Lifecycle tests cover persisted failure, stable-ID retry, cancellation versus late completion, requester ownership, partial-result retention, restart interruption, async submission and migration checksum drift. Browser tests cover the actual MCP workflow, scoped resources, available approval flows, API invocation, knowledge base, quizzes, failure recovery, mobile layout and bounded accessibility checks.

Synthetic learning companion only. Production gates remain: TLS, managed secrets, distributed job leasing, least-privilege database identities, protected immutable evidence, privacy retention/deletion, externally exported telemetry and alerting, revocation qualification, external connector certification and workload-based SLOs. Migration checks, explicit lifecycle recovery and local browser verification are not substitutes for those gates.

The [requirement matrix](../../REQUIREMENT_COVERAGE.md) distinguishes verified sandbox features, partial depth, simulations and unverified earlier chapters.
