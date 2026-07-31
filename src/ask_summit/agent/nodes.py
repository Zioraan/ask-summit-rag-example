import re
from typing import Any

from ask_summit.agent.state import AgentState
from ask_summit.agent.tools import get_incident_status, search_inventory
from ask_summit.clients.operations import (
    OperationsError,
    OperationsNotFound,
    OperationsResponseError,
    OperationsTimeout,
    OperationsUnavailable,
)
from ask_summit.models import Answer, RetrievedChunk
from ask_summit.pipeline.rag import generate_answer, retrieve

_INCIDENT_PATTERN = re.compile(r"\bASK-2026-\d{4}\b", re.IGNORECASE)
_INVENTORY_TERMS = {
    "lanyard": "lanyard",
    "badge sleeve": "badge sleeve",
    "headset": "headset",
    "adapter": "adapter",
    "laptop": "laptop",
    "printed schedule": "printed schedule",
    "meal voucher": "meal voucher",
}
_KNOWLEDGE_CUES = (
    "policy",
    "allowed",
    "can i",
    "where do i",
    "where can i",
    "what should",
    "what do i need",
)
_LIVE_CLAUSE_TERMS = ("status", "ready", "available", "how many", "incident", "ticket")


def _stable_knowledge_question(question: str, live_identifier: str) -> str:
    """Remove the live-data clause before asking the RAG generator."""
    without_id = question.replace(live_identifier, "")
    without_id = re.sub(
        r"\b(for|ticket|incident)\s*(?=[?.]|$)",
        "",
        without_id,
        flags=re.IGNORECASE,
    )
    clauses = re.split(r",?\s+and\s+", without_id, maxsplit=1, flags=re.IGNORECASE)
    stable_clauses = [
        clause.strip(" ,?.")
        for clause in clauses
        if clause.strip(" ,?.")
        and not any(term in clause.lower() for term in _LIVE_CLAUSE_TERMS)
    ]
    if stable_clauses:
        return f"{stable_clauses[0]}?"
    return without_id.strip().replace("  ", " ")


def receive_question(state: AgentState) -> dict[str, Any]:
    """Normalize the question and clear per-run state from a reused thread."""
    question = state.get("question", "").strip()
    update: dict[str, Any] = {
        "question": question,
        "context": [],
        "answer": None,
        "error": None,
        "knowledge_question": None,
        "tool_name": None,
        "incident_id": None,
        "inventory_query": None,
        "tool_result": None,
        "tool_error": None,
    }
    if not question:
        return {**update, "route": "invalid", "error": "Question cannot be blank"}
    return {**update, "route": "classify"}


def classify_request(state: AgentState) -> dict[str, Any]:
    """Choose stable knowledge, one live tool, or both from the question text."""
    question = state["question"]
    lowered = question.lower()
    incident_match = _INCIDENT_PATTERN.search(question)
    inventory_query = next(
        (normalized for phrase, normalized in _INVENTORY_TERMS.items() if phrase in lowered),
        None,
    )
    needs_knowledge = any(cue in lowered for cue in _KNOWLEDGE_CUES)

    if incident_match:
        incident_id = incident_match.group(0).upper()
        return {
            "intent": "both" if needs_knowledge else "incident",
            "route": "retrieve" if needs_knowledge else "operations",
            "tool_name": "incident_status",
            "incident_id": incident_id,
            "knowledge_question": (
                _stable_knowledge_question(question, incident_match.group(0))
                if needs_knowledge
                else None
            ),
        }
    if inventory_query:
        return {
            "intent": "both" if needs_knowledge else "inventory",
            "route": "retrieve" if needs_knowledge else "operations",
            "tool_name": "inventory_lookup",
            "inventory_query": inventory_query,
            "knowledge_question": (
                _stable_knowledge_question(question, inventory_query)
                if needs_knowledge
                else None
            ),
        }
    return {"intent": "rag", "route": "retrieve"}


