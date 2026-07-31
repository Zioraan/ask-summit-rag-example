from typing import Literal

from ask_summit.agent.state import AgentState


def route_after_question(
    state: AgentState,
) -> Literal["classify_request", "validation_error"]:
    if state.get("route") == "invalid":
        return "validation_error"
    return "classify_request"


def route_after_classification(
    state: AgentState,
) -> Literal["retrieve_context", "lookup_operations"]:
    if state.get("route") == "operations":
        return "lookup_operations"
    return "retrieve_context"


def route_after_retrieval(
    state: AgentState,
) -> Literal[
    "generate_grounded_answer",
    "abstain_without_context",
    "lookup_operations",
]:
    if state.get("route") == "operations":
        return "lookup_operations"
    if state.get("route") == "generate":
        return "generate_grounded_answer"
    return "abstain_without_context"


def route_after_operations(
    state: AgentState,
) -> Literal["answer_from_operations", "compose_combined_answer", "tool_fallback"]:
    if state.get("route") == "compose":
        return "compose_combined_answer"
    if state.get("route") == "operations_answer":
        return "answer_from_operations"
    return "tool_fallback"
