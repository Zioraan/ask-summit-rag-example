from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

MemoryCategory = Literal["response_preference", "session_preference", "time_preference"]
MemoryOutcome = Literal["pending", "approved", "rejected", "edited", "ambiguous"]


class MemoryProposalView(BaseModel):
    proposal_id: str
    category: MemoryCategory
    key: str
    value: str
    prompt: str


class MemoryProposalRecord(BaseModel):
    proposal_id: str
    profile_id: str
    category: MemoryCategory
    key: str
    value: str
    reason: str
    status: MemoryOutcome
    edited_value: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class MemoryEntry(BaseModel):
    memory_id: str
    profile_id: str
    category: MemoryCategory
    key: str
    value: str
    source_proposal_id: str
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class DecisionResult(BaseModel):
    outcome: Literal["approved", "rejected", "edited", "ambiguous"]
    edited_value: str | None = None
    remainder: str | None = None


class TurnPreparation(BaseModel):
    question: str | None
    response: str | None = None
    active_memories: list[MemoryEntry] = Field(default_factory=list)
    decision: DecisionResult | None = None


class MemoryListResponse(BaseModel):
    profile_id: str
    memories: list[MemoryEntry]


class MemoryAuditResponse(BaseModel):
    profile_id: str
    proposals: list[MemoryProposalRecord]
