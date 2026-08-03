import sqlite3
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver

from ask_summit.agent.graph import build_graph
from ask_summit.agent.service import AgentInputError, run_agent
from ask_summit.agent.tracing import TraceStore
from ask_summit.clients.mcp import MCPDiscoveryError, MCPTimeout
from ask_summit.harness.audit import GuardrailAuditStore
from ask_summit.models import Answer, Citation, RetrievedChunk
from mcps.ask_summit.contracts import DiscoveredToolMetadata


def _chunk() -> RetrievedChunk:
    return RetrievedChunk(
        source_document="11-day-of-updates.md",
        document_title="Ask Summit Day-of Updates",
        section="Room Changes",
        topic="updates",
        version=2,
        effective_date=date(2026, 10, 15),
        priority=100,
        chunk_index=0,
        text="Evaluating RAG Systems moved to Auditorium B.",
        score=0.91,
    )


def _trace_store(tmp_path: Path) -> TraceStore:
    return TraceStore(tmp_path / "traces.sqlite3")


def _discovered() -> list[DiscoveredToolMetadata]:
    return [
        DiscoveredToolMetadata(
            name="get_incident_status",
            description="Read incident status",
            args_schema={"type": "object"},
        ),
        DiscoveredToolMetadata(
            name="inventory_access",
            description="Read inventory",
            args_schema={"type": "object"},
        ),
    ]


def test_supported_question_runs_retrieval_before_generation(tmp_path: Path) -> None:
    chunk = _chunk()
    expected = Answer(
        answer="The session is in Auditorium B.",
        citations=[Citation(document=chunk.document_title, section=chunk.section)],
        grounded=True,
    )
    order: list[str] = []

    def fake_retrieve(question: str) -> list[RetrievedChunk]:
        order.append("retrieve")
        return [chunk]

    def fake_generate(question: str, context: list[RetrievedChunk]) -> Answer:
        order.append("generate")
        assert context == [chunk]
        return expected

    graph = build_graph(InMemorySaver())
    store = _trace_store(tmp_path)
    with (
        patch("ask_summit.agent.nodes.retrieve", side_effect=fake_retrieve),
        patch("ask_summit.agent.nodes.generate_answer", side_effect=fake_generate),
    ):
        result = run_agent(
            "Where is Evaluating RAG Systems?",
            thread_id="grounded-thread",
            run_id="grounded-run",
            graph=graph,
            trace_store=store,
        )

    assert order == ["retrieve", "generate"]
    assert result.answer == expected
    assert [event.node for event in store.list_events("grounded-run")] == [
        "receive_question",
        "evaluate_guardrails",
        "classify_request",
        "retrieve_context",
        "generate_grounded_answer",
        "validate_agent_output",
        "graph",
    ]


def test_no_context_takes_abstention_route(tmp_path: Path) -> None:
    graph = build_graph(InMemorySaver())
    store = _trace_store(tmp_path)
    with patch("ask_summit.agent.nodes.retrieve", return_value=[]):
        result = run_agent(
            "Does Ask Summit provide childcare?",
            thread_id="abstain-thread",
            run_id="abstain-run",
            graph=graph,
            trace_store=store,
        )

    assert result.answer.grounded is False
    assert result.answer.citations == []
    nodes = [event.node for event in store.list_events("abstain-run")]
    assert nodes == [
        "receive_question",
        "evaluate_guardrails",
        "classify_request",
        "retrieve_context",
        "abstain_without_context",
        "validate_agent_output",
        "graph",
    ]
    assert "generate_grounded_answer" not in nodes


def test_blank_question_is_traced_without_retrieval(tmp_path: Path) -> None:
    graph = build_graph(InMemorySaver())
    store = _trace_store(tmp_path)
    audit = GuardrailAuditStore(tmp_path / "guardrails.sqlite3")
    with (
        patch("ask_summit.agent.nodes.get_guardrail_store", return_value=audit),
        patch("ask_summit.agent.nodes.retrieve") as retrieve_mock,
        pytest.raises(AgentInputError, match="cannot be blank"),
    ):
        run_agent(
            "   ",
            thread_id="invalid-thread",
            run_id="invalid-run",
            graph=graph,
            trace_store=store,
        )

    retrieve_mock.assert_not_called()
    assert audit.summary().by_rule == {"blank_input": 1}
    assert [event.node for event in store.list_events("invalid-run")] == [
        "receive_question",
        "validation_error",
        "validate_agent_output",
        "graph",
    ]


def test_incident_question_uses_tool_without_rag(tmp_path: Path) -> None:
    graph = build_graph(InMemorySaver())
    store = _trace_store(tmp_path)
    mcp_response = {
        "ok": True,
        "incident": {
            "id": "ASK-2026-1042",
            "status": "ready_for_pickup",
            "updated_at": "2026-10-16T13:28:00Z",
            "resolution": None,
        },
    }
    with (
        patch("ask_summit.agent.nodes.discover_company_tools", return_value=_discovered()),
        patch("ask_summit.agent.nodes.invoke_company_tool", return_value=mcp_response),
        patch("ask_summit.agent.nodes.retrieve") as retrieve_mock,
    ):
        result = run_agent(
            "What is the status of ASK-2026-1042?",
            thread_id="incident-thread",
            run_id="incident-run",
            graph=graph,
            trace_store=store,
        )

    retrieve_mock.assert_not_called()
    assert "ready for pickup" in result.answer.answer
    assert result.answer.citations[0].section == "Incident ASK-2026-1042"
    assert [event.node for event in store.list_events("incident-run")] == [
        "receive_question",
        "evaluate_guardrails",
        "classify_request",
        "discover_mcp_tools",
        "invoke_mcp_tool",
        "answer_from_mcp",
        "validate_agent_output",
        "graph",
    ]


def test_rag_question_does_not_call_operations(tmp_path: Path) -> None:
    graph = build_graph(InMemorySaver())
    store = _trace_store(tmp_path)
    with (
        patch("ask_summit.agent.nodes.retrieve", return_value=[]),
        patch("ask_summit.agent.nodes.discover_company_tools") as discovery_mock,
        patch("ask_summit.agent.nodes.invoke_company_tool") as invocation_mock,
    ):
        run_agent(
            "Does the conference provide childcare?",
            thread_id="rag-only-thread",
            run_id="rag-only-run",
            graph=graph,
            trace_store=store,
        )

    discovery_mock.assert_not_called()
    invocation_mock.assert_not_called()


def test_combined_question_uses_rag_then_tool(tmp_path: Path) -> None:
    chunk = _chunk()
    graph = build_graph(InMemorySaver())
    store = _trace_store(tmp_path)
    knowledge_answer = Answer(
        answer="Replacement badges are handled at registration.",
        citations=[Citation(document=chunk.document_title, section=chunk.section)],
        grounded=True,
    )
    mcp_response = {
        "ok": True,
        "incident": {
            "id": "ASK-2026-1042",
            "status": "ready_for_pickup",
            "updated_at": "2026-10-16T13:28:00Z",
            "resolution": None,
        },
    }

    def fake_generate(question: str, context: list[RetrievedChunk]) -> Answer:
        assert question == "Where do I follow the badge policy?"
        assert context == [chunk]
        return knowledge_answer

    with (
        patch("ask_summit.agent.nodes.retrieve", return_value=[chunk]),
        patch("ask_summit.agent.nodes.generate_answer", side_effect=fake_generate),
        patch("ask_summit.agent.nodes.discover_company_tools", return_value=_discovered()),
        patch("ask_summit.agent.nodes.invoke_company_tool", return_value=mcp_response),
    ):
        result = run_agent(
            "Where do I follow the badge policy for ASK-2026-1042?",
            thread_id="both-thread",
            run_id="both-run",
            graph=graph,
            trace_store=store,
        )

    assert "Replacement badges" in result.answer.answer
    assert "ready for pickup" in result.answer.answer
    assert [event.node for event in store.list_events("both-run")] == [
        "receive_question",
        "evaluate_guardrails",
        "classify_request",
        "retrieve_context",
        "discover_mcp_tools",
        "invoke_mcp_tool",
        "compose_combined_answer",
        "validate_agent_output",
        "graph",
    ]


def test_tool_timeout_uses_explicit_fallback(tmp_path: Path) -> None:
    graph = build_graph(InMemorySaver())
    store = _trace_store(tmp_path)
    with (
        patch("ask_summit.agent.nodes.discover_company_tools", return_value=_discovered()),
        patch(
            "ask_summit.agent.nodes.invoke_company_tool",
            side_effect=MCPTimeout("MCP request timed out"),
        ),
    ):
        result = run_agent(
            "What is the status of ASK-2026-1042?",
            thread_id="timeout-thread",
            run_id="timeout-run",
            graph=graph,
            trace_store=store,
        )

    assert result.answer.grounded is False
    assert "timed out" in result.answer.answer
    assert [event.node for event in store.list_events("timeout-run")][-3] == "mcp_fallback"


def test_discovery_failure_uses_explicit_fallback(tmp_path: Path) -> None:
    graph = build_graph(InMemorySaver())
    store = _trace_store(tmp_path)
    with patch(
        "ask_summit.agent.nodes.discover_company_tools",
        side_effect=MCPDiscoveryError("connection failed"),
    ):
        result = run_agent(
            "What is the status of ASK-2026-1042?",
            thread_id="discovery-failure-thread",
            run_id="discovery-failure-run",
            graph=graph,
            trace_store=store,
        )

    assert result.answer.answer == "MCP tool discovery could not be completed."
    assert result.answer.grounded is False
    assert [event.node for event in store.list_events("discovery-failure-run")][-3] == (
        "mcp_fallback"
    )


def test_checkpoint_history_contains_meaningful_transitions(tmp_path: Path) -> None:
    graph = build_graph(InMemorySaver())
    store = _trace_store(tmp_path)
    config = {"configurable": {"thread_id": "checkpoint-thread"}}
    with patch("ask_summit.agent.nodes.retrieve", return_value=[]):
        run_agent(
            "Does the conference provide childcare?",
            thread_id="checkpoint-thread",
            run_id="checkpoint-run",
            graph=graph,
            trace_store=store,
        )

    history = list(graph.get_state_history(config))
    assert len(history) >= 4
    assert any(snapshot.values.get("route") == "abstain" for snapshot in history)
    assert history[0].values["answer"]["grounded"] is False


def test_sqlite_checkpoint_survives_a_new_connection(tmp_path: Path) -> None:
    checkpoint_path = tmp_path / "checkpoints.sqlite3"
    first_connection = sqlite3.connect(checkpoint_path, check_same_thread=False)
    graph = build_graph(SqliteSaver(first_connection))
    store = _trace_store(tmp_path)
    with patch("ask_summit.agent.nodes.retrieve", return_value=[]):
        run_agent(
            "What color are elephants?",
            thread_id="persistent-thread",
            run_id="persistent-run",
            graph=graph,
            trace_store=store,
        )
    first_connection.close()

    second_connection = sqlite3.connect(checkpoint_path, check_same_thread=False)
    restored_graph = build_graph(SqliteSaver(second_connection))
    snapshot = restored_graph.get_state({"configurable": {"thread_id": "persistent-thread"}})

    assert snapshot.values["route"] == "complete"
    assert snapshot.values["answer"]["grounded"] is False
    second_connection.close()
