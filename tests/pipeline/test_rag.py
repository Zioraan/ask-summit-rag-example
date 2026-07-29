from unittest.mock import patch

import pytest

from ask_summit.models import Answer, Citation, RetrievedChunk
from ask_summit.pipeline.rag import query


def test_query_passes_retrieved_context_to_generation() -> None:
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

    with (
        patch("ask_summit.pipeline.rag.retrieve", return_value=[chunk]) as retrieve_mock,
        patch("ask_summit.pipeline.rag.generate_answer", return_value=expected) as generate_mock,
    ):
        result = query("Where is Evaluating RAG Systems?")

    assert result == expected
    retrieve_mock.assert_called_once()
    generate_mock.assert_called_once_with(
        "Where is Evaluating RAG Systems?",
        [chunk],
    )


@pytest.mark.skip(reason="Implement after generate_answer is complete")
def test_no_context_answer_abstains() -> None:
    """An unsupported question must not produce invented conference facts."""
