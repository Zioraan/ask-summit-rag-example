from typing import Literal

from ask_summit.agent.state import AgentState


def route_after_question(
    state: AgentState,
) -> Literal["retrieve_context", "validation_error"]:
    if state.get("route") == "invalid":
        return "validation_error"
    return "retrieve_context"


def route_after_retrieval(
    state: AgentState,
) -> Literal["generate_grounded_answer", "abstain_without_context"]:
    if state.get("route") == "generate":
        return "generate_grounded_answer"
    return "abstain_without_context"
