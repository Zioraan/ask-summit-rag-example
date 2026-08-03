from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from ask_summit.memory.models import MemoryProposalView
from ask_summit.models import Answer


class AgentQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    thread_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    )
    profile_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
        description="Opaque demo profile identifier; do not use an email address.",
    )


class AgentRun(BaseModel):
    run_id: str
    thread_id: str
    answer: Answer
    profile_id: str | None = None
    memory_proposal: MemoryProposalView | None = None
    memory_used: list[str] = Field(default_factory=list)


class AgentQueryResponse(Answer):
    run_id: str
    thread_id: str
    profile_id: str | None = None
    memory_proposal: MemoryProposalView | None = None
    memory_used: list[str] = Field(default_factory=list)


class AgentTraceEvent(BaseModel):
    run_id: str
    thread_id: str
    sequence: int
    node: str
    status: Literal["ok", "error"]
    route: str | None = None
    summary: str
    duration_ms: float = Field(ge=0)
    created_at: datetime


class AgentTraceResponse(BaseModel):
    run_id: str
    events: list[AgentTraceEvent]
