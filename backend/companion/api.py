from .jobs import ReviewRunner
import os
import uuid
from contextlib import asynccontextmanager
from typing import Annotated
import psycopg
from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from .adapter import Adapter, PROTOCOL
from .config import PROFILE, load_entry
from .models import Configuration, Decision, ErrorEnvelope, Feedback, Identifier, Page, Record, RequestRecord, WorkflowInput, Workspace
from .policy import DomainError, authenticate, authorize, scoped_uri
from .store import Store
from .telemetry import Telemetry
store = Store(os.environ.get('DATABASE_URL', 'postgresql://companion@localhost/companion'))
telemetry = Telemetry()
adapter = Adapter(store, telemetry.tracer)
agent = load_entry('review_agent').create_agent(adapter)
runner = ReviewRunner(store, agent)

@asynccontextmanager
async def lifespan(app):
    store.initialize(migrate=os.environ.get('RUN_MIGRATIONS', 'false').lower() == 'true')
    runner.recover_interrupted()
    yield
    telemetry.meters.shutdown()
    telemetry.traces.shutdown()
app = FastAPI(title=PROFILE['title'] + ' API', version='1.0.0', lifespan=lifespan, description=PROFILE['policy'] + ' Synthetic sandbox only; no external-system operation.', responses={code: {'model': ErrorEnvelope} for code in (401, 403, 404, 409, 422, 429, 500, 502, 503)})
app.middleware('http')(telemetry.observe)
security = HTTPBearer(auto_error=False)
WorkspaceQuery = Annotated[Workspace, Query()]

def identity(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)]):
    return authenticate(credentials.credentials if credentials else '')
Identity = Annotated[object, Depends(identity)]

def error(request, category, message, status, request_id=None):
    correlation = getattr(request.state, 'trace_id', uuid.uuid4().hex)
    return JSONResponse(status_code=status, content={'error': {'category': category, 'message': message, 'retryable': status in {429, 503}, 'correlation_id': correlation, 'request_id': request_id}}, headers={'X-Correlation-ID': correlation, 'Cache-Control': 'no-store'})

@app.exception_handler(DomainError)
async def domain_error(request: Request, failure: DomainError):
    return error(request, failure.category, failure.message, failure.status, getattr(failure, 'request_id', None))

@app.exception_handler(RequestValidationError)
async def invalid(request: Request, failure):
    return error(request, 'validation', 'Request fields do not match the published contract.', 422)

@app.exception_handler(psycopg.Error)
async def dependency(request: Request, failure):
    return error(request, 'dependency_unavailable', 'Database unavailable; retry the same command identity safely.', 503)

@app.exception_handler(Exception)
async def unexpected(request: Request, failure):
    return error(request, 'internal', 'Operation could not complete. Consult the correlation ID.', 500)

@app.get('/health/live', tags=['Operations'])
def live() -> dict:
    return {'status': 'alive'}

@app.get('/api/v1/health', tags=['Operations'])
def health() -> dict:
    with store.connect() as conn:
        conn.execute('SELECT 1')
    return {'status': 'ready', 'database': 'ready', 'protocol_version': PROTOCOL, 'chapter': PROFILE['chapter'], 'mcp': 'on demand'}

@app.get('/api/v1/project', tags=['Project'])
def project() -> dict:
    return {key: value for key, value in PROFILE.items() if key != 'records'}

@app.get('/api/v1/workspaces', tags=['Identity'])
def workspaces(principal: Identity) -> dict:
    return {'actor': principal.actor, 'role': principal.role, 'workspaces': [{'id': item, 'name': 'East sandbox' if item.endswith('east') else 'West sandbox'} for item in principal.workspaces]}

@app.get('/api/v1/records', response_model=Page, tags=['Resources'])
async def records(workspace: WorkspaceQuery, principal: Identity, request: Request, limit: Annotated[int, Query(ge=1, le=50)]=20, offset: Annotated[int, Query(ge=0, le=10000)]=0):
    async with adapter.connect(principal.actor, workspace, request.state.trace_id) as client:
        return await adapter.invoke(client, principal.actor, workspace, 'list_contexts', {'limit': limit, 'offset': offset}, request.state.trace_id)

@app.get('/api/v1/records/{record_id}/resource', response_model=Record, tags=['Resources'])
async def resource(record_id: Identifier, workspace: WorkspaceQuery, principal: Identity, request: Request, encounter: str | None=None):
    store.read(principal.actor, workspace, record_id, 'longitudinal_resource' if encounter else 'context_resource', encounter)
    uri = f'context://{workspace}/encounters/{encounter}/records/{record_id}' if encounter else f'context://{workspace}/records/{record_id}'
    async with adapter.connect(principal.actor, workspace, request.state.trace_id) as client:
        response = await client.read_resource(uri)
        return Record.model_validate_json(response.contents[0].text)

