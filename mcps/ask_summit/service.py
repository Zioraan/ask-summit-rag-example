from collections.abc import Callable
from uuid import uuid4

from mcpauth.exceptions import BearerAuthExceptionCode, MCPAuthBearerAuthException
from mcpauth.types import AuthInfo
from pydantic import ValidationError

from ask_summit.clients.operations import (
    OperationsClient,
    OperationsConflict,
    OperationsError,
    OperationsNotFound,
    OperationsResponseError,
    OperationsTimeout,
    OperationsUnavailable,
)
from ask_summit.operations.models import (
    IncidentCreate,
    IncidentPriority,
    IncidentStatus,
    IncidentStatusUpdate,
)
from mcps.ask_summit.audit import MCPAuditStore
from mcps.ask_summit.contracts import (
    IncidentToolResponse,
    InventoryAction,
    InventoryToolResponse,
    ToolFailure,
)

INCIDENTS_READ_SCOPE = "incidents:read"
INCIDENTS_CREATE_SCOPE = "incidents:create"
INCIDENTS_UPDATE_SCOPE = "incidents:update-status"
INVENTORY_READ_SCOPE = "inventory:read"
SUPPORTED_SCOPES = [
    INCIDENTS_READ_SCOPE,
    INCIDENTS_CREATE_SCOPE,
    INCIDENTS_UPDATE_SCOPE,
    INVENTORY_READ_SCOPE,
]


