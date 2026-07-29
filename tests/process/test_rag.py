from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from ask_summit.config import get_settings
from ask_summit.process.rag import chunk_documents, embed, load_documents, setup


def test_embed_rejects_empty_text() -> None:
    with pytest.raises(ValueError, match="empty"):
        embed("   ")


def test_load_documents_reads_all_twelve_sources() -> None:
    path = get_settings().knowledge_base_path
    documents = load_documents(path)

    assert len(documents) == 12
    assert documents[0].source_document == "00-event-overview.md"
    assert documents[-1].source_document == "11-day-of-updates.md"
    assert all(document.text.strip() for document in documents)
    assert all(document.document_title for document in documents)
    day_of = next(doc for doc in documents if doc.source_document == "11-day-of-updates.md")
    assert day_of.priority == 100
    assert day_of.version == 2


def test_chunk_documents_preserve_metadata_and_intact_blocks() -> None:
    documents = load_documents(get_settings().knowledge_base_path)
    chunks = chunk_documents(documents)

    assert chunks
    assert all(chunk.text.strip() for chunk in chunks)
    assert all(chunk.source_document.endswith(".md") for chunk in chunks)
    assert all(chunk.section for chunk in chunks)
    assert all(chunk.document_title for chunk in chunks)

    schedule_chunks = [c for c in chunks if c.source_document == "01-schedule.md"]
    saturday = next(c for c in schedule_chunks if "Saturday" in c.section)
    assert "| 2:00 PM | Evaluating RAG Systems | Intermediate | Room 204 |" in saturday.text
    assert saturday.text.count("| 2:00 PM | Evaluating RAG Systems |") == 1

    transfer = next(
        c
        for c in chunks
        if c.source_document == "04-tickets-and-refunds.md" and "Ticket Transfers" in c.section
    )
    assert "October 12, 2026, at 12:00 PM Eastern" in transfer.text
    assert "Student tickets may only be transferred" in transfer.text

    workshop = next(
        c
        for c in chunks
        if c.source_document == "03-workshops.md" and "Required Equipment" in c.section
    )
    assert "Python 3.12" in workshop.text
    assert "Docker Desktop" in workshop.text


def test_chunk_dry_run_counts() -> None:
    documents = load_documents(Path("data/knowledge-base"))
    chunks = chunk_documents(documents)
    assert len(documents) == 12
    assert len(chunks) >= 12


def test_setup_leaves_collection_untouched_when_embedding_fails() -> None:
    client = MagicMock()
    client.collection_exists.return_value = True

    with (
        patch("ask_summit.clients.qdrant.get_qdrant_client", return_value=client),
        patch("ask_summit.process.rag.embed", side_effect=RuntimeError("provider down")),
        pytest.raises(RuntimeError, match="provider down"),
    ):
        setup()

    client.delete_collection.assert_not_called()
    client.create_collection.assert_not_called()
    client.upsert.assert_not_called()
