from typing import Any, Literal, TypedDict

AgentIntent = Literal["rag", "incident", "inventory", "both"]
AgentRoute = Literal[
    "classify",
    "retrieve",
    "operations",
    "generate",
    "compose",
    "operations_answer",
    "tool_fallback",
    "abstain",
    "invalid",
    "complete",
]


class AgentState(TypedDict, total=False):
    """Minimal, JSON-safe state passed between graph nodes."""

    question: str
    knowledge_question: str | None
    run_id: str
    thread_id: str
    intent: AgentIntent
    route: AgentRoute
    tool_name: Literal["incident_status", "inventory_lookup"] | None
    incident_id: str | None
    inventory_query: str | None
    tool_result: dict[str, Any] | None
    tool_error: dict[str, str] | None
    context: list[dict[str, Any]]
    answer: dict[str, Any] | None
    error: str | None
