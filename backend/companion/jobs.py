import asyncio
import uuid

from psycopg.types.json import Jsonb

from .config import PROFILE
from .models import WorkflowInput
from .policy import DomainError
from .store import digest


class ReviewRunner:
    def __init__(self, store, agent):
        self.store = store
        self.agent = agent
        self.active = {}

    def prepare(self, actor, payload, key, trace):
        self.store.guard(actor, payload.workspace, operation="propose" if payload.intent == "propose" else "read")
        self.store.validate_parameters(payload.parameters)
        snapshot = self.store.read(actor, payload.workspace, payload.record_id, "context_resource")
        if payload.intent == "propose" and PROFILE["read_only"]:
            raise DomainError("policy_denied", "This chapter is read-only.", 403)
        data = {"context": snapshot, "snapshot": snapshot, "evaluations": [], "summary": "Review in progress.",
                "workflow": {"name": PROFILE["workflow"], "version": "1.1", "nodes": ["retrieve", "evaluate", "brief"]},
                "reason": payload.reason, "intent": payload.intent, "parameters": payload.parameters,
                "attempts": 1, "failure": None}
        with self.store.connect() as conn:
            row = conn.execute("""INSERT INTO requests(id,actor,workspace,record_id,key,payload_hash,status,data,trace_id)
                VALUES(%s,%s,%s,%s,%s,%s,'running',%s,%s)
                ON CONFLICT(actor,workspace,key) DO NOTHING RETURNING *""",
                (str(uuid.uuid4()), actor, payload.workspace, payload.record_id, key,
                 digest(payload.model_dump()), Jsonb(data), trace)).fetchone()
            if row:
                self.store.audit(conn, actor, payload.workspace, "request.started", row["id"], "running", trace)
        return (row, True) if row else (self.store.existing(actor, payload, key), False)

    def finish(self, actor, workspace, identifier, status, trace, result=None, failure=None):
        with self.store.connect() as conn:
            row = conn.execute("SELECT * FROM requests WHERE id=%s AND actor=%s AND workspace=%s FOR UPDATE", (identifier, actor, workspace)).fetchone()
            if row["status"] != "running":
                return row
            data = row["data"]
            if result:
                snapshot = result["context"]
                current = conn.execute("SELECT data FROM records WHERE id=%s AND workspace=%s FOR UPDATE", (row["record_id"], workspace)).fetchone()["data"]
                if digest(current) != digest(snapshot):
                    raise DomainError("stale_version", "Resource changed while the review was running.", 409)
                if data["intent"] == "propose" and not all(item["allowed"] for item in result["evaluations"]):
                    raise DomainError("policy_denied", "Domain policy rejected the proposal.", 403)
                data.update(result)
                data["snapshot"] = snapshot
                data["failure"] = None
            if failure:
                data["failure"] = failure
                data["summary"] = failure["message"]
            updated = conn.execute("UPDATE requests SET status=%s,data=%s,trace_id=%s,expires_at=CASE WHEN %s='pending' THEN now()+interval '15 minutes' ELSE expires_at END WHERE id=%s RETURNING *", (status, Jsonb(data), trace, status, identifier)).fetchone()
            self.store.audit(conn, actor, workspace, "request." + status, identifier, status, trace)
        return updated

    async def execute(self, actor, payload, row, trace):
        identifier = row["id"]
        self.active[identifier] = asyncio.current_task()
        try:
            result = await self.agent.run(actor, payload, trace)
            failures = result.get("failures", [])
            status = "partial" if failures else "pending" if payload.intent == "propose" else "completed"
            if failures and payload.intent == "propose":
                raise DomainError("incomplete_review", "Some capabilities failed; an incomplete proposal cannot be approved.", 409)
            return self.finish(actor, payload.workspace, identifier, status, trace, result=result)
        except asyncio.CancelledError:
            return self.finish(actor, payload.workspace, identifier, "cancelled", trace,
                               failure={"category": "cancelled", "message": "Review cancelled; no approval was applied.", "retryable": True})
        except Exception as error:
            category = error.category if isinstance(error, DomainError) else "internal"
            message = error.message if isinstance(error, DomainError) else "Review failed safely; inspect the correlation ID."
            status_code = error.status if isinstance(error, DomainError) else 500
            self.finish(actor, payload.workspace, identifier, "failed", trace,
                        failure={"category": category, "message": message, "retryable": status_code == 503})
            safe = DomainError(category, message, status_code)
            safe.request_id = identifier
            raise safe from error
        finally:
            self.active.pop(identifier, None)

    async def submit(self, actor, payload, key, trace):
        row, created = self.prepare(actor, payload, key, trace)
        return await self.execute(actor, payload, row, trace) if created else row

    def start(self, actor, payload, key, trace):
        row, created = self.prepare(actor, payload, key, trace)
        if created:
            task = asyncio.create_task(self.execute(actor, payload, row, trace))
            self.active[row["id"]] = task

            def completed(finished):
                self.active.pop(row["id"], None)
                if not finished.cancelled():
                    finished.exception()

            task.add_done_callback(completed)
        return row

    async def retry(self, actor, workspace, identifier, trace):
        row = self.store.request(actor, workspace, identifier)
        if row["actor"] != actor:
            raise DomainError("forbidden", "Only the original requester may retry this review.", 403)
        self.store.guard(actor, workspace, operation="propose" if row["data"]["intent"] == "propose" else "read")
        with self.store.connect() as conn:
            row = conn.execute("SELECT * FROM requests WHERE id=%s FOR UPDATE", (identifier,)).fetchone()
            if row["status"] not in {"failed", "cancelled", "partial"}:
                raise DomainError("retry_conflict", "Only failed, cancelled or partial reviews may be explicitly retried.", 409)
            data = row["data"]
            data["attempts"] = data.get("attempts", 1) + 1
            data["failure"] = None
            row = conn.execute("UPDATE requests SET status='running',data=%s,trace_id=%s WHERE id=%s RETURNING *", (Jsonb(data), trace, identifier)).fetchone()
            self.store.audit(conn, actor, workspace, "request.retried", identifier, "running", trace)
        payload = WorkflowInput(workspace=workspace, record_id=row["record_id"], parameters=data["parameters"],
                                reason=data["reason"], intent=data["intent"])
        self.store.guard(actor, workspace, operation="propose" if payload.intent == "propose" else "read")
        return await self.execute(actor, payload, row, trace)

    def cancel(self, actor, workspace, identifier, trace):
        row = self.store.request(actor, workspace, identifier)
        if row["actor"] != actor:
            raise DomainError("forbidden", "Only the original requester may cancel a running review.", 403)
        if row["status"] != "running":
            raise DomainError("cancel_conflict", "Only a running review may be cancelled.", 409)
        cancelled = self.finish(actor, workspace, identifier, "cancelled", trace,
                                failure={"category": "cancelled", "message": "Review cancelled by its requester.", "retryable": True})
        task = self.active.get(identifier)
        if task:
            task.cancel()
        return cancelled

    def recover_interrupted(self):
        with self.store.connect() as conn:
            rows = conn.execute("SELECT * FROM requests WHERE status='running' FOR UPDATE").fetchall()
            for row in rows:
                data = row["data"]
                data["failure"] = {"category": "interrupted", "message": "Service restarted during review. Explicit retry is available.", "retryable": True}
                data["summary"] = data["failure"]["message"]
                conn.execute("UPDATE requests SET status='failed',data=%s WHERE id=%s", (Jsonb(data), row["id"]))
                self.store.audit(conn, row["actor"], row["workspace"], "request.interrupted", row["id"], "failed", row["trace_id"])