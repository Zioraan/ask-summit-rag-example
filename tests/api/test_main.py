from unittest.mock import patch

from fastapi.testclient import TestClient

from ask_summit.agent.models import AgentRun, AgentTraceEvent
from ask_summit.agent.service import AgentInputError
from ask_summit.api.main import app
from ask_summit.clients.four_geeks import ProviderError
from ask_summit.harness.models import GuardrailSummary
from ask_summit.memory.models import MemoryProposalView
from ask_summit.models import Answer, Citation

client = TestClient(app)


def test_app_startup_compiles_graph() -> None:
    with (
        patch("ask_summit.api.main.get_compiled_graph") as compile_mock,
        TestClient(app) as startup_client,
    ):
        response = startup_client.get("/health")

    assert response.status_code == 200
    compile_mock.assert_called_once_with()


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ask_rejects_blank_question() -> None:
    response = client.post("/ask", json={"question": "   "})
    assert response.status_code == 422


def test_ask_returns_typed_answer() -> None:
    expected = Answer(
        answer="The session is in Auditorium B.",
        citations=[Citation(document="Ask Summit Day-of Updates", section="Room Changes")],
        grounded=True,
    )
    with patch("ask_summit.api.main.query", return_value=expected):
        response = client.post(
            "/ask",
            json={"question": "Where is Evaluating RAG Systems now?"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == expected.answer
    assert body["grounded"] is True
    assert body["citations"][0]["document"] == "Ask Summit Day-of Updates"


def test_ask_maps_provider_errors() -> None:
    with patch("ask_summit.api.main.query", side_effect=ProviderError("embedding HTTP 429")):
        response = client.post("/ask", json={"question": "Where is the session?"})
    assert response.status_code == 502
    assert "Model provider error" in response.json()["detail"]


def test_agent_query_returns_run_and_thread_ids() -> None:
    expected = Answer(
        answer="The session is in Auditorium B.",
        citations=[Citation(document="Ask Summit Day-of Updates", section="Room Changes")],
        grounded=True,
    )
    run = AgentRun(run_id="run-1", thread_id="thread-1", answer=expected)
    with patch("ask_summit.api.main.run_agent", return_value=run) as run_mock:
        response = client.post(
            "/agent/query",
            json={"question": "Where is the session?", "thread_id": "thread-1"},
        )

    assert response.status_code == 200
    assert response.json()["run_id"] == "run-1"
    assert response.json()["thread_id"] == "thread-1"
    assert response.json()["grounded"] is True
    run_mock.assert_called_once_with("Where is the session?", thread_id="thread-1")


def test_agent_query_maps_graph_validation_error() -> None:
    with patch(
        "ask_summit.api.main.run_agent",
        side_effect=AgentInputError("Question cannot be blank"),
    ):
        response = client.post("/agent/query", json={"question": "   "})

    assert response.status_code == 422
    assert response.json()["detail"] == "Question cannot be blank"


def test_agent_query_accepts_opaque_profile_and_returns_proposal() -> None:
    proposal = MemoryProposalView(
        proposal_id="proposal-1",
        category="response_preference",
        key="response_style",
        value="concise",
        prompt="Would you like me to remember that you prefer concise answers?",
    )
    run = AgentRun(
        run_id="run-memory",
        thread_id="thread-memory",
        profile_id="attendee-demo-7",
        answer=Answer(answer="Preference noted.", grounded=False),
        memory_proposal=proposal,
    )
    with patch("ask_summit.api.main.run_agent", return_value=run) as run_mock:
        response = client.post(
            "/agent/query",
            json={
                "question": "For Ask Summit, I prefer concise answers.",
                "profile_id": "attendee-demo-7",
            },
        )

    assert response.status_code == 200
    assert response.json()["memory_proposal"]["value"] == "concise"
    run_mock.assert_called_once_with(
        "For Ask Summit, I prefer concise answers.",
        thread_id=None,
        profile_id="attendee-demo-7",
    )


def test_agent_query_rejects_email_as_profile_identifier() -> None:
    response = client.post(
        "/agent/query",
        json={"question": "Where is the keynote?", "profile_id": "zion@example.com"},
    )
    assert response.status_code == 422


def test_memory_endpoints_expose_controlled_records_only() -> None:
    with patch("ask_summit.api.main.get_memory_store") as store:
        store.return_value.list_active.return_value = []
        store.return_value.list_proposals.return_value = []
        active = client.get("/agent/memory/attendee-demo-7")
        audit = client.get("/agent/memory/attendee-demo-7/audit")

    assert active.status_code == 200
    assert active.json() == {"profile_id": "attendee-demo-7", "memories": []}
    assert audit.status_code == 200
    assert audit.json() == {"profile_id": "attendee-demo-7", "proposals": []}


def test_agent_trace_is_queryable() -> None:
    event = AgentTraceEvent(
        run_id="run-1",
        thread_id="thread-1",
        sequence=0,
        node="receive_question",
        status="ok",
        route="retrieve",
        summary="question_length=21",
        duration_ms=0.5,
        created_at="2026-07-31T12:00:00Z",
    )
    with patch("ask_summit.api.main.get_trace_events", return_value=[event]):
        response = client.get("/agent/traces/run-1")

    assert response.status_code == 200
    assert response.json()["events"][0]["node"] == "receive_question"


def test_guardrail_summary_exposes_aggregate_counts_only() -> None:
    summary = GuardrailSummary(
        total=3,
        by_failure_type={"security": 2, "content": 1},
        by_action={"block": 2, "redirect": 1},
        by_rule={"instruction_change": 2, "out_of_domain": 1},
    )
    with patch("ask_summit.api.main.get_guardrail_store") as store:
        store.return_value.summary.return_value = summary
        response = client.get("/agent/guardrails/summary")

    assert response.status_code == 200
    assert response.json() == summary.model_dump()
    assert "question" not in response.text.lower()
