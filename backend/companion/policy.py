from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID


class DomainError(Exception):
    def __init__(self, category: str, message: str, status: int = 400):
        super().__init__(message)
        self.category = category
        self.message = message
        self.status = status


@dataclass(frozen=True)
class Principal:
    actor: str
    role: str
    workspaces: tuple[str, ...]
    subject: str | None = None


def authenticate(token: str) -> Principal:
    identities = {
        "demo-operator": Principal("demo-operator", "operator", ("workspace-east",)),
        "demo-reviewer": Principal("demo-reviewer", "reviewer", ("workspace-east", "workspace-west")),
        "demo-auditor": Principal("demo-auditor", "auditor", ("workspace-east",)),
        "demo-admin": Principal("demo-admin", "administrator", ("workspace-east", "workspace-west")),
        "demo-subject": Principal("demo-subject", "subject", ("workspace-east",), "subject-alpha"),
    }
    if token not in identities:
        raise DomainError("unauthenticated", "A documented local demo identity is required.", 401)
    return identities[token]


def authorize(principal: Principal, workspace: str, operation="read"):
    if workspace not in principal.workspaces:
        raise DomainError("forbidden", "This identity cannot access this workspace.", 403)
    roles = {"read": {"operator", "reviewer", "auditor", "administrator", "subject"},
             "propose": {"operator", "administrator"}, "decide": {"reviewer", "administrator"},
             "configure": {"administrator"}}
    if principal.role not in roles.get(operation, set()):
        raise DomainError("forbidden", "This role cannot perform the requested operation.", 403)


def authorize_record(principal: Principal, workspace: str, record: dict, encounter: str | None = None):
    authorize(principal, workspace)
    permitted = record.get("workspace") == workspace
    permitted = permitted and (principal.role != "subject" or record.get("subject") == principal.subject)
    permitted = permitted and (encounter is None or record.get("encounter") == encounter)
    if not permitted:
        raise DomainError("not_found", "Resource not found within this identity's authorized scope.", 404)


def scoped_uri(uri: str, workspace: str) -> str:
    parsed = urlsplit(uri)
    parts = parsed.path.strip("/").split("/")
    if parsed.scheme != "context" or parsed.netloc != workspace or parsed.query or parsed.fragment or len(parts) != 2 or parts[0] != "records":
        raise DomainError("invalid_resource", "Use a discovered resource URI in the authorized workspace.", 422)
    try:
        parsed_id = UUID(parts[1])
        identifier = str(parsed_id)
    except ValueError as error:
        raise DomainError("invalid_resource", "Resource identifiers must be opaque UUIDs.", 422) from error
    if identifier != parts[1] or parsed_id.version != 4:
        raise DomainError("invalid_resource", "Resource identifier is not canonical.", 422)
    return identifier


def independent_checker(principal: Principal, workspace: str, maker: str):
    authorize(principal, workspace, "decide")
    if principal.actor == maker:
        raise DomainError("separation_of_duties", "A different authorized reviewer must decide this proposal.", 403)