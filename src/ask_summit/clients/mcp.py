import asyncio
import json
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Any

import httpx
from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from pydantic import ValidationError

from ask_summit.config import Settings, get_settings
from mcps.ask_summit.contracts import DiscoveredToolMetadata

_REQUIRED_AGENT_TOOLS = frozenset({"get_incident_status", "inventory_access"})


class MCPClientError(RuntimeError):
    """Base class for safe OAuth/MCP client failures."""


class MCPAuthenticationError(MCPClientError):
    pass


class MCPAuthorizationError(MCPClientError):
    pass


class MCPTimeout(MCPClientError):
    pass


class MCPUnavailable(MCPClientError):
    pass


class MCPDiscoveryError(MCPClientError):
    pass


class MCPInvocationError(MCPClientError):
    pass


class OAuthClientCredentials:
    """Acquire and cache a client-credentials token without exposing it to graph state."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._transport = transport
        self._token: str | None = None
        self._expires_at = datetime.min.replace(tzinfo=UTC)
        self._lock = Lock()

    def get_access_token(self) -> str:
        with self._lock:
            if self._token and datetime.now(UTC) < self._expires_at:
                return self._token
            if not self.settings.mcp_agent_client_secret:
                raise MCPAuthenticationError("MCP agent client secret is not configured")
            try:
                with httpx.Client(
                    timeout=self.settings.mcp_timeout_seconds,
                    transport=self._transport,
                ) as client:
                    response = client.post(
                        self.settings.mcp_token_url,
                        data={
                            "grant_type": "client_credentials",
                            "client_id": self.settings.mcp_agent_client_id,
                            "client_secret": self.settings.mcp_agent_client_secret,
                            "scope": self.settings.mcp_agent_scopes,
                        },
                    )
            except httpx.TimeoutException as exc:
                raise MCPTimeout("OAuth token request timed out") from exc
            except httpx.RequestError as exc:
                raise MCPUnavailable("OAuth authorization server is unavailable") from exc

            if response.status_code in {400, 401}:
                raise MCPAuthenticationError("OAuth client authentication failed")
            if response.status_code == 403:
                raise MCPAuthorizationError("OAuth client is not allowed these scopes")
            if response.status_code >= 400:
                raise MCPUnavailable(
                    f"OAuth authorization server returned HTTP {response.status_code}"
                )
            try:
                payload = response.json()
                token = payload["access_token"]
                expires_in = int(payload.get("expires_in", 60))
            except (KeyError, TypeError, ValueError) as exc:
                raise MCPAuthenticationError("OAuth token response failed validation") from exc
            if not isinstance(token, str) or not token:
                raise MCPAuthenticationError("OAuth token response failed validation")
            self._token = token
            self._expires_at = datetime.now(UTC) + timedelta(
                seconds=max(1, expires_in - 15)
            )
            return token


def _normalize_tool_output(output: Any) -> dict[str, Any]:
    """Normalize LangChain's MCP content-block result into the server JSON object."""
    candidate = output
    if isinstance(output, list):
        text_blocks = [
            block.get("text")
            for block in output
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        if len(text_blocks) != 1 or not isinstance(text_blocks[0], str):
            raise MCPInvocationError("MCP tool returned unsupported content blocks")
        candidate = text_blocks[0]

    if isinstance(candidate, dict):
        return candidate
    if isinstance(candidate, str):
        try:
            parsed = json.loads(candidate)
        except ValueError as exc:
            raise MCPInvocationError("MCP tool returned invalid JSON") from exc
        if isinstance(parsed, dict):
            return parsed
    raise MCPInvocationError("MCP tool returned an unsupported response")


class MCPToolGateway:
    """Discover and invoke authenticated Streamable HTTP tools through the adapter."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        token_provider: OAuthClientCredentials | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._token_provider = token_provider or OAuthClientCredentials(self.settings)
        self._tools: dict[str, BaseTool] = {}
        self._lock = Lock()

    def _client(self) -> MultiServerMCPClient:
        token = self._token_provider.get_access_token()
        return MultiServerMCPClient(
            {
                "ask_summit": {
                    "transport": "streamable_http",
                    "url": self.settings.mcp_url,
                    "headers": {"Authorization": f"Bearer {token}"},
                    "timeout": self.settings.mcp_timeout_seconds,
                    "sse_read_timeout": self.settings.mcp_timeout_seconds,
                }
            },
            handle_tool_errors=False,
        )

    async def _discover(self) -> list[DiscoveredToolMetadata]:
        try:
            tools = await self._client().get_tools(server_name="ask_summit")
        except MCPClientError:
            raise
        except Exception as exc:
            raise MCPDiscoveryError(
                f"MCP tool discovery failed: {type(exc).__name__}"
            ) from exc
        discovered = {tool.name: tool for tool in tools}
        missing = sorted(_REQUIRED_AGENT_TOOLS - discovered.keys())
        if missing:
            raise MCPDiscoveryError(f"MCP discovery omitted required tools: {missing}")
        with self._lock:
            self._tools = discovered
        return [
            DiscoveredToolMetadata(
                name=tool.name,
                description=tool.description or "",
                args_schema=(
                    tool.args_schema
                    if isinstance(tool.args_schema, dict)
                    else tool.args_schema.model_json_schema()
                ),
            )
            for tool in tools
        ]

    def discover_tools(self) -> list[DiscoveredToolMetadata]:
        return asyncio.run(self._discover())

    async def _invoke(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            tool = self._tools.get(name)
        if tool is None:
            await self._discover()
            with self._lock:
                tool = self._tools.get(name)
        if tool is None:
            raise MCPDiscoveryError(f"MCP tool was not discovered: {name}")
        try:
            output = await tool.ainvoke(arguments)
        except MCPClientError:
            raise
        except Exception as exc:
            message = str(exc).lower()
            if "401" in message or "unauthorized" in message:
                raise MCPAuthenticationError("MCP authentication failed") from exc
            if "403" in message or "scope" in message:
                raise MCPAuthorizationError("MCP tool scope was rejected") from exc
            raise MCPInvocationError(
                f"MCP tool invocation failed: {type(exc).__name__}"
            ) from exc

        return _normalize_tool_output(output)

    def invoke_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            return asyncio.run(self._invoke(name, arguments))
        except ValidationError as exc:
            raise MCPInvocationError("MCP tool response failed validation") from exc
