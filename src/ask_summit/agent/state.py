from typing import Any, Literal, TypedDict

AgentRoute = Literal["retrieve", "generate", "abstain", "invalid", "complete"]


class AgentState(TypedDict, total=False):
    """Minimal, JSON-safe state passed between graph nodes."""

    question: str
    run_id: str
    thread_id: str
    route: AgentRoute
    context: list[dict[str, Any]]
    answer: dict[str, Any] | None
    error: str | None
