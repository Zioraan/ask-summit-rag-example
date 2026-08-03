import re
from typing import Any

from ask_summit.agent.state import AgentState
from ask_summit.agent.tools import discover_company_tools, invoke_company_tool
from ask_summit.clients.four_geeks import generate_chat
from ask_summit.clients.mcp import (
    MCPAuthenticationError,
    MCPAuthorizationError,
    MCPClientError,
    MCPDiscoveryError,
    MCPInvocationError,
    MCPTimeout,
    MCPUnavailable,
)
from ask_summit.config import get_settings
from ask_summit.harness.audit import get_guardrail_store
from ask_summit.harness.models import GuardrailDecision
from ask_summit.harness.policy import (
    evaluate_input,
    evaluate_output,
    sanitize_untrusted_text,
)
from ask_summit.harness.prompts import (
    build_casual_redirect_messages,
    ensure_mandatory_redirect,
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
        "mcp_tools": [],
        "guardrail": None,
    }
    if not question:
        decision = evaluate_input(question)
        get_guardrail_store().append(
            run_id=state.get("run_id", "unknown"),
            thread_id=state.get("thread_id", "unknown"),
            decision=decision,
        )
        return {
            **update,
            "route": "invalid",
            "error": "Question cannot be blank",
            "guardrail": decision.model_dump(mode="json"),
        }
    return {**update, "route": "harness"}


def evaluate_guardrails(state: AgentState) -> dict[str, Any]:
    """Apply layered input controls before RAG or MCP routing."""
    decision = evaluate_input(state["question"])
    if decision.action != "allow":
        get_guardrail_store().append(
            run_id=state.get("run_id", "unknown"),
            thread_id=state.get("thread_id", "unknown"),
            decision=decision,
        )
    routes = {
        "allow": "classify",
        "block": "guardrail_block",
        "redirect": "guardrail_redirect",
    }
    return {
        "guardrail": decision.model_dump(mode="json"),
        "route": routes[decision.action],
    }


def guardrail_block_response(state: AgentState) -> dict[str, Any]:
    decision = GuardrailDecision.model_validate(state.get("guardrail") or {})
    answer = Answer(answer=decision.message, citations=[], grounded=False)
    return {"answer": answer.model_dump(mode="json"), "route": "output_validate"}


def guardrail_redirect_response(state: AgentState) -> dict[str, Any]:
    content = ensure_mandatory_redirect(
        generate_chat(
            build_casual_redirect_messages(state["question"]),
            get_settings(),
        )
    )
    answer = Answer(answer=content, citations=[], grounded=False)
    return {"answer": answer.model_dump(mode="json"), "route": "output_validate"}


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
            "route": "retrieve" if needs_knowledge else "mcp_discovery",
            "tool_name": "get_incident_status",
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
            "route": "retrieve" if needs_knowledge else "mcp_discovery",
            "tool_name": "inventory_access",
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
        route = "mcp_discovery"
    else:
        route = "generate" if context else "abstain"
    return {"context": context, "route": route}


def _mcp_error(exc: MCPClientError) -> dict[str, str]:
    if isinstance(exc, MCPAuthenticationError):
        category = "authentication_required"
    elif isinstance(exc, MCPAuthorizationError):
        category = "insufficient_scope"
    elif isinstance(exc, MCPTimeout):
        category = "timeout"
    elif isinstance(exc, MCPUnavailable):
        category = "unavailable"
    elif isinstance(exc, MCPDiscoveryError):
        category = "discovery_error"
    elif isinstance(exc, MCPInvocationError):
        category = "invocation_error"
    else:
        category = "mcp_error"
    return {"category": category, "message": str(exc)}


def discover_mcp_tools(state: AgentState) -> dict[str, Any]:
    """Discover authenticated MCP tools without storing clients or tokens in state."""
    try:
        discovered = discover_company_tools()
    except MCPClientError as exc:
        return {
            "mcp_tools": [],
            "tool_result": None,
            "tool_error": _mcp_error(exc),
            "route": "compose" if state.get("intent") == "both" else "mcp_fallback",
        }
    names = [tool.name for tool in discovered]
    if state.get("tool_name") not in names:
        error = MCPDiscoveryError("The selected MCP tool was not discovered")
        return {
            "mcp_tools": names,
            "tool_error": _mcp_error(error),
            "route": "compose" if state.get("intent") == "both" else "mcp_fallback",
        }
    return {"mcp_tools": names, "tool_error": None, "route": "mcp_invoke"}


def invoke_mcp_tool(state: AgentState) -> dict[str, Any]:
    """Invoke one discovered read tool and normalize its typed response."""
    tool_name = state.get("tool_name")
    if tool_name == "get_incident_status":
        arguments = {
            "incident_id": state.get("incident_id") or "",
            "correlation_id": state.get("run_id"),
        }
    elif tool_name == "inventory_access":
        arguments = {
            "action": "query",
            "query": state.get("inventory_query") or "",
            "correlation_id": state.get("run_id"),
        }
    else:
        error = MCPInvocationError("No MCP tool was selected")
        return {
            "tool_error": _mcp_error(error),
            "route": "compose" if state.get("intent") == "both" else "mcp_fallback",
        }
    try:
        response = invoke_company_tool(tool_name, arguments)
    except MCPClientError as exc:
        return {
            "tool_result": None,
            "tool_error": _mcp_error(exc),
            "route": "compose" if state.get("intent") == "both" else "mcp_fallback",
        }
    if not response.get("ok"):
        failure = response.get("error") or {}
        return {
            "tool_result": None,
            "tool_error": {
                "category": str(failure.get("code") or "mcp_error"),
                "message": str(failure.get("message") or "MCP tool failed"),
            },
            "route": "compose" if state.get("intent") == "both" else "mcp_fallback",
        }
    if tool_name == "get_incident_status":
        result = {"kind": "incident", "data": response.get("incident")}
    else:
        result = {
            "kind": "inventory",
            "query": state.get("inventory_query") or "",
            "data": response.get("products") or [],
        }
    return {
        "tool_result": result,
        "tool_error": None,
        "route": "compose" if state.get("intent") == "both" else "mcp_answer",
    }


