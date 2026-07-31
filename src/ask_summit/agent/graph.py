import os
import sqlite3
from functools import lru_cache
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from ask_summit.agent.nodes import (
    abstain_without_context,
    generate_grounded_answer,
    receive_question,
    retrieve_context,
    validation_error,
)
from ask_summit.agent.routing import route_after_question, route_after_retrieval
from ask_summit.agent.state import AgentState
from ask_summit.config import get_settings

# The graph state intentionally uses JSON-safe primitives. Strict deserialization
# prevents a compromised checkpoint database from loading arbitrary Python types.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")


def build_graph(checkpointer: Any) -> Any:
    """Build and compile the graph; structural errors surface before invocation."""
    builder = StateGraph(AgentState)
    builder.add_node("receive_question", receive_question)
    builder.add_node("retrieve_context", retrieve_context)
    builder.add_node("generate_grounded_answer", generate_grounded_answer)
    builder.add_node("abstain_without_context", abstain_without_context)
    builder.add_node("validation_error", validation_error)

    builder.add_edge(START, "receive_question")
    builder.add_conditional_edges("receive_question", route_after_question)
    builder.add_conditional_edges("retrieve_context", route_after_retrieval)
    builder.add_edge("generate_grounded_answer", END)
    builder.add_edge("abstain_without_context", END)
    builder.add_edge("validation_error", END)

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
