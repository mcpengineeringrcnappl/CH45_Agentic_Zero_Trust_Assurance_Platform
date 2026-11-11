"""Chapter 45 primary MCP server; fixed trusted subprocess only."""
import argparse
import os
from companion.mcp_server import build_server
from companion.store import Store

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("actor", "workspace", "trace"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    build_server(Store(os.environ["DATABASE_URL"]), args.actor, args.workspace, args.trace, "primary").run(transport="stdio")