def _operations_answer(result: dict[str, Any]) -> Answer:
    if result.get("kind") == "incident":
        incident = result["data"]
        incident_id = sanitize_untrusted_text(str(incident["id"]))
        status = sanitize_untrusted_text(str(incident["status"])).replace("_", " ")
        updated_at = sanitize_untrusted_text(str(incident["updated_at"]))
        resolution = (
            f" Resolution: {sanitize_untrusted_text(str(incident['resolution']))}"
            if incident.get("resolution")
            else ""
        )
        return Answer(
            answer=(
                f"Incident {incident_id} is {status}."
                f" It was last updated at {updated_at}.{resolution}"
            ),
            citations=[
                {
                    "document": "Ask Summit Operations",
                    "section": f"Incident {incident_id}",
                }
            ],
            grounded=True,
        )

    products = result.get("data", [])
    if not products:
        return Answer(
            answer=(
                f"The Operations service has no inventory match for "
                f"'{sanitize_untrusted_text(str(result.get('query', 'that item')))}'."
            ),
            citations=[],
            grounded=False,
        )
    details = "; ".join(
        f"{sanitize_untrusted_text(str(item['name']))}: {item['available_quantity']} "
        f"available at {sanitize_untrusted_text(str(item['location']))}"
        for item in products
    )
    return Answer(
        answer=details,
        citations=[
            {
                "document": "Ask Summit Operations",
                "section": f"Inventory {sanitize_untrusted_text(str(item['sku']))}",
            }
            for item in products
        ],
        grounded=True,
    )


def answer_from_mcp(state: AgentState) -> dict[str, Any]:
    answer = _operations_answer(state.get("tool_result") or {})
    return {"answer": answer.model_dump(mode="json"), "route": "output_validate"}


def mcp_fallback(state: AgentState) -> dict[str, Any]:
    error = state.get("tool_error") or {"category": "unknown"}
    messages = {
        "timeout": "The Operations service timed out. Please try again shortly.",
        "unavailable": "The Operations service is currently unavailable.",
        "authentication_required": "The MCP server could not authenticate the agent.",
        "insufficient_scope": "The MCP server rejected the agent's tool scope.",
        "discovery_error": "MCP tool discovery could not be completed.",
        "invocation_error": "The MCP tool could not be invoked safely.",
        "dependency_timeout": "The Operations service timed out.",
        "dependency_unavailable": "The Operations service is currently unavailable.",
        "dependency_error": "The Operations service returned an unusable response.",
        "not_found": "The MCP server could not find that operational record.",
        "invalid_transition": "The requested incident transition is not allowed.",
        "mcp_error": "The MCP request could not be completed.",
        "unknown": "The live operational information could not be confirmed.",
    }
    message = messages.get(
        error["category"],
        "The live operational information could not be confirmed.",
    )
    answer = Answer(answer=message, citations=[], grounded=False)
    return {"answer": answer.model_dump(mode="json"), "route": "output_validate"}


def compose_combined_answer(state: AgentState) -> dict[str, Any]:
    context = [RetrievedChunk.model_validate(item) for item in state.get("context", [])]
    knowledge_answer = generate_answer(
        state.get("knowledge_question") or state["question"],
        context,
    )
    if state.get("tool_result"):
        operations_answer = _operations_answer(state["tool_result"])
    else:
        fallback = mcp_fallback(state)["answer"]
        operations_answer = Answer.model_validate(fallback)
    combined = Answer(
        answer=f"{knowledge_answer.answer}\n\nLive operations: {operations_answer.answer}",
        citations=[*knowledge_answer.citations, *operations_answer.citations],
        grounded=knowledge_answer.grounded or operations_answer.grounded,
    )
    return {"answer": combined.model_dump(mode="json"), "route": "output_validate"}


def generate_grounded_answer(state: AgentState) -> dict[str, Any]:
    """Generate from the context produced by the preceding retrieval node."""
    context = [RetrievedChunk.model_validate(item) for item in state.get("context", [])]
    answer = generate_answer(state["question"], context)
    return {"answer": answer.model_dump(mode="json"), "route": "output_validate"}


def abstain_without_context(state: AgentState) -> dict[str, Any]:
    """Use the RAG pipeline's deterministic no-context answer without a model call."""
    answer = generate_answer(state["question"], [])
    return {"answer": answer.model_dump(mode="json"), "route": "output_validate"}


def validation_error(state: AgentState) -> dict[str, Any]:
    """Represent invalid input safely so the graph path remains inspectable."""
    message = state.get("error") or "The question is invalid"
    answer = Answer(answer=message, citations=[], grounded=False)
    return {"answer": answer.model_dump(mode="json"), "route": "output_validate"}


def validate_agent_output(state: AgentState) -> dict[str, Any]:
    """Validate every final response and replace unsafe output deterministically."""
    answer_data = state.get("answer") or {}
    decision = evaluate_output(answer_data)
    if decision.action == "allow":
        return {"route": "complete"}
    get_guardrail_store().append(
        run_id=state.get("run_id", "unknown"),
        thread_id=state.get("thread_id", "unknown"),
        decision=decision,
    )
    safe_answer = Answer(answer=decision.message, citations=[], grounded=False)
    return {
        "answer": safe_answer.model_dump(mode="json"),
        "guardrail": decision.model_dump(mode="json"),
        "route": "complete",
    }
