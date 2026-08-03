from typing import Any, Literal

from pydantic import BaseModel, Field

from ask_summit.operations.models import Incident, InventoryProduct

MCPErrorCode = Literal[
    "authentication_required",
    "insufficient_scope",
    "validation_error",
    "not_found",
    "invalid_transition",
    "dependency_timeout",
    "dependency_unavailable",
    "dependency_error",
    "inventory_read_only",
]
InventoryAction = Literal["query", "update"]


class ToolFailure(BaseModel):
    code: MCPErrorCode
    message: str
    correlation_id: str


class IncidentToolResponse(BaseModel):
    ok: bool
    incident: Incident | None = None
    error: ToolFailure | None = None
    correlation_id: str


class InventoryToolResponse(BaseModel):
    ok: bool
    products: list[InventoryProduct] = Field(default_factory=list)
    error: ToolFailure | None = None
    correlation_id: str


class DiscoveredToolMetadata(BaseModel):
    """Small serializable projection used by agent traces and tests."""

    name: str
    description: str
    args_schema: dict[str, Any]
