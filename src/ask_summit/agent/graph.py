import os
import sqlite3
from functools import lru_cache
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from ask_summit.agent.nodes import (
    abstain_without_context,
    answer_from_mcp,
    classify_request,
    compose_combined_answer,
    discover_mcp_tools,
    evaluate_guardrails,
    generate_grounded_answer,
    guardrail_block_response,
    guardrail_redirect_response,
    invoke_mcp_tool,
    mcp_fallback,
    receive_question,
    retrieve_context,
    validate_agent_output,
    validation_error,
)
from ask_summit.agent.routing import (
    route_after_classification,
    route_after_guardrails,
    route_after_mcp_discovery,
    route_after_mcp_invocation,
    route_after_question,
    route_after_retrieval,
)
from ask_summit.agent.state import AgentState
from ask_summit.config import get_settings

# The graph state intentionally uses JSON-safe primitives. Strict deserialization
# prevents a compromised checkpoint database from loading arbitrary Python types.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")


def build_graph(checkpointer: Any) -> Any:
    """Build and compile the graph; structural errors surface before invocation."""
    builder = StateGraph(AgentState)
    builder.add_node("receive_question", receive_question)
    builder.add_node("evaluate_guardrails", evaluate_guardrails)
    builder.add_node("guardrail_block_response", guardrail_block_response)
    builder.add_node("guardrail_redirect_response", guardrail_redirect_response)
    builder.add_node("classify_request", classify_request)
    builder.add_node("retrieve_context", retrieve_context)
    builder.add_node("discover_mcp_tools", discover_mcp_tools)
    builder.add_node("invoke_mcp_tool", invoke_mcp_tool)
    builder.add_node("generate_grounded_answer", generate_grounded_answer)
    builder.add_node("answer_from_mcp", answer_from_mcp)
    builder.add_node("compose_combined_answer", compose_combined_answer)
    builder.add_node("mcp_fallback", mcp_fallback)
    builder.add_node("abstain_without_context", abstain_without_context)
    builder.add_node("validation_error", validation_error)
    builder.add_node("validate_agent_output", validate_agent_output)

    builder.add_edge(START, "receive_question")
    builder.add_conditional_edges("receive_question", route_after_question)
    builder.add_conditional_edges("evaluate_guardrails", route_after_guardrails)
    builder.add_conditional_edges("classify_request", route_after_classification)
    builder.add_conditional_edges("retrieve_context", route_after_retrieval)
    builder.add_conditional_edges("discover_mcp_tools", route_after_mcp_discovery)
    builder.add_conditional_edges("invoke_mcp_tool", route_after_mcp_invocation)
    for final_node in (
        "guardrail_block_response",
        "guardrail_redirect_response",
        "generate_grounded_answer",
        "answer_from_mcp",
        "compose_combined_answer",
        "mcp_fallback",
        "abstain_without_context",
        "validation_error",
    ):
        builder.add_edge(final_node, "validate_agent_output")
    builder.add_edge("validate_agent_output", END)

    return builder.compile(
        checkpointer=checkpointer,
        name="ask-summit-rag-agent",
    )


@lru_cache
def get_compiled_graph() -> Any:
    """Return the single compiled graph used by the application process."""
    checkpoint_path = get_settings().agent_checkpoint_path
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(checkpoint_path, check_same_thread=False)
    return build_graph(SqliteSaver(connection))
