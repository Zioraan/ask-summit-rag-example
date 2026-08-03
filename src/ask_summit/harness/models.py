from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

FailureType = Literal["structural", "content", "security"]
GuardrailAction = Literal["allow", "block", "redirect"]


class GuardrailDecision(BaseModel):
    action: GuardrailAction
    failure_type: FailureType | None = None
    rule: str = "in_domain"
    message: str = ""


class GuardrailEvent(BaseModel):
    sequence: int
    timestamp: datetime
    run_id: str
    thread_id: str
    failure_type: FailureType
    action: Literal["block", "redirect"]
    rule: str


class GuardrailSummary(BaseModel):
    total: int = Field(ge=0)
    by_failure_type: dict[str, int]
    by_action: dict[str, int]
    by_rule: dict[str, int]
