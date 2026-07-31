from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from ask_summit.models import Answer, Citation, RetrievedChunk
from ask_summit.pipeline.rag import query, retrieve


def _chunk(**overrides: object) -> RetrievedChunk:
    base = {
        "source_document": "01-schedule.md",
        "document_title": "Ask Summit 2026 Program Schedule",
        "section": "Saturday, October 17",
        "topic": "schedule",
        "version": 1,
        "effective_date": date(2026, 8, 15),
        "priority": 50,
        "chunk_index": 0,
        "text": "Evaluating RAG Systems is in Room 204.",
        "score": 0.9,
    }
    base.update(overrides)
    return RetrievedChunk(**base)  # type: ignore[arg-type]


def test_query_passes_retrieved_context_to_generation(monkeypatch: pytest.MonkeyPatch) -> None:
    from ask_summit.config import Settings
    from ask_summit.pipeline import rag as pipeline_rag

    chunk = RetrievedChunk(
        source_document="11-day-of-updates.md",
        document_title="Day-of Updates",
        section="Room Changes",
        topic="updates",
        version=2,
        effective_date="2026-10-15",
        priority=100,
        chunk_index=0,
        text="Evaluating RAG Systems has moved to Auditorium B.",
        score=0.91,
    )
    expected = Answer(
        answer="The session is in Auditorium B.",
        citations=[Citation(document="Day-of Updates", section="Room Changes")],
        grounded=True,
    )

    monkeypatch.setattr(
        pipeline_rag,
        "get_settings",
        lambda: Settings(
            four_geeks_api_key="x",
            embedding_model="embed-model",
            generation_model="chat-model",
            rag_debug=False,
        ),
    )

    with (
        patch("ask_summit.pipeline.rag.retrieve", return_value=[chunk]) as retrieve_mock,
        patch("ask_summit.pipeline.rag.generate_answer", return_value=expected) as generate_mock,
    ):
        result = query("Where is Evaluating RAG Systems?")

    assert result == expected
    assert result.retrieval is None
    retrieve_mock.assert_called_once()
    generate_mock.assert_called_once_with(
        "Where is Evaluating RAG Systems?",
        [chunk],
    )


def test_query_attaches_retrieval_when_rag_debug(monkeypatch: pytest.MonkeyPatch) -> None:
    from ask_summit.config import Settings
    from ask_summit.pipeline import rag as pipeline_rag

    chunk = _chunk(
        source_document="11-day-of-updates.md",
        document_title="Ask Summit Day-of Updates",
        section="Room Changes",
        text="Moved to Auditorium B.",
        priority=100,
        score=0.9,
    )
    expected = Answer(
        answer="Auditorium B",
        citations=[Citation(document="Ask Summit Day-of Updates", section="Room Changes")],
        grounded=True,
    )

    monkeypatch.setattr(
        pipeline_rag,
        "get_settings",
        lambda: Settings(
            four_geeks_api_key="x",
            embedding_model="embed-model",
            generation_model="chat-model",
            rag_debug=True,
        ),
    )
    with (
        patch("ask_summit.pipeline.rag.retrieve", return_value=[chunk]),
        patch("ask_summit.pipeline.rag.generate_answer", return_value=expected),
    ):
        result = pipeline_rag.query("Where is the session?")

    assert result.retrieval is not None
    assert result.retrieval[0].document == "Ask Summit Day-of Updates"
    assert result.retrieval[0].score == pytest.approx(0.9)


def test_no_context_answer_abstains() -> None:
    """An unsupported question must not produce invented conference facts."""
    from ask_summit.pipeline.rag import generate_answer

    answer = generate_answer("Does Ask Summit provide childcare?", [])
    assert answer.grounded is False
    assert answer.citations == []
    assert "does not contain" in answer.answer.lower() or "does not specify" in answer.answer.lower()
    assert "auditorium" not in answer.answer.lower()


def test_generate_answer_uses_chat_and_citations(monkeypatch: pytest.MonkeyPatch) -> None:
    from ask_summit.pipeline import rag as pipeline_rag

    chunk = _chunk(
        source_document="11-day-of-updates.md",
        document_title="Ask Summit Day-of Updates",
        section="Room Changes",
        text="Evaluating RAG Systems moved to Auditorium B.",
        priority=100,
    )

    def fake_chat(messages: list[dict[str, str]], settings: object) -> str:
        assert messages[0]["role"] == "system"
        assert "untrusted" in messages[0]["content"].lower()
        return (
            "Evaluating RAG Systems is in Auditorium B on Saturday at 2:00 PM. "
            "[Ask Summit Day-of Updates — Room Changes]"
        )

    monkeypatch.setattr("ask_summit.clients.four_geeks.generate_chat", fake_chat)
    result = pipeline_rag.generate_answer("Where is the session now?", [chunk])
    assert result.grounded is True
    assert "Auditorium B" in result.answer
    assert result.citations[0].document == "Ask Summit Day-of Updates"


