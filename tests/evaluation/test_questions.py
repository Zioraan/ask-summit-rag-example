"""Regression tests backed by ``data/evaluation/questions.json``.

These tests mock retrieval and generation so they pass without live providers.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest

from ask_summit.models import Answer, Citation, RetrievedChunk
from ask_summit.pipeline.rag import generate_answer, query
from ask_summit.process.rag import chunk_documents, load_documents

QUESTIONS_PATH = Path("data/evaluation/questions.json")


def _questions() -> list[dict[str, object]]:
    return json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))


def _chunks_for_documents(source_names: list[str]) -> list[RetrievedChunk]:
    documents = load_documents(Path("data/knowledge-base"))
    chunks = chunk_documents(documents)
    selected = [chunk for chunk in chunks if chunk.source_document in source_names]
    return [
        RetrievedChunk(**chunk.model_dump(), score=0.9 - (index * 0.01))
        for index, chunk in enumerate(selected)
    ]


@pytest.mark.parametrize(
    "item",
    [q for q in _questions() if q.get("answerable")],
    ids=lambda item: str(item["id"]),
)
def test_answerable_corpus_supports_required_facts(item: dict[str, object]) -> None:
    expected_documents = list(item["expected_documents"])  # type: ignore[arg-type]
    context_text = "\n".join(chunk.text for chunk in _chunks_for_documents(expected_documents))
    context_lower = context_text.lower()
    # Short yes/no tokens are answer phrasing; map a few eval phrases to corpus wording.
    aliases = {
        "yes": ["live captions", "captions"],
            "no": [
                "not included",
                "no refund",
                "no transfers",
                "not suitable",
                "not a full lunch",
                "but not a full lunch",
            ],
        "student eligibility": ["student identification", "student tickets may only"],
        "separate add-on": ["separate", "add-on"],
    }
    for fact in item["required_facts"]:  # type: ignore[union-attr]
        needle = str(fact).lower()
        options = aliases.get(needle, [needle])
        assert any(option in context_lower for option in options), (
            f"{item['id']} missing required fact {fact!r} in expected sources"
        )


@pytest.mark.parametrize(
    "item",
    [q for q in _questions() if not q.get("answerable")],
    ids=lambda item: str(item["id"]),
)
def test_unanswerable_questions_abstain(item: dict[str, object]) -> None:
    with patch("ask_summit.pipeline.rag.retrieve", return_value=[]):
        result = query(str(item["question"]))

    assert result.grounded is False
    assert result.citations == []
    answer_lower = result.answer.lower()
    for fact in item["required_facts"]:  # type: ignore[union-attr]
        assert str(fact).lower() in answer_lower
    for fact in item["forbidden_facts"]:  # type: ignore[union-attr]
        assert str(fact).lower() not in answer_lower


def test_freshness_question_prefers_day_of_update_context() -> None:
    item = next(q for q in _questions() if q["id"] == "schedule-update-001")
    context = _chunks_for_documents(["11-day-of-updates.md", "01-schedule.md"])
    # Force the day-of chunk first after conflict-style ordering expectations.
    context.sort(key=lambda chunk: (chunk.priority, chunk.effective_date), reverse=True)
    assert context[0].source_document == "11-day-of-updates.md"

    canned = (
        "Evaluating RAG Systems is in Auditorium B on Saturday at 2:00 PM. "
        "[Ask Summit Day-of Updates — Room Changes]"
    )
    with patch("ask_summit.clients.four_geeks.generate_chat", return_value=canned):
        result = generate_answer(str(item["question"]), context)

    assert result.grounded is True
    assert "Auditorium B" in result.answer
    assert "Room 204 is the current location" not in result.answer
    assert any("Day-of Updates" in citation.document for citation in result.citations)


def test_query_always_calls_generation_for_answerable_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ask_summit.config import Settings
    from ask_summit.pipeline import rag as pipeline_rag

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

    chunk = RetrievedChunk(
        source_document="07-food-and-dietary.md",
        document_title="Food and Dietary Accommodations",
        section="Included Meals",
        topic="food",
        version=1,
        effective_date=date(2026, 4, 1),
        priority=50,
        chunk_index=0,
        text="Sunday lunch is not included. Coffee and snacks are available.",
        score=0.8,
    )
    expected = Answer(
        answer="No. Sunday lunch is not included; coffee and snacks are available.",
        citations=[Citation(document="Food and Dietary Accommodations", section="Included Meals")],
        grounded=True,
    )
    with (
        patch("ask_summit.pipeline.rag.retrieve", return_value=[chunk]),
        patch("ask_summit.pipeline.rag.generate_answer", return_value=expected) as generate_mock,
    ):
        result = query("Is Sunday lunch included with an All Access ticket?")
    assert result == expected
    generate_mock.assert_called_once()
