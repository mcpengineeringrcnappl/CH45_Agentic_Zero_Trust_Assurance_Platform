import asyncio
import json
import os
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.shared.exceptions import MCPError

from .config import PROFILE, PROJECT
from .policy import DomainError

PROTOCOL = "2026-07-28"


def leaves(group):
    for child in group.exceptions:
        if isinstance(child, BaseExceptionGroup):
            yield from leaves(child)
        else:
            yield child


class Adapter:
    def __init__(self, store, tracer):
        self.store, self.tracer = store, tracer
        self.failures, self.retry_after = 0, 0

    @asynccontextmanager
    async def connect(self, actor, workspace, trace, slot="primary"):
        self.store.guard(actor, workspace)
        if slot not in PROFILE["servers"]:
            raise DomainError("forbidden", "Only fixed registered server processes are permitted.", 403)
        if self.failures >= 3 and time.monotonic() < self.retry_after:
            raise DomainError("dependency_unavailable", "MCP circuit is cooling down for 15 seconds.", 503)
        entry = PROJECT / "backend" / ("domain_mcp.py" if slot == "primary" else "reference_mcp.py")
        params = StdioServerParameters(command=sys.executable, args=[str(entry), "--actor", actor, "--workspace", workspace, "--trace", trace],
            env={"DATABASE_URL": self.store.dsn, "CHAPTER_PATH": str(PROJECT), "PYTHONPATH": str(Path(__file__).resolve().parent.parent), "PYTHONDONTWRITEBYTECODE": "1", "LANGSMITH_TRACING": "false", "LANGCHAIN_TRACING_V2": "false"})
        try:
            async with asyncio.timeout(30):
                async with Client(params, read_timeout_seconds=8) as client:
                    if client.protocol_version != PROTOCOL:
                        raise DomainError("protocol_mismatch", "An unapproved MCP baseline was negotiated.", 502)
                    yield client
            self.failures = 0
        except ExceptionGroup as error:
            errors = list(leaves(error))
            domain = next((item for item in errors if isinstance(item, DomainError)), None)
            if domain:
                raise domain from error
            self.failures += 1
            self.retry_after = time.monotonic() + 15
            raise DomainError("dependency_unavailable", "MCP session failed; retry safely with the same command identity.", 503) from error
        except (TimeoutError, OSError, MCPError) as error:
            self.failures += 1
            self.retry_after = time.monotonic() + 15
            raise DomainError("dependency_unavailable", "MCP dependency unavailable; retry safely.", 503) from error

    async def invoke(self, client, actor, workspace, name, arguments, trace):
        if name != "list_contexts":
            self.store.guard(actor, workspace, name)
        outcome = "failed"
        try:
            with self.tracer.start_as_current_span("mcp.tools.call") as span:
                span.set_attribute("rpc.method", "tools/call")
                result = await client.call_tool(name, arguments)
            if result.is_error:
                text = "\n".join(item.text for item in result.content if item.type == "text")
                try:
                    detail = json.loads(text.removeprefix(f"Error executing tool {name}: "))
                except json.JSONDecodeError as error:
                    raise DomainError("provider_contract", "MCP returned an invalid structured error.", 502) from error
                raise DomainError(detail["category"], detail["message"], int(detail["status"]))
            if not isinstance(result.structured_content, dict):
                raise DomainError("provider_contract", "MCP returned no structured object.", 502)
            outcome = "completed"
            return result.structured_content
        finally:
            self.store.event(actor, workspace, "tool." + name, arguments.get("record_id", arguments.get("request_id", workspace)), outcome, trace)

    async def catalogue(self, actor, workspace, trace):
        config = self.store.configurations(actor, workspace)
        found = []
        for slot in PROFILE["servers"]:
            async with self.connect(actor, workspace, trace, slot) as client:
                tools = (await client.list_tools()).tools
                resources = (await client.list_resource_templates()).resource_templates
                prompts = (await client.list_prompts()).prompts
                found.extend({"name": item.name, "kind": "tool", "description": item.description, "input_schema": item.input_schema, "output_schema": item.output_schema, "annotations": item.annotations.model_dump(mode="json", by_alias=True) if item.annotations else {}, "server": slot} for item in tools if config.get(item.name, True))
                found.extend({"name": item.name, "kind": "resource", "description": "Opaque, scoped read-only resource template", "uri": str(item.uri_template), "server": slot} for item in resources if config.get(item.name))
                found.extend({"name": item.name, "kind": "prompt", "description": item.description, "version": "1.0", "server": slot} for item in prompts if config.get(item.name))
        return [{**item, "owner": PROFILE["domain"] + " engineering", "protocol_version": PROTOCOL} for item in found]