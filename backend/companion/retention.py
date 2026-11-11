"""Owner-only, approval-gated retention for terminal synthetic request rows."""

import argparse
import json
import os
import re
from datetime import datetime, timezone
from uuid import uuid4

from .store import Store

REFERENCE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9._:-]{5,79}$")
TERMINAL = ("completed", "partial", "failed", "cancelled", "approved", "rejected")


def plan(connection, now=None):
    now = now or datetime.now(timezone.utc)
    summary = []
    for policy in connection.execute("SELECT workspace,terminal_request_days,enabled FROM retention_policies ORDER BY workspace").fetchall():
        eligible = connection.execute(
            """SELECT count(*) AS eligible FROM requests r
               WHERE r.workspace=%s AND r.status=ANY(%s)
                 AND r.created_at < %s - (%s * interval '1 day')
                 AND NOT EXISTS(SELECT 1 FROM legal_holds h WHERE h.request_id=r.id)""",
            (policy["workspace"], list(TERMINAL), now, policy["terminal_request_days"]),
        ).fetchone()["eligible"]
        summary.append({"workspace": policy["workspace"], "enabled": policy["enabled"],
                        "retention_days": policy["terminal_request_days"], "eligible": eligible})
    return summary


def approved_reference(value):
    if not REFERENCE_PATTERN.fullmatch(value or ""):
        raise ValueError("An approved change reference (6-80 safe characters) is required.")
    return value


def set_policy(store, workspace, days, reference):
    if workspace not in {"workspace-east", "workspace-west"} or not 30 <= days <= 3650:
        raise ValueError("Use a registered workspace and retention period from 30 to 3650 days.")
    with store.connect() as connection:
        connection.execute("UPDATE retention_policies SET terminal_request_days=%s,enabled=true,updated_at=now() WHERE workspace=%s", (days, workspace))
        store.audit(connection, "retention-controller", workspace, "retention.policy_enabled", reference, f"{days} days", uuid4().hex)


def add_hold(store, request_id, reason, actor):
    if not 8 <= len(reason.strip()) <= 500 or len(actor.strip()) < 2:
        raise ValueError("A specific legal-hold reason and responsible actor are required.")
    with store.connect() as connection:
        request = connection.execute("SELECT workspace FROM requests WHERE id=%s", (request_id,)).fetchone()
        if not request:
            raise ValueError("Request not found.")
        connection.execute("INSERT INTO legal_holds(request_id,reason,created_by) VALUES(%s,%s,%s) ON CONFLICT(request_id) DO UPDATE SET reason=EXCLUDED.reason,created_by=EXCLUDED.created_by,created_at=now()", (request_id, reason.strip(), actor.strip()))
        store.audit(connection, actor.strip(), request["workspace"], "retention.legal_hold_added", request_id, "held", uuid4().hex)


def release_hold(store, request_id, reference, actor):
    with store.connect() as connection:
        row = connection.execute("SELECT r.workspace FROM legal_holds h JOIN requests r ON r.id=h.request_id WHERE h.request_id=%s", (request_id,)).fetchone()
        if not row:
            raise ValueError("Legal hold not found.")
        connection.execute("DELETE FROM legal_holds WHERE request_id=%s", (request_id,))
        store.audit(connection, actor, row["workspace"], "retention.legal_hold_released", reference, request_id, uuid4().hex)


def apply_retention(store, limit):
    deleted = 0
    with store.connect() as connection:
        for policy in connection.execute("SELECT workspace,terminal_request_days,enabled FROM retention_policies ORDER BY workspace").fetchall():
            if not policy["enabled"]:
                continue
            rows = connection.execute(
                """SELECT r.id,r.workspace FROM requests r
                   WHERE r.workspace=%s AND r.status=ANY(%s)
                     AND r.created_at < now() - (%s * interval '1 day')
                     AND NOT EXISTS(SELECT 1 FROM legal_holds h WHERE h.request_id=r.id)
                   ORDER BY r.created_at LIMIT %s FOR UPDATE OF r SKIP LOCKED""",
                (policy["workspace"], list(TERMINAL), policy["terminal_request_days"], limit - deleted),
            ).fetchall()
            for row in rows:
                store.audit(connection, "retention-controller", row["workspace"], "request.retention_deleted", row["id"], "expired_terminal_record", uuid4().hex)
                connection.execute("DELETE FROM feedback WHERE request_id=%s", (row["id"],))
                connection.execute("DELETE FROM requests WHERE id=%s", (row["id"],))
                deleted += 1
                if deleted >= limit:
                    return deleted
    return deleted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    configure = commands.add_parser("enable-policy")
    configure.add_argument("--workspace", required=True)
    configure.add_argument("--days", required=True, type=int)
    configure.add_argument("--approval-reference", required=True)
    hold = commands.add_parser("hold")
    hold.add_argument("--request-id", required=True)
    hold.add_argument("--reason", required=True)
    hold.add_argument("--actor", required=True)
    release = commands.add_parser("release-hold")
    release.add_argument("--request-id", required=True)
    release.add_argument("--approval-reference", required=True)
    release.add_argument("--actor", required=True)
    commands.add_parser("plan")
    apply = commands.add_parser("apply")
    apply.add_argument("--limit", type=int, default=100, choices=range(1, 1001))
    arguments = parser.parse_args()
    store = Store(os.environ["DATABASE_URL"])
    if arguments.command == "enable-policy":
        reference = approved_reference(arguments.approval_reference)
        set_policy(store, arguments.workspace, arguments.days, reference)
        output = {"status": "enabled", "workspace": arguments.workspace, "days": arguments.days, "approval_reference": reference}
    elif arguments.command == "hold":
        add_hold(store, arguments.request_id, arguments.reason, arguments.actor)
        output = {"status": "held", "request_id": arguments.request_id}
    elif arguments.command == "release-hold":
        reference = approved_reference(arguments.approval_reference)
        release_hold(store, arguments.request_id, reference, arguments.actor)
        output = {"status": "released", "request_id": arguments.request_id, "approval_reference": reference}
    elif arguments.command == "plan":
        with store.connect() as connection:
            output = {"status": "dry_run", "workspaces": plan(connection)}
    else:
        output = {"status": "applied", "deleted_terminal_requests": apply_retention(store, arguments.limit), "limit": arguments.limit}
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()