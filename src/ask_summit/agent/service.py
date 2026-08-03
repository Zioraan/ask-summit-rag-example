from time import perf_counter
from typing import Any
from uuid import uuid4

from ask_summit.agent.graph import get_compiled_graph
from ask_summit.agent.models import AgentRun, AgentTraceEvent
from ask_summit.agent.tracing import TraceStore, get_trace_store
from ask_summit.models import Answer


class AgentInputError(ValueError):
    """Raised after the graph records an invalid-input route."""


def _safe_summary(node: str, update: dict[str, Any]) -> str:
    if node == "receive_question":
        question = str(update.get("question", ""))
        return f"question_length={len(question)}"
    if node == "retrieve_context":
        context = update.get("context", [])
        sources = sorted(
            {
                str(item.get("source_document"))
                for item in context
                if isinstance(item, dict) and item.get("source_document")
            }
        )
        return f"retrieved_count={len(context)}; sources={sources}"
    if node == "classify_request":
        return (
            f"intent={update.get('intent')}; tool={update.get('tool_name') or 'none'}"
        )
    if node == "evaluate_guardrails":
        guardrail = update.get("guardrail") or {}
        return (
            f"action={guardrail.get('action', 'unknown')}; "
            f"failure_type={guardrail.get('failure_type') or 'none'}; "
            f"rule={guardrail.get('rule', 'unknown')}"
        )
    if node == "discover_mcp_tools":
        tools = update.get("mcp_tools") or []
        error = update.get("tool_error") or {}
        category = error.get("category") if isinstance(error, dict) else None
        return f"discovered={tools}; error={category or 'none'}"
    if node == "invoke_mcp_tool":
        result = update.get("tool_result") or {}
        error = update.get("tool_error") or {}
        kind = result.get("kind") if isinstance(result, dict) else None
        category = error.get("category") if isinstance(error, dict) else None
        return f"tool_result={kind or 'none'}; error={category or 'none'}"
    if node in {
        "generate_grounded_answer",
        "abstain_without_context",
        "answer_from_mcp",
        "compose_combined_answer",
        "mcp_fallback",
        "guardrail_block_response",
        "guardrail_redirect_response",
    }:
        answer = update.get("answer") or {}
        citations = answer.get("citations", []) if isinstance(answer, dict) else []
        grounded = answer.get("grounded") if isinstance(answer, dict) else None
        return f"grounded={grounded}; citation_count={len(citations)}"
    if node == "validate_agent_output":
        guardrail = update.get("guardrail") or {}
        return (
            f"result={'blocked' if guardrail else 'accepted'}; "
            f"rule={guardrail.get('rule', 'none') if guardrail else 'none'}"
        )
    if node == "validation_error":
        return "invalid question handled"
    return "execution complete"


def run_agent(
    question: str,
    *,
    thread_id: str | None = None,
    run_id: str | None = None,
    graph: Any | None = None,
    trace_store: TraceStore | None = None,
) -> AgentRun:
    """Invoke the compiled graph and persist a safe, queryable execution trace."""
    resolved_thread_id = thread_id or str(uuid4())
    resolved_run_id = run_id or str(uuid4())
    compiled_graph = graph or get_compiled_graph()
    store = trace_store or get_trace_store()
    config = {"configurable": {"thread_id": resolved_thread_id}}
    initial_state = {
        "question": question,
        "run_id": resolved_run_id,
        "thread_id": resolved_thread_id,
    }

    sequence = 0
    stream = compiled_graph.stream(initial_state, config, stream_mode="updates")
    try:
        while True:
            started = perf_counter()
            try:
                event = next(stream)
            except StopIteration:
                break
            elapsed_ms = (perf_counter() - started) * 1000
            for node, raw_update in event.items():
                if not isinstance(raw_update, dict):
                    continue
                route = raw_update.get("route")
                store.append(
                    run_id=resolved_run_id,
                    thread_id=resolved_thread_id,
                    sequence=sequence,
                    node=node,
                    status="ok",
                    route=str(route) if route is not None else None,
                    summary=_safe_summary(node, raw_update),
                    duration_ms=elapsed_ms,
                )
                sequence += 1
    except Exception as exc:
        store.append(
            run_id=resolved_run_id,
            thread_id=resolved_thread_id,
            sequence=sequence,
            node="graph",
            status="error",
            route=None,
            summary=f"execution failed: {type(exc).__name__}",
            duration_ms=0,
        )
        raise

    snapshot = compiled_graph.get_state(config)
    final_state = snapshot.values
    store.append(
        run_id=resolved_run_id,
        thread_id=resolved_thread_id,
        sequence=sequence,
        node="graph",
        status="ok",
        route=str(final_state.get("route", "complete")),
        summary="execution complete",
        duration_ms=0,
    )

    error = final_state.get("error")
    if error:
        raise AgentInputError(str(error))
    answer = Answer.model_validate(final_state.get("answer"))
    return AgentRun(
        run_id=resolved_run_id,
        thread_id=resolved_thread_id,
        answer=answer,
    )


def get_trace_events(run_id: str) -> list[AgentTraceEvent]:
    return get_trace_store().list_events(run_id)
