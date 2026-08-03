from functools import lru_cache
from typing import Any

from ask_summit.clients.mcp import MCPToolGateway
from mcps.ask_summit.contracts import DiscoveredToolMetadata


@lru_cache
def get_mcp_gateway() -> MCPToolGateway:
    return MCPToolGateway()


def discover_company_tools() -> list[DiscoveredToolMetadata]:
    """Load authenticated company tools through MCP discovery."""
    return get_mcp_gateway().discover_tools()


def invoke_company_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Invoke one previously discovered MCP tool; never call Operations directly."""
    return get_mcp_gateway().invoke_tool(name, arguments)