def retrieve_context(state: AgentState) -> dict[str, Any]:
    """Reuse the existing RAG retrieval function without duplicating it."""
    chunks = retrieve(state.get("knowledge_question") or state["question"])
    context = [chunk.model_dump(mode="json") for chunk in chunks]
    if state.get("intent") == "both":
        route = "operations"
    else:
        route = "generate" if context else "abstain"
    return {"context": context, "route": route}


def lookup_operations(state: AgentState) -> dict[str, Any]:
    """Call exactly one read-only tool and convert failures to safe state."""
    try:
        if state.get("tool_name") == "incident_status":
            result = get_incident_status(state.get("incident_id") or "")
        elif state.get("tool_name") == "inventory_lookup":
            result = search_inventory(state.get("inventory_query") or "")
        else:
            raise OperationsResponseError("No operational tool was selected")
    except OperationsError as exc:
        if isinstance(exc, OperationsNotFound):
            category = "not_found"
        elif isinstance(exc, OperationsTimeout):
            category = "timeout"
        elif isinstance(exc, OperationsUnavailable):
            category = "unavailable"
        else:
            category = "invalid_response"
        return {
            "tool_result": None,
            "tool_error": {"category": category, "message": str(exc)},
            "route": "compose" if state.get("intent") == "both" else "tool_fallback",
        }
    return {
        "tool_result": result,
        "tool_error": None,
        "route": "compose" if state.get("intent") == "both" else "operations_answer",
    }


def _operations_answer(result: dict[str, Any]) -> Answer:
    if result.get("kind") == "incident":
        incident = result["data"]
        resolution = (
            f" Resolution: {incident['resolution']}" if incident.get("resolution") else ""
        )
        return Answer(
            answer=(
                f"Incident {incident['id']} is {incident['status'].replace('_', ' ')}."
                f" It was last updated at {incident['updated_at']}.{resolution}"
            ),
            citations=[
                {
                    "document": "Ask Summit Operations",
                    "section": f"Incident {incident['id']}",
                }
            ],
            grounded=True,
        )

    products = result.get("data", [])
    if not products:
        return Answer(
            answer=(
                f"The Operations service has no inventory match for "
                f"'{result.get('query', 'that item')}'."
            ),
            citations=[],
            grounded=False,
        )
    details = "; ".join(
        f"{item['name']}: {item['available_quantity']} available at {item['location']}"
        for item in products
    )
    return Answer(
        answer=details,
        citations=[
            {
                "document": "Ask Summit Operations",
                "section": f"Inventory {item['sku']}",
            }
            for item in products
        ],
        grounded=True,
    )


def answer_from_operations(state: AgentState) -> dict[str, Any]:
    answer = _operations_answer(state.get("tool_result") or {})
    return {"answer": answer.model_dump(mode="json"), "route": "complete"}


def tool_fallback(state: AgentState) -> dict[str, Any]:
    error = state.get("tool_error") or {"category": "unknown"}
    messages = {
        "not_found": "The Operations service could not find that record.",
        "timeout": "The Operations service timed out. Please try again shortly.",
        "unavailable": "The Operations service is currently unavailable.",
        "invalid_response": "The Operations service returned an unusable response.",
        "unknown": "The live operational information could not be confirmed.",
    }
    answer = Answer(answer=messages[error["category"]], citations=[], grounded=False)
    return {"answer": answer.model_dump(mode="json"), "route": "complete"}


def compose_combined_answer(state: AgentState) -> dict[str, Any]:
    context = [RetrievedChunk.model_validate(item) for item in state.get("context", [])]
    knowledge_answer = generate_answer(
        state.get("knowledge_question") or state["question"],
        context,
    )
    if state.get("tool_result"):
        operations_answer = _operations_answer(state["tool_result"])
    else:
        fallback = tool_fallback(state)["answer"]
        operations_answer = Answer.model_validate(fallback)
    combined = Answer(
        answer=f"{knowledge_answer.answer}\n\nLive operations: {operations_answer.answer}",
        citations=[*knowledge_answer.citations, *operations_answer.citations],
        grounded=knowledge_answer.grounded or operations_answer.grounded,
    )
    return {"answer": combined.model_dump(mode="json"), "route": "complete"}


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
