from unittest.mock import patch

from fastapi.testclient import TestClient

from ask_summit.api.main import app
from ask_summit.clients.four_geeks import ProviderError
from ask_summit.models import Answer, Citation

client = TestClient(app)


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
