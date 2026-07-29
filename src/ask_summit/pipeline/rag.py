from __future__ import annotations

from datetime import date

from ask_summit.clients.qdrant import get_qdrant_client
from ask_summit.config import get_settings
from ask_summit.models import Answer, Citation, RetrievalHit, RetrievedChunk
from ask_summit.process.rag import embed


def _payload_to_chunk(payload: dict[str, object], score: float) -> RetrievedChunk:
    effective = payload["effective_date"]
    if isinstance(effective, str):
        effective_date = date.fromisoformat(effective)
    else:
        effective_date = date.fromisoformat(str(effective))
    return RetrievedChunk(
        source_document=str(payload["source_document"]),
        document_title=str(payload["document_title"]),
        section=str(payload["section"]),
        topic=str(payload["topic"]),
        version=int(payload["version"]),  # type: ignore[arg-type]
        effective_date=effective_date,
        priority=int(payload["priority"]),  # type: ignore[arg-type]
        chunk_index=int(payload["chunk_index"]),  # type: ignore[arg-type]
        text=str(payload["text"]),
        score=float(score),
    )


def _prepare_query(question: str) -> str:
    """Anchor vague attendee questions to the conference so embeddings match the corpus."""
    cleaned = question.strip()
    if "ask summit" in cleaned.lower():
        return cleaned
    return f"Ask Summit 2026 conference: {cleaned}"


def _rerank_key(chunk: RetrievedChunk) -> tuple[float, date, int]:
    # Sort primarily by similarity, with a mild precedence boost so day-of updates
    # can outrank slightly higher-scoring but older schedule chunks.
    boosted_score = chunk.score + (chunk.priority / 500.0)
    return (boosted_score, chunk.effective_date, chunk.version)


def retrieve(
    question: str,
    *,
    k: int | None = None,
    min_score: float | None = None,
) -> list[RetrievedChunk]:
    """Retrieve relevant chunks and resolve conflicts using source precedence."""
    if not question.strip():
        raise ValueError("Question cannot be blank")

    settings = get_settings()
    if k is None:
        k = settings.retrieval_k
    if min_score is None:
        min_score = settings.retrieval_min_score
    client = get_qdrant_client(settings)
    vector = embed(_prepare_query(question))

    # Fetch extra candidates so precedence can promote fresher / higher-priority hits.
    limit = max(k * 2, k)
    response = client.query_points(
        collection_name=settings.qdrant_collection,
        query=vector,
        limit=limit,
        with_payload=True,
    )

    candidates: list[RetrievedChunk] = []
    for point in response.points:
        score = float(point.score)
        if score < min_score:
            continue
        payload = point.payload or {}
        if not isinstance(payload, dict):
            continue
        candidates.append(_payload_to_chunk(payload, score))

    candidates.sort(key=_rerank_key, reverse=True)
    return candidates[:k]


def generate_answer(question: str, context: list[RetrievedChunk]) -> Answer:
    """Generate a grounded, cited answer from retrieved conference context."""
    from ask_summit.clients.four_geeks import generate_chat
    from ask_summit.config import get_settings
    from ask_summit.prompts import build_grounded_messages

    if not question.strip():
        raise ValueError("Question cannot be blank")

    if not context:
        return Answer(
            answer=(
                "The Ask Summit knowledge base does not specify that information and "
                "does not contain enough detail to answer. I cannot invent conference "
                "facts, discounts, or policies. Please contact the event team for confirmation."
            ),
            citations=[],
            grounded=False,
        )

    settings = get_settings()
    messages = build_grounded_messages(question, context)
    content = generate_chat(messages, settings)

    citations: list[Citation] = []
    seen: set[tuple[str, str]] = set()
    for chunk in context:
        key = (chunk.document_title, chunk.section)
        if key in seen:
            continue
        # Include citations for chunks whose title or section appears in the answer,
        # and always keep the top evidence citation for grounded answers.
        if (
            not citations
            or chunk.document_title in content
            or chunk.section in content
            or f"[{chunk.document_title}" in content
        ):
            citations.append(
                Citation(document=chunk.document_title, section=chunk.section)
            )
            seen.add(key)

    if not citations:
        citations.append(
            Citation(document=context[0].document_title, section=context[0].section)
        )

    return Answer(answer=content, citations=citations, grounded=True)


def _retrieval_hits(context: list[RetrievedChunk]) -> list[RetrievalHit]:
    return [
        RetrievalHit(
            document=chunk.document_title,
            section=chunk.section,
            score=chunk.score,
            version=chunk.version,
            effective_date=chunk.effective_date,
            text=chunk.text,
        )
        for chunk in context
    ]


def query(question: str) -> Answer:
    """Public RAG entry point: retrieve evidence, then generate an answer."""
    settings = get_settings()
    context = retrieve(
        question,
        k=settings.retrieval_k,
        min_score=settings.retrieval_min_score,
    )
    answer = generate_answer(question, context)
    if settings.rag_debug:
        return answer.model_copy(update={"retrieval": _retrieval_hits(context)})
    return answer
