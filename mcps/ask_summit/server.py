from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from mcpauth import MCPAuth
from mcpauth.config import AuthServerConfig, AuthServerType
from mcpauth.types import AuthInfo, ResourceServerConfig, ResourceServerMetadata
from mcpauth.utils import fetch_server_config
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from ask_summit.clients.operations import OperationsClient
from ask_summit.config import Settings, get_settings
from ask_summit.operations.models import IncidentPriority, IncidentStatus
from mcps.ask_summit.audit import MCPAuditStore
from mcps.ask_summit.contracts import (
    IncidentToolResponse,
    InventoryAction,
    InventoryToolResponse,
)
from mcps.ask_summit.service import (
    INCIDENTS_CREATE_SCOPE,
    INCIDENTS_READ_SCOPE,
    INCIDENTS_UPDATE_SCOPE,
    INVENTORY_READ_SCOPE,
    SUPPORTED_SCOPES,
    AskSummitMCPToolService,
)


def build_mcp_server(service: AskSummitMCPToolService) -> FastMCP:
    """Register fully described company tools on a stateless HTTP MCP server."""
    mcp = FastMCP(
        name="Ask Summit Company Tools",
        instructions=(
            "Use these scoped tools for live Ask Summit incident and inventory data. "
            "Inventory is always read-only. Stable event facts belong to the RAG service."
        ),
        stateless_http=True,
        json_response=True,
    )

    @mcp.tool(
        name="get_incident_status",
        title="Get Ask Summit incident status",
        description=(
            "Read one incident by an identifier such as ASK-2026-1042. "
            "Requires scope incidents:read. Has no side effects. Returns a typed incident "
            "or a structured not_found/dependency error with a correlation identifier."
        ),
        annotations=ToolAnnotations(
            title="Get incident status",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=True,
        ),
        meta={
            "security": {"required_scopes": [INCIDENTS_READ_SCOPE]},
            "errors": ["not_found", "dependency_timeout", "dependency_unavailable"],
        },
        structured_output=True,
    )
    def get_incident_status(
        incident_id: str,
        correlation_id: str | None = None,
    ) -> IncidentToolResponse:
        return service.get_incident_status(incident_id, correlation_id)

    @mcp.tool(
        name="create_incident",
        title="Create an Ask Summit incident",
        description=(
            "Create a fictional Ask Summit support incident in open status. "
            "Requires scope incidents:create. This tool creates one record and never changes "
            "inventory. Returns the created incident or a structured validation/dependency error."
        ),
        annotations=ToolAnnotations(
            title="Create incident",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=True,
        ),
        meta={
            "security": {"required_scopes": [INCIDENTS_CREATE_SCOPE]},
            "side_effects": "Creates one incident with status open",
            "errors": ["validation_error", "dependency_timeout", "dependency_unavailable"],
        },
        structured_output=True,
    )
    def create_incident(
        category: str,
        summary: str,
        priority: IncidentPriority = "normal",
        source: str = "mcp_client",
        correlation_id: str | None = None,
    ) -> IncidentToolResponse:
        return service.create_incident(
            category,
            summary,
            priority,
            source,
            correlation_id,
        )

    @mcp.tool(
        name="transition_incident_status",
        title="Transition an Ask Summit incident status",
        description=(
            "Apply one validated lifecycle transition through the dedicated status endpoint. "
            "Requires scope incidents:update-status. This is not a generic incident update. "
            "Returns invalid_transition when the requested lifecycle edge is not allowed."
        ),
        annotations=ToolAnnotations(
            title="Transition incident status",
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=True,
        ),
        meta={
            "security": {"required_scopes": [INCIDENTS_UPDATE_SCOPE]},
            "side_effects": "Changes only incident status and optional resolution",
            "errors": [
                "not_found",
                "invalid_transition",
                "dependency_timeout",
                "dependency_unavailable",
            ],
        },
        structured_output=True,
    )
    def transition_incident_status(
        incident_id: str,
        status: IncidentStatus,
        resolution: str | None = None,
        correlation_id: str | None = None,
    ) -> IncidentToolResponse:
        return service.transition_incident_status(
            incident_id,
            status,
            resolution,
            correlation_id,
        )

    @mcp.tool(
        name="inventory_access",
        title="Query read-only Ask Summit inventory",
        description=(
            "Query inventory by product name, SKU, or category with action=query. "
            "Requires scope inventory:read and has no write permission. If action=update is "
            "requested, the server explicitly returns inventory_read_only without modifying data."
        ),
        annotations=ToolAnnotations(
            title="Read-only inventory access",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=True,
        ),
        meta={
            "security": {"required_scopes": [INVENTORY_READ_SCOPE]},
            "side_effects": "None; update attempts are explicitly rejected",
            "errors": [
                "inventory_read_only",
                "not_found",
                "dependency_timeout",
                "dependency_unavailable",
            ],
        },
        structured_output=True,
    )
    def inventory_access(
        action: InventoryAction,
        query: str,
        correlation_id: str | None = None,
    ) -> InventoryToolResponse:
        return service.inventory_access(action, query, correlation_id)

    return mcp


async def _health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


def create_app(
    *,
    settings: Settings | None = None,
    auth_server_config: AuthServerConfig | None = None,
    verify_access_token: Callable[[str], AuthInfo] | None = None,
    operations_client: OperationsClient | None = None,
    audit_store: MCPAuditStore | None = None,
) -> Starlette:
    """Build the protected-resource ASGI app; uvicorn should use --factory."""
    resolved_settings = settings or get_settings()
    resolved_auth_server = auth_server_config or fetch_server_config(
        resolved_settings.mcp_auth_issuer,
        AuthServerType.OIDC,
    )
    mcp_auth = MCPAuth(
        protected_resources=[
            ResourceServerConfig(
                metadata=ResourceServerMetadata(
                    resource=resolved_settings.mcp_resource_url,
                    resource_name="Ask Summit Company Tools",
                    resource_documentation=(
                        "https://github.com/Zioraan/ask-summit-rag-example"
                    ),
                    authorization_servers=[resolved_auth_server],
                    scopes_supported=SUPPORTED_SCOPES,
                )
            )
        ]
    )
    resolved_audit_store = audit_store or MCPAuditStore(resolved_settings.mcp_audit_path)
    service = AskSummitMCPToolService(
        auth_info=lambda: mcp_auth.auth_info,
        operations_client=operations_client or OperationsClient(resolved_settings),
        audit_store=resolved_audit_store,
    )
    mcp = build_mcp_server(service)

    @asynccontextmanager
    async def lifespan(_: Starlette):
        async with mcp.session_manager.run():
            yield

    verifier: Any = verify_access_token or "jwt"
    bearer_auth = Middleware(
        mcp_auth.bearer_auth_middleware(
            verifier,
            audience=resolved_settings.mcp_resource_url,
            resource=resolved_settings.mcp_resource_url,
        )
    )
    app = Starlette(
        routes=[
            Route("/health", endpoint=_health),
            *mcp_auth.resource_metadata_router().routes,
            Mount("/", app=mcp.streamable_http_app(), middleware=[bearer_auth]),
        ],
        lifespan=lifespan,
    )
    app.state.mcp = mcp
    app.state.audit_store = resolved_audit_store
    return app
