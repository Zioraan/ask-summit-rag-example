from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

IncidentStatus = Literal[
    "open",
    "acknowledged",
    "in_progress",
    "waiting_for_attendee",
    "ready_for_pickup",
    "resolved",
    "closed",
    "cancelled",
]
IncidentPriority = Literal["low", "normal", "high", "urgent"]


class Incident(BaseModel):
    id: str
    category: str
    summary: str
    status: IncidentStatus
    priority: IncidentPriority
    source: str
    created_at: datetime
    updated_at: datetime
    resolution: str | None = None


class IncidentCreate(BaseModel):
    category: str = Field(min_length=2, max_length=64)
    summary: str = Field(min_length=5, max_length=500)
    priority: IncidentPriority = "normal"
    source: str = Field(default="operations_api", min_length=2, max_length=64)


class IncidentStatusUpdate(BaseModel):
    status: IncidentStatus
    resolution: str | None = Field(default=None, max_length=500)


class InventoryProduct(BaseModel):
    sku: str
    name: str
    category: str
    available_quantity: int = Field(ge=0)
    reserved_quantity: int = Field(ge=0)
    location: str
    updated_at: datetime
