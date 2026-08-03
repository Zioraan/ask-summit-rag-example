from typing import Any, Literal, TypedDict

AgentIntent = Literal["rag", "incident", "inventory", "both"]
AgentRoute = Literal[
    "harness",
    "harness_block",
    "harness_redirect",
    "classify",
    "retrieve",
    "mcp_discovery",
    "mcp_invoke",
    "generate",
    "compose",
    "mcp_answer",
    "mcp_fallback",
    "abstain",
    "invalid",
    "output_validate",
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
    tool_name: Literal["get_incident_status", "inventory_access"] | None
    incident_id: str | None
    inventory_query: str | None
    tool_result: dict[str, Any] | None
    tool_error: dict[str, str] | None
    mcp_tools: list[str]
    context: list[dict[str, Any]]
    answer: dict[str, Any] | None
    error: str | None
    guardrail: dict[str, Any] | None
