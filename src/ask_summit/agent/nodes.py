from typing import Any

from ask_summit.agent.state import AgentState
from ask_summit.models import Answer, RetrievedChunk
from ask_summit.pipeline.rag import generate_answer, retrieve


def receive_question(state: AgentState) -> dict[str, Any]:
    """Normalize the question and clear per-run state from a reused thread."""
    question = state.get("question", "").strip()
    update: dict[str, Any] = {
        "question": question,
        "context": [],
        "answer": None,
        "error": None,
    }
    if not question:
        return {**update, "route": "invalid", "error": "Question cannot be blank"}
    return {**update, "route": "retrieve"}


def retrieve_context(state: AgentState) -> dict[str, Any]:
    """Reuse the existing RAG retrieval function without duplicating it."""
    chunks = retrieve(state["question"])
    context = [chunk.model_dump(mode="json") for chunk in chunks]
    return {
        "context": context,
        "route": "generate" if context else "abstain",
    }


def generate_grounded_answer(state: AgentState) -> dict[str, Any]:
    """Generate from the context produced by the preceding retrieval node."""
    context = [RetrievedChunk.model_validate(item) for item in state.get("context", [])]
    answer = generate_answer(state["question"], context)
    return {"answer": answer.model_dump(mode="json"), "route": "complete"}


def abstain_without_context(state: AgentState) -> dict[str, Any]:
    """Use the RAG pipeline's deterministic no-context answer without a model call."""
    answer = generate_answer(state["question"], [])
    return {"answer": answer.model_dump(mode="json"), "route": "complete"}


def validation_error(state: AgentState) -> dict[str, Any]:
    """Represent invalid input safely so the graph path remains inspectable."""
    message = state.get("error") or "The question is invalid"
    answer = Answer(answer=message, citations=[], grounded=False)
    return {"answer": answer.model_dump(mode="json"), "route": "complete"}
