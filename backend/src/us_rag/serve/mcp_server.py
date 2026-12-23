"""The MCP server: the agent's tools for other LLM applications (R1_lld.md §13).
Owner: engineer I.

The installed library is mcp 2.x: `from mcp.server import MCPServer`, `@server.tool()`,
`server.run("stdio")`. Examples written for 1.x (`FastMCP`) do not apply.
"""

from __future__ import annotations

from collections.abc import Callable

import psycopg
from mcp.server import MCPServer

from us_rag.db import connect_ro
from us_rag.models.base import ModelSet
from us_rag.settings import Settings


def create_server(settings: Settings | None = None, models: ModelSet | None = None,
                  connect: Callable[[], psycopg.Connection] = connect_ro) -> MCPServer:
    """STUB. Five tools with the names and arguments of agent/actions.py, plus a required
    `as_of` (YYYY-MM-DD), calling agent/tools.py on a read-only connection.

    `calculate` differs, because a server keeps no result list between calls: its `inputs`
    are two lookups, [{"company", "metric", "period"}, ...]. The server looks both up and
    calculates, so a caller still cannot type in a number. A ToolError is returned as the
    tool's error message.
    """
    raise NotImplementedError("engineer I: create_server")


def main() -> None:
    """STUB. Run over stdio: `uv run --no-sync python -m us_rag.serve.mcp_server`. Nothing but
    protocol messages may be printed to stdout."""
    raise NotImplementedError("engineer I: mcp main")


if __name__ == "__main__":
    main()