@app.get('/api/v1/records/{record_id}/prompt', tags=['Prompts'])
async def prompt(record_id: Identifier, workspace: WorkspaceQuery, principal: Identity, request: Request) -> dict:
    store.read(principal.actor, workspace, record_id, 'guided_review')
    async with adapter.connect(principal.actor, workspace, request.state.trace_id) as client:
        response = await client.get_prompt('guided_review', {'record_id': record_id})
        return {'version': '1.0', 'messages': [item.model_dump(mode='json') for item in response.messages]}

@app.get('/api/v1/capabilities', tags=['MCP'])
async def capabilities(workspace: WorkspaceQuery, principal: Identity, request: Request) -> dict:
    return {'capabilities': await adapter.catalogue(principal.actor, workspace, request.state.trace_id), 'protocol_version': PROTOCOL}

@app.post('/api/v1/requests', response_model=RequestRecord, tags=['Workflow'])
async def create(payload: WorkflowInput, principal: Identity, request: Request, idempotency_key: Annotated[str, Header(min_length=8, max_length=128)], prefer: Annotated[str | None, Header()]=None):
    store.read(principal.actor, payload.workspace, payload.record_id, 'context_resource')
    store.validate_parameters(payload.parameters)
    authorize(principal, payload.workspace, 'propose' if payload.intent == 'propose' else 'read')
    if prefer == 'respond-async':
        return runner.start(principal.actor, payload, idempotency_key, request.state.trace_id)
    return await runner.submit(principal.actor, payload, idempotency_key, request.state.trace_id)

@app.get('/api/v1/requests/{request_id}', response_model=RequestRecord, tags=['Workflow'])
def get_request(request_id: Identifier, workspace: WorkspaceQuery, principal: Identity):
    return store.request(principal.actor, workspace, request_id)

@app.post('/api/v1/approvals/{approval_id}/decision', response_model=RequestRecord, tags=['Approval'])
async def decide(approval_id: Identifier, payload: Decision, principal: Identity, request: Request):
    if PROFILE['read_only']:
        raise DomainError('policy_denied', 'This chapter is read-only and exposes no approval tool.', 403)
    store.guard(principal.actor, payload.workspace, 'decide_review', 'decide')
    async with adapter.connect(principal.actor, payload.workspace, request.state.trace_id) as client:
        return await adapter.invoke(client, principal.actor, payload.workspace, 'decide_review', {'request_id': approval_id, 'decision': payload.decision}, request.state.trace_id)

@app.get('/api/v1/history', tags=['Evidence'])
def history(workspace: WorkspaceQuery, principal: Identity, limit: Annotated[int, Query(ge=1, le=50)]=20, offset: Annotated[int, Query(ge=0, le=10000)]=0) -> dict:
    return {'requests': [RequestRecord.model_validate(item).model_dump(mode='json') for item in store.history(principal.actor, workspace, limit, offset)], 'limit': limit, 'offset': offset}

@app.get('/api/v1/audit', tags=['Evidence'])
def audit(workspace: WorkspaceQuery, principal: Identity) -> dict:
    return jsonable_encoder(store.evidence(principal.actor, workspace))

@app.post('/api/v1/requests/{request_id}/feedback', tags=['Feedback'])
def feedback(request_id: Identifier, payload: Feedback, workspace: WorkspaceQuery, principal: Identity, request: Request) -> dict:
    return store.feedback(principal.actor, workspace, request_id, payload.model_dump(), request.state.trace_id)

@app.get('/api/v1/admin/capabilities', tags=['Administration'])
def configuration(workspace: WorkspaceQuery, principal: Identity) -> dict:
    store.guard(principal.actor, workspace, operation='configure')
    return {'capabilities': store.configurations(principal.actor, workspace)}

@app.patch('/api/v1/admin/capabilities/{name}', tags=['Administration'])
def configure(name: str, payload: Configuration, principal: Identity, request: Request) -> dict:
    return store.configure(principal.actor, payload.workspace, name, payload.enabled, request.state.trace_id)

@app.get('/api/v1/metrics', tags=['Operations'])
def metrics(principal: Identity) -> dict:
    if principal.role != 'administrator':
        raise DomainError('forbidden', 'Only administrators can inspect service metrics.', 403)
    return {'metrics': telemetry.metrics()}

@app.post('/api/v1/requests/{request_id}/retry', response_model=RequestRecord, tags=['Workflow'])
async def retry_review(request_id: Identifier, workspace: WorkspaceQuery, principal: Identity, request: Request):
    return await runner.retry(principal.actor, workspace, request_id, request.state.trace_id)

@app.post('/api/v1/requests/{request_id}/cancel', response_model=RequestRecord, tags=['Workflow'])
async def cancel_review(request_id: Identifier, workspace: WorkspaceQuery, principal: Identity, request: Request):
    return runner.cancel(principal.actor, workspace, request_id, request.state.trace_id)
