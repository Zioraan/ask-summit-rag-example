from __future__ import annotations

import re
from datetime import date

from ask_summit.clients.qdrant import get_qdrant_client
from ask_summit.config import get_settings
from ask_summit.models import Answer, Citation, RetrievalHit, RetrievedChunk
from ask_summit.process.rag import embed

# Used only to decide whether an empty raw search should retry with event anchoring.
_CONFERENCE_PHRASES = (
    "this event",
    "the event",
    "the conference",
    "the summit",
    "ask summit",
    "day-of",
    "day of",
    "port aurora",
    "harbor convention",
)
_CONFERENCE_TERMS = frozenset(
    {
        "event",
        "conference",
        "summit",
        "session",
        "sessions",
        "schedule",
        "ticket",
        "tickets",
        "workshop",
        "workshops",
        "speaker",
        "speakers",
        "venue",
        "registration",
        "badge",
        "refund",
        "transfer",
        "room",
        "rooms",
        "auditorium",
        "lab",
        "attendee",
        "attendees",
        "childcare",
        "accessibility",
        "lunch",
        "sponsor",
        "sponsors",
        "exhibit",
        "exhibits",
        "conduct",
        "dietary",
        "wifi",
        "friday",
        "saturday",
        "sunday",
        "october",
        "rag",
        "embedding",
        "embeddings",
    }
)
_ABSTENTION_MARKERS = (
    "does not specify",
    "does not contain",
    "cannot invent",
    "not enough information",
    "not enough detail",
)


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


def _looks_conference_related(question: str) -> bool:
    """True when the question is plausibly about Ask Summit / the event."""
    lowered = question.lower()
    if any(phrase in lowered for phrase in _CONFERENCE_PHRASES):
        return True
    tokens = set(re.findall(r"[a-z0-9]+", lowered))
    return bool(tokens & _CONFERENCE_TERMS)


def _prepare_query(question: str, *, anchor: bool) -> str:
    """Optionally anchor vague attendee questions to the conference name."""
    cleaned = question.strip()
    if not anchor or "ask summit" in cleaned.lower():
        return cleaned
    return f"Ask Summit 2026 conference: {cleaned}"


def _rerank_key(chunk: RetrievedChunk) -> tuple[float, date, int]:
    # Sort primarily by similarity, with a mild precedence boost so day-of updates
    # can outrank slightly higher-scoring but older schedule chunks.
    boosted_score = chunk.score + (chunk.priority / 500.0)
    return (boosted_score, chunk.effective_date, chunk.version)


def _search_candidates(
    *,
    question_text: str,
    k: int,
    min_score: float,
) -> list[RetrievedChunk]:
    settings = get_settings()
    client = get_qdrant_client(settings)
    vector = embed(question_text)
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

    # Prefer the raw question so off-topic prompts are not pulled into the corpus
    # by an unconditional "Ask Summit" prefix.
    candidates = _search_candidates(
        question_text=_prepare_query(question, anchor=False),
        k=k,
        min_score=min_score,
    )
    if candidates:
        return candidates

    # Fallback: only for conference-like questions that scored below the floor
    # without naming Ask Summit (e.g. "What is this event about?").
    if _looks_conference_related(question):
        return _search_candidates(
            question_text=_prepare_query(question, anchor=True),
            k=k,
            min_score=min_score,
        )
    return []


def _answer_looks_like_abstention(content: str) -> bool:
    lowered = content.lower()
    return any(marker in lowered for marker in _ABSTENTION_MARKERS)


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

    if _answer_looks_like_abstention(content):
        return Answer(answer=content, citations=[], grounded=False)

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
