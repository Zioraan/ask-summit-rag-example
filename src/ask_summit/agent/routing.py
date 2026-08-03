from typing import Literal

from ask_summit.agent.state import AgentState


def route_after_question(
    state: AgentState,
) -> Literal["evaluate_guardrails", "validation_error"]:
    if state.get("route") == "invalid":
        return "validation_error"
    return "evaluate_guardrails"


def route_after_guardrails(
    state: AgentState,
) -> Literal[
    "classify_request",
    "guardrail_block_response",
    "guardrail_redirect_response",
]:
    if state.get("route") == "guardrail_block":
        return "guardrail_block_response"
    if state.get("route") == "guardrail_redirect":
        return "guardrail_redirect_response"
    return "classify_request"


def route_after_classification(
    state: AgentState,
) -> Literal["retrieve_context", "discover_mcp_tools"]:
    if state.get("route") == "mcp_discovery":
        return "discover_mcp_tools"
    return "retrieve_context"


def route_after_retrieval(
    state: AgentState,
) -> Literal[
    "generate_grounded_answer",
    "abstain_without_context",
    "discover_mcp_tools",
]:
    if state.get("route") == "mcp_discovery":
        return "discover_mcp_tools"
    if state.get("route") == "generate":
        return "generate_grounded_answer"
    return "abstain_without_context"


def route_after_mcp_discovery(
    state: AgentState,
) -> Literal["invoke_mcp_tool", "compose_combined_answer", "mcp_fallback"]:
    if state.get("route") == "mcp_invoke":
        return "invoke_mcp_tool"
    if state.get("route") == "compose":
        return "compose_combined_answer"
    return "mcp_fallback"


def route_after_mcp_invocation(
    state: AgentState,
) -> Literal["answer_from_mcp", "compose_combined_answer", "mcp_fallback"]:
    if state.get("route") == "compose":
        return "compose_combined_answer"
    if state.get("route") == "mcp_answer":
        return "answer_from_mcp"
    return "mcp_fallback"
