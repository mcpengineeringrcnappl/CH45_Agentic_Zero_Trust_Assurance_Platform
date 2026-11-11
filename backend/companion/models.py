from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Identifier = Annotated[str, Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")]
Workspace = Literal["workspace-east", "workspace-west"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Record(Contract):
    id: Identifier
    workspace: Workspace
    subject: str
    encounter: str
    title: str
    kind: str
    version: int = Field(ge=1)
    data: dict
    source: str
    observed_at: str


class Evaluation(Contract):
    chapter: int
    capability: str
    allowed: bool
    summary: str
    facts: dict
    sources: list[str]
    limitations: list[str]
    proposed_patch: dict = Field(default_factory=dict)


class Page(Contract):
    records: list[Record]
    total: int
    limit: int
    offset: int


class WorkflowInput(Contract):
    workspace: Workspace
    record_id: Identifier
    parameters: dict = Field(default_factory=dict)
    intent: Literal["inspect", "propose"] = "inspect"
    reason: str = Field(min_length=12, max_length=500)


class Decision(Contract):
    workspace: Workspace
    decision: Literal["approve", "reject"]


class Feedback(Contract):
    rating: int = Field(ge=1, le=5, strict=True)
    reason: str = Field(min_length=3, max_length=500)
    unsafe: bool = False


class Configuration(Contract):
    workspace: Workspace
    enabled: bool


class RequestRecord(BaseModel):
    id: str
    actor: str
    workspace: Workspace
    record_id: str
    status: Literal["running", "completed", "partial", "failed", "cancelled", "pending", "approved", "rejected"]
    data: dict
    trace_id: str
    created_at: datetime
    expires_at: datetime
    checker: str | None = None


class ErrorDetail(Contract):
    category: str
    message: str
    retryable: bool
    correlation_id: str
    request_id: str | None = None


class ErrorEnvelope(Contract):
    error: ErrorDetail