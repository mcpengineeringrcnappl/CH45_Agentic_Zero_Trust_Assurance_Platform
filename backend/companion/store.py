from .migrations import apply_migrations
import hashlib
import json
import uuid
from datetime import datetime, timezone
import jsonschema
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .config import PROFILE, domain
from .models import Evaluation, Record
from .policy import DomainError, authenticate, authorize, authorize_record, independent_checker

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()

class Store:

    def __init__(self, dsn):
        self.dsn = dsn

    def connect(self):
        return psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=3, options='-c statement_timeout=5000 -c lock_timeout=3000')

    def initialize(self, migrate=True):
        with self.connect() as conn:
            if migrate:
                apply_migrations(conn)
            for fixture in PROFILE['records']:
                record = {**fixture, 'version': 1, 'source': f"sandbox://chapter-{PROFILE['chapter']}/{fixture['id']}", 'observed_at': datetime.now(timezone.utc).isoformat()}
                Record.model_validate(record)
                conn.execute('INSERT INTO records VALUES(%s,%s,%s) ON CONFLICT DO NOTHING', (record['id'], record['workspace'], Jsonb(record)))
            for workspace in ('workspace-east', 'workspace-west'):
                for name in [item['name'] for item in PROFILE['capabilities']] + ['context_resource', 'longitudinal_resource', 'guided_review', 'decide_review']:
                    conn.execute('INSERT INTO capabilities(workspace,name) VALUES(%s,%s) ON CONFLICT DO NOTHING', (workspace, name))

    def guard(self, actor, workspace, capability=None, operation='read'):
        principal = authenticate(actor)
        authorize(principal, workspace, operation)
        if capability:
            with self.connect() as conn:
                row = conn.execute('SELECT enabled FROM capabilities WHERE workspace=%s AND name=%s', (workspace, capability)).fetchone()
            if not row or not row['enabled']:
                raise DomainError('capability_disabled', 'The administrator disabled this capability in this workspace.', 409)
        return principal

    def read(self, actor, workspace, identifier, capability=None, encounter=None):
        principal = self.guard(actor, workspace, capability)
        with self.connect() as conn:
            row = conn.execute('SELECT data FROM records WHERE id=%s AND workspace=%s', (identifier, workspace)).fetchone()
        if not row:
            raise DomainError('not_found', "Resource not found within this identity's authorized scope.", 404)
        record = row['data']
        authorize_record(principal, workspace, record, encounter)
        return Record.model_validate(record).model_dump()

    def page(self, actor, workspace, limit=20, offset=0):
        principal = self.guard(actor, workspace)
        with self.connect() as conn:
            rows = conn.execute("SELECT data FROM records WHERE workspace=%s AND (%s OR data->>'subject'=%s) ORDER BY id LIMIT %s OFFSET %s", (workspace, principal.role != 'subject', principal.subject, limit, offset)).fetchall()
            total = conn.execute("SELECT count(*) AS total FROM records WHERE workspace=%s AND (%s OR data->>'subject'=%s)", (workspace, principal.role != 'subject', principal.subject)).fetchone()['total']
        return {'records': [row['data'] for row in rows], 'total': total, 'limit': limit, 'offset': offset}

    def evaluate(self, actor, workspace, identifier, capability, parameters):
        self.guard(actor, workspace, capability)
        self.validate_parameters(parameters)
        if PROFILE['chapter'] == 32:
            with self.connect() as conn:
                bucket = datetime.now(timezone.utc).strftime('%Y%m%d%H%M')
                count = conn.execute('INSERT INTO quotas VALUES(%s,%s,1) ON CONFLICT(actor,bucket) DO UPDATE SET count=quotas.count+1 RETURNING count', (actor, bucket)).fetchone()['count']
            if count > 60:
                raise DomainError('quota_exceeded', 'The gateway allows 60 local evaluations per actor per minute.', 429)
        record = self.read(actor, workspace, identifier)
        jsonschema.validate(record['data'], PROFILE['record_schema'])
        result = domain.evaluate(record, parameters)
        return Evaluation(chapter=PROFILE['chapter'], capability=capability, sources=[record['source']], limitations=PROFILE['limitations'], **result).model_dump()

    def validate_parameters(self, parameters):
        if len(json.dumps(parameters)) > 4096:
            raise DomainError('validation', 'Parameters exceed the bounded contract.', 422)
        try:
            jsonschema.validate(parameters, PROFILE['parameter_schema'], format_checker=jsonschema.FormatChecker())
        except jsonschema.ValidationError as error:
            raise DomainError('validation', "Parameters do not match this chapter's published schema.", 422) from error

    def audit(self, conn, actor, workspace, action, resource, decision, trace):
        conn.execute('SELECT pg_advisory_xact_lock(12045)')
        row = conn.execute('SELECT entry_hash FROM evidence ORDER BY id DESC LIMIT 1').fetchone()
        previous = row['entry_hash'] if row else '0' * 64
        body = {'actor': actor, 'workspace': workspace, 'action': action, 'resource': resource, 'decision': decision, 'trace_id': trace, 'timestamp': datetime.now(timezone.utc).isoformat()}
        entry_hash = digest({'previous': previous, 'body': body})
        conn.execute('INSERT INTO evidence(body,previous_hash,entry_hash) VALUES(%s,%s,%s)', (Jsonb(body), previous, entry_hash))

    def event(self, actor, workspace, action, resource, decision, trace):
        with self.connect() as conn:
            self.audit(conn, actor, workspace, action, resource, decision, trace)

    def existing(self, actor, payload, key):
        self.read(actor, payload.workspace, payload.record_id)
        with self.connect() as conn:
            row = conn.execute('SELECT * FROM requests WHERE actor=%s AND workspace=%s AND key=%s', (actor, payload.workspace, key)).fetchone()
        if row and row['payload_hash'] != digest(payload.model_dump()):
            raise DomainError('idempotency_conflict', 'This key already belongs to a different request payload.', 409)
        return row

    def save(self, actor, payload, key, result, trace):
        operation = 'propose' if payload.intent == 'propose' else 'read'
        self.guard(actor, payload.workspace, operation=operation)
        snapshot = result['context']
        current = self.read(actor, payload.workspace, payload.record_id)
        if digest(current) != digest(snapshot):
            raise DomainError('stale_version', 'Resource changed while the workflow was evaluated; request a fresh preview.', 409)
        if payload.intent == 'propose' and (PROFILE['read_only'] or not all((item['allowed'] for item in result['evaluations']))):
            raise DomainError('policy_denied', 'This result is read-only or its domain policy denies the proposed sandbox change.', 403)
        data = {**result, 'snapshot': snapshot, 'reason': payload.reason, 'intent': payload.intent, 'parameters': payload.parameters}
        status = 'pending' if payload.intent == 'propose' else 'completed'
        with self.connect() as conn:
            row = conn.execute('INSERT INTO requests(id,actor,workspace,record_id,key,payload_hash,status,data,trace_id) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(actor,workspace,key) DO NOTHING RETURNING *', (str(uuid.uuid4()), actor, payload.workspace, payload.record_id, key, digest(payload.model_dump()), status, Jsonb(data), trace)).fetchone()
            if row:
                self.audit(conn, actor, payload.workspace, 'request.created', row['id'], status, trace)
        return row or self.existing(actor, payload, key)

    def request(self, actor, workspace, identifier):
        principal = self.guard(actor, workspace)
        with self.connect() as conn:
            row = conn.execute('SELECT * FROM requests WHERE id=%s AND workspace=%s AND (%s OR actor=%s)', (identifier, workspace, principal.role in {'reviewer', 'auditor', 'administrator'}, actor)).fetchone()
        if not row:
            raise DomainError('not_found', 'Request not found within the permitted record scope.', 404)
        self.read(actor, workspace, row['record_id'])
        return row

    def decide(self, actor, workspace, identifier, decision, trace):
        principal = self.guard(actor, workspace, 'decide_review', 'decide')
        with self.connect() as conn:
            row = conn.execute('SELECT * FROM requests WHERE id=%s AND workspace=%s FOR UPDATE', (identifier, workspace)).fetchone()
            if not row:
                raise DomainError('not_found', 'Proposal not found in this workspace.', 404)
            independent_checker(principal, workspace, row['actor'])
            target = 'approved' if decision == 'approve' else 'rejected'
            if row['status'] == target:
                return row
            if row['status'] != 'pending':
                raise DomainError('decision_conflict', 'The request no longer accepts this decision.', 409)
            data = row['data']
            if decision == 'approve':
                if PROFILE['read_only'] or row['expires_at'] <= datetime.now(timezone.utc):
                    raise DomainError('proposal_expired', 'This proposal is read-only or expired; request a fresh review.', 409)
                current = conn.execute('SELECT data FROM records WHERE id=%s AND workspace=%s FOR UPDATE', (row['record_id'], workspace)).fetchone()['data']
                if digest(current) != digest(data['snapshot']):
                    raise DomainError('stale_version', 'Resource changed since preview; no sandbox update was applied.', 409)
                for evaluation in data['evaluations']:
                    self.guard(actor, workspace, evaluation['capability'])
                    if not evaluation['allowed']:
                        raise DomainError('policy_denied', 'Domain policy rejected this proposal.', 403)
                if not domain.evaluate(current, data['parameters'])['allowed']:
                    raise DomainError('policy_denied', 'Current domain policy rejected this proposal.', 403)
                patch = data['evaluations'][0].get('proposed_patch', {})
                current['data'].update(patch)
                current['data']['review_state'] = 'reviewed'
                current['version'] += 1
                data['applied_version'] = current['version']
                conn.execute('UPDATE records SET data=%s WHERE id=%s', (Jsonb(current), current['id']))
            updated = conn.execute('UPDATE requests SET status=%s,checker=%s,data=%s WHERE id=%s RETURNING *', (target, actor, Jsonb(data), identifier)).fetchone()
            self.audit(conn, actor, workspace, 'approval.decided', identifier, target, trace)
        return updated

    def history(self, actor, workspace, limit, offset):
        principal = self.guard(actor, workspace)
        with self.connect() as conn:
            rows = conn.execute('SELECT * FROM requests WHERE workspace=%s AND (%s OR actor=%s) ORDER BY created_at DESC LIMIT %s OFFSET %s', (workspace, principal.role in {'reviewer', 'auditor', 'administrator'}, actor, limit, offset)).fetchall()
        return rows

    def evidence(self, actor, workspace):
        principal = self.guard(actor, workspace)
        with self.connect() as conn:
            rows = conn.execute('SELECT * FROM evidence ORDER BY id').fetchall()
        previous = '0' * 64
        verified = True
        permitted = []
        for row in rows:
            verified = verified and row['previous_hash'] == previous and (row['entry_hash'] == digest({'previous': previous, 'body': row['body']}))
            previous = row['entry_hash']
            if row['body']['workspace'] == workspace and (principal.role in {'reviewer', 'auditor', 'administrator'} or row['body']['actor'] == actor):
                permitted.append(row)
        return {'events': permitted[-100:][::-1], 'chain_verified': verified, 'storage': 'hash-linked lab evidence; not immutable production storage'}

    def configurations(self, actor, workspace):
        self.guard(actor, workspace)
        with self.connect() as conn:
            return {row['name']: row['enabled'] for row in conn.execute('SELECT name,enabled FROM capabilities WHERE workspace=%s', (workspace,)).fetchall()}

    def configure(self, actor, workspace, name, enabled, trace):
        self.guard(actor, workspace, operation='configure')
        with self.connect() as conn:
            row = conn.execute('UPDATE capabilities SET enabled=%s WHERE workspace=%s AND name=%s RETURNING name,enabled', (enabled, workspace, name)).fetchone()
            if not row:
                raise DomainError('not_found', 'Only registered capabilities can be configured.', 404)
            self.audit(conn, actor, workspace, 'capability.configured', name, str(enabled), trace)
        return row

    def feedback(self, actor, workspace, identifier, data, trace):
        self.request(actor, workspace, identifier)
        with self.connect() as conn:
            conn.execute('INSERT INTO feedback VALUES(%s,%s,%s) ON CONFLICT(request_id,actor) DO UPDATE SET data=EXCLUDED.data', (identifier, actor, Jsonb(data)))
            self.audit(conn, actor, workspace, 'feedback.saved', identifier, 'rated', trace)
        return {'saved': True}