class AskSummitMCPToolService:
    """Scoped MCP capabilities backed by the real Operations HTTP API."""

    def __init__(
        self,
        *,
        auth_info: Callable[[], AuthInfo | None],
        operations_client: OperationsClient,
        audit_store: MCPAuditStore,
    ) -> None:
        self._auth_info = auth_info
        self._operations = operations_client
        self._audit = audit_store

    @staticmethod
    def _correlation_id(value: str | None) -> str:
        return value.strip() if value and value.strip() else str(uuid4())

    @staticmethod
    def _identity(auth_info: AuthInfo | None) -> str:
        if auth_info is None:
            return "anonymous"
        return (
            auth_info.client_id
            or str(auth_info.claims.get("azp") or "")
            or auth_info.subject
        )

    def _authorize(
        self,
        *,
        tool_name: str,
        required_scope: str,
        correlation_id: str,
    ) -> AuthInfo:
        auth_info = self._auth_info()
        if auth_info is None:
            self._audit.append(
                client_identity="anonymous",
                tool_name=tool_name,
                authorization_outcome="denied",
                result_category="authentication_required",
                correlation_id=correlation_id,
            )
            raise MCPAuthBearerAuthException(BearerAuthExceptionCode.MISSING_BEARER_TOKEN)
        if required_scope not in auth_info.scopes:
            self._audit.append(
                client_identity=self._identity(auth_info),
                tool_name=tool_name,
                authorization_outcome="denied",
                result_category="insufficient_scope",
                correlation_id=correlation_id,
            )
            raise MCPAuthBearerAuthException(
                BearerAuthExceptionCode.MISSING_REQUIRED_SCOPES
            )
        return auth_info

    def _audit_result(
        self,
        *,
        auth_info: AuthInfo,
        tool_name: str,
        result_category: str,
        correlation_id: str,
    ) -> None:
        self._audit.append(
            client_identity=self._identity(auth_info),
            tool_name=tool_name,
            authorization_outcome="allowed",
            result_category=result_category,
            correlation_id=correlation_id,
        )

    @staticmethod
    def _failure(exc: OperationsError, correlation_id: str) -> ToolFailure:
        if isinstance(exc, OperationsNotFound):
            code = "not_found"
            message = "The requested operational record was not found."
        elif isinstance(exc, OperationsConflict):
            code = "invalid_transition"
            message = "The requested incident status transition is not allowed."
        elif isinstance(exc, OperationsTimeout):
            code = "dependency_timeout"
            message = "The Operations service timed out."
        elif isinstance(exc, OperationsUnavailable):
            code = "dependency_unavailable"
            message = "The Operations service is unavailable."
        else:
            code = "dependency_error"
            message = "The Operations service returned an unusable response."
        return ToolFailure(code=code, message=message, correlation_id=correlation_id)

    def _incident_failure(
        self,
        *,
        auth_info: AuthInfo,
        tool_name: str,
        failure: ToolFailure,
    ) -> IncidentToolResponse:
        self._audit_result(
            auth_info=auth_info,
            tool_name=tool_name,
            result_category=failure.code,
            correlation_id=failure.correlation_id,
        )
        return IncidentToolResponse(
            ok=False,
            error=failure,
            correlation_id=failure.correlation_id,
        )

    def get_incident_status(
        self,
        incident_id: str,
        correlation_id: str | None = None,
    ) -> IncidentToolResponse:
        tool_name = "get_incident_status"
        resolved_id = self._correlation_id(correlation_id)
        auth_info = self._authorize(
            tool_name=tool_name,
            required_scope=INCIDENTS_READ_SCOPE,
            correlation_id=resolved_id,
        )
        try:
            incident = self._operations.get_incident(incident_id)
        except OperationsError as exc:
            return self._incident_failure(
                auth_info=auth_info,
                tool_name=tool_name,
                failure=self._failure(exc, resolved_id),
            )
        self._audit_result(
            auth_info=auth_info,
            tool_name=tool_name,
            result_category="success",
            correlation_id=resolved_id,
        )
        return IncidentToolResponse(
            ok=True,
            incident=incident,
            correlation_id=resolved_id,
        )

    def create_incident(
        self,
        category: str,
        summary: str,
        priority: IncidentPriority = "normal",
        source: str = "mcp_client",
        correlation_id: str | None = None,
    ) -> IncidentToolResponse:
        tool_name = "create_incident"
        resolved_id = self._correlation_id(correlation_id)
        auth_info = self._authorize(
            tool_name=tool_name,
            required_scope=INCIDENTS_CREATE_SCOPE,
            correlation_id=resolved_id,
        )
        try:
            request = IncidentCreate(
                category=category,
                summary=summary,
                priority=priority,
                source=source,
            )
            incident = self._operations.create_incident(request)
        except (ValidationError, OperationsResponseError):
            return self._incident_failure(
                auth_info=auth_info,
                tool_name=tool_name,
                failure=ToolFailure(
                    code="validation_error",
                    message="The incident input failed validation.",
                    correlation_id=resolved_id,
                ),
            )
        except OperationsError as exc:
            return self._incident_failure(
                auth_info=auth_info,
                tool_name=tool_name,
                failure=self._failure(exc, resolved_id),
            )
        self._audit_result(
            auth_info=auth_info,
            tool_name=tool_name,
            result_category="success",
            correlation_id=resolved_id,
        )
        return IncidentToolResponse(ok=True, incident=incident, correlation_id=resolved_id)

    def transition_incident_status(
        self,
        incident_id: str,
        status: IncidentStatus,
        resolution: str | None = None,
        correlation_id: str | None = None,
    ) -> IncidentToolResponse:
        tool_name = "transition_incident_status"
        resolved_id = self._correlation_id(correlation_id)
        auth_info = self._authorize(
            tool_name=tool_name,
            required_scope=INCIDENTS_UPDATE_SCOPE,
            correlation_id=resolved_id,
        )
        try:
            incident = self._operations.transition_incident_status(
                incident_id,
                IncidentStatusUpdate(status=status, resolution=resolution),
            )
        except OperationsError as exc:
            return self._incident_failure(
                auth_info=auth_info,
                tool_name=tool_name,
                failure=self._failure(exc, resolved_id),
            )
        self._audit_result(
            auth_info=auth_info,
            tool_name=tool_name,
            result_category="success",
            correlation_id=resolved_id,
        )
        return IncidentToolResponse(ok=True, incident=incident, correlation_id=resolved_id)

    def inventory_access(
        self,
        action: InventoryAction,
        query: str,
        correlation_id: str | None = None,
    ) -> InventoryToolResponse:
        tool_name = "inventory_access"
        resolved_id = self._correlation_id(correlation_id)
        auth_info = self._authorize(
            tool_name=tool_name,
            required_scope=INVENTORY_READ_SCOPE,
            correlation_id=resolved_id,
        )
        if action == "update":
            failure = ToolFailure(
                code="inventory_read_only",
                message="Inventory is read-only; modification is not supported.",
                correlation_id=resolved_id,
            )
            self._audit_result(
                auth_info=auth_info,
                tool_name=tool_name,
                result_category=failure.code,
                correlation_id=resolved_id,
            )
            return InventoryToolResponse(
                ok=False,
                error=failure,
                correlation_id=resolved_id,
            )
        try:
            products = self._operations.search_inventory(query)
        except OperationsError as exc:
            failure = self._failure(exc, resolved_id)
            self._audit_result(
                auth_info=auth_info,
                tool_name=tool_name,
                result_category=failure.code,
                correlation_id=resolved_id,
            )
            return InventoryToolResponse(
                ok=False,
                error=failure,
                correlation_id=resolved_id,
            )
        category = "success" if products else "not_found"
        self._audit_result(
            auth_info=auth_info,
            tool_name=tool_name,
            result_category=category,
            correlation_id=resolved_id,
        )
        return InventoryToolResponse(
            ok=bool(products),
            products=products,
            error=(
                None
                if products
                else ToolFailure(
                    code="not_found",
                    message="No inventory products matched the query.",
                    correlation_id=resolved_id,
                )
            ),
            correlation_id=resolved_id,
        )