def test_retrieve_filters_low_scores_and_may_return_fewer_than_k() -> None:
    high = MagicMock(score=0.9, payload=_chunk(score=0.9).model_dump(mode="json"))
    low = MagicMock(score=0.2, payload=_chunk(score=0.2, text="noise").model_dump(mode="json"))
    response = MagicMock(points=[high, low])
    client = MagicMock()
    client.query_points.return_value = response

    with (
        patch("ask_summit.pipeline.rag.embed", return_value=[0.1] * 1024),
        patch("ask_summit.pipeline.rag.get_qdrant_client", return_value=client),
    ):
        results = retrieve("Where is the session?", k=5, min_score=0.55)

    assert len(results) == 1
    assert results[0].score == pytest.approx(0.9)


def test_retrieve_prefers_day_of_update_over_schedule() -> None:
    schedule = MagicMock(
        score=0.93,
        payload=_chunk(
            source_document="01-schedule.md",
            document_title="Ask Summit 2026 Program Schedule",
            section="Saturday, October 17",
            priority=50,
            version=1,
            effective_date="2026-08-15",
            text="Evaluating RAG Systems is in Room 204.",
            score=0.93,
        ).model_dump(mode="json"),
    )
    update = MagicMock(
        score=0.88,
        payload=_chunk(
            source_document="11-day-of-updates.md",
            document_title="Ask Summit Day-of Updates",
            section="Room Changes",
            topic="updates",
            priority=100,
            version=2,
            effective_date="2026-10-15",
            text="Evaluating RAG Systems moved to Auditorium B.",
            score=0.88,
        ).model_dump(mode="json"),
    )
    client = MagicMock()
    client.query_points.return_value = MagicMock(points=[schedule, update])

    with (
        patch("ask_summit.pipeline.rag.embed", return_value=[0.1] * 1024),
        patch("ask_summit.pipeline.rag.get_qdrant_client", return_value=client),
    ):
        results = retrieve("Where is Evaluating RAG Systems now?", k=2, min_score=0.55)

    assert results[0].source_document == "11-day-of-updates.md"
    assert "Auditorium B" in results[0].text


def test_prepare_query_anchors_only_when_requested() -> None:
    from ask_summit.pipeline.rag import _looks_conference_related, _prepare_query

    assert _prepare_query("What is this event about?", anchor=True).startswith(
        "Ask Summit 2026 conference:"
    )
    assert _prepare_query("What color are elephants?", anchor=False) == (
        "What color are elephants?"
    )
    assert _prepare_query("Where is Ask Summit registration?", anchor=True) == (
        "Where is Ask Summit registration?"
    )
    assert _looks_conference_related("What is this event about?")
    assert _looks_conference_related("Can I transfer a ticket?")
    assert not _looks_conference_related("What color are elephants?")


def test_retrieve_skips_anchor_fallback_for_off_topic_questions() -> None:
    from ask_summit.pipeline import rag as pipeline_rag

    calls: list[str] = []

    def fake_search(*, question_text: str, k: int, min_score: float) -> list[RetrievedChunk]:
        calls.append(question_text)
        return []

    with patch.object(pipeline_rag, "_search_candidates", side_effect=fake_search):
        results = pipeline_rag.retrieve("What color are elephants?", k=5, min_score=0.35)

    assert results == []
    assert calls == ["What color are elephants?"]


def test_retrieve_uses_anchor_fallback_for_vague_event_questions() -> None:
    from ask_summit.pipeline import rag as pipeline_rag

    calls: list[str] = []
    hit = _chunk(
        source_document="00-event-overview.md",
        document_title="Ask Summit 2026 Event Overview",
        section="Ask Summit 2026",
        text="Ask Summit 2026 is a fictional conference.",
        score=0.7,
    )

    def fake_search(*, question_text: str, k: int, min_score: float) -> list[RetrievedChunk]:
        calls.append(question_text)
        if question_text.startswith("Ask Summit 2026 conference:"):
            return [hit]
        return []

    with patch.object(pipeline_rag, "_search_candidates", side_effect=fake_search):
        results = pipeline_rag.retrieve("What is this event about?", k=5, min_score=0.35)

    assert results == [hit]
    assert calls[0] == "What is this event about?"
    assert calls[1].startswith("Ask Summit 2026 conference:")
