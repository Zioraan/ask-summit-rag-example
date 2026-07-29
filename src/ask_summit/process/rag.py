from __future__ import annotations

import math
import re
import time
from datetime import date
from pathlib import Path

from ask_summit.models import Chunk, SourceDocument

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
# Rough token estimate: ~4 characters per token for English Markdown.
CHARS_PER_TOKEN = 4
TARGET_MIN_TOKENS = 80
TARGET_MAX_TOKENS = 600


def _parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    text = raw.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        raise ValueError("Document is missing a YAML-like front matter block")
    rest = text[4:]
    end = rest.find("\n---\n")
    if end < 0:
        raise ValueError("Document front matter is not closed with ---")
    meta_block = rest[:end]
    body = rest[end + 5 :].strip()

    metadata: dict[str, str] = {}
    for line in meta_block.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"Invalid front matter line: {line!r}")
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip()

    required = ("title", "topic", "version", "effective_date", "priority")
    missing = [key for key in required if key not in metadata]
    if missing:
        raise ValueError(f"Front matter missing keys: {', '.join(missing)}")
    return metadata, body


def load_documents(path: Path) -> list[SourceDocument]:
    """Load and parse the Markdown knowledge-base documents."""
    if not path.exists():
        raise FileNotFoundError(f"Knowledge base path does not exist: {path}")

    documents: list[SourceDocument] = []
    for file_path in sorted(path.glob("*.md")):
        raw = file_path.read_text(encoding="utf-8")
        metadata, body = _parse_front_matter(raw)
        documents.append(
            SourceDocument(
                source_document=file_path.name,
                document_title=metadata["title"],
                topic=metadata["topic"],
                version=int(metadata["version"]),
                effective_date=date.fromisoformat(metadata["effective_date"]),
                priority=int(metadata["priority"]),
                text=body,
            )
        )
    return documents


def _estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / CHARS_PER_TOKEN))


def _split_long_section(text: str, max_tokens: int = TARGET_MAX_TOKENS) -> list[str]:
    """Split only unusually long sections on paragraph boundaries."""
    if _estimate_tokens(text) <= max_tokens:
        return [text]

    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    if len(paragraphs) <= 1:
        return [text]

    pieces: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for paragraph in paragraphs:
        paragraph_tokens = _estimate_tokens(paragraph)
        if current and current_tokens + paragraph_tokens > max_tokens:
            pieces.append("\n\n".join(current))
            # Modest overlap: keep the last paragraph as context for the next piece.
            current = [current[-1], paragraph] if current else [paragraph]
            current_tokens = _estimate_tokens("\n\n".join(current))
        else:
            current.append(paragraph)
            current_tokens += paragraph_tokens
    if current:
        pieces.append("\n\n".join(current))
    return pieces


def _section_label(title: str, parents: list[str]) -> str:
    if parents:
        return f"{parents[-1]} — {title}"
    return title


def _chunk_body(title: str, parents: list[str], body: str) -> str:
    label = _section_label(title, parents)
    prefix_parts = parents + ([title] if title else [])
    # Include a short parent heading path so the chunk is understandable alone.
    heading_path = " > ".join(prefix_parts) if prefix_parts else label
    return f"{heading_path}\n\n{body.strip()}".strip()


def _iter_heading_sections(text: str) -> list[dict[str, object]]:
    """Return ordered sections with heading level, title, parents, and body."""
    lines = text.splitlines()
    sections: list[dict[str, object]] = []
    stack: list[tuple[int, str]] = []
    current_level = 0
    current_title = ""
    current_parents: list[str] = []
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_lines
        body = "\n".join(current_lines).strip()
        if not body and not current_title:
            current_lines = []
            return
        sections.append(
            {
                "level": current_level,
                "title": current_title or "Introduction",
                "parents": list(current_parents),
                "body": body,
            }
        )
        current_lines = []

    for line in lines:
        heading = HEADING_RE.match(line)
        if heading:
            flush()
            level = len(heading.group(1))
            title = heading.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            current_parents = [item[1] for item in stack]
            stack.append((level, title))
            current_level = level
            current_title = title
            continue
        current_lines.append(line)

    flush()
    return sections


def _merge_small_sections(sections: list[dict[str, object]]) -> list[dict[str, object]]:
    """Merge very small neighboring sections that share the same parent path."""
    if not sections:
        return []

    merged: list[dict[str, object]] = []
    for section in sections:
        body = str(section["body"]).strip()
        if not body:
            continue
        if not merged:
            merged.append(dict(section))
            continue

        previous = merged[-1]
        same_parents = previous["parents"] == section["parents"]
        same_parent_title = (
            same_parents
            and previous["parents"] == section["parents"]
            and int(previous["level"]) == int(section["level"])
        )
        small = (
            _estimate_tokens(str(previous["body"])) < TARGET_MIN_TOKENS
            or _estimate_tokens(body) < TARGET_MIN_TOKENS
        )
        combined = f"{previous['body']}\n\n{section['title']}\n\n{body}".strip()
        if same_parent_title and small and _estimate_tokens(combined) <= TARGET_MAX_TOKENS:
            previous["title"] = f"{previous['title']}; {section['title']}"
            previous["body"] = combined
        else:
            merged.append(dict(section))
    return merged


def chunk_documents(documents: list[SourceDocument]) -> list[Chunk]:
    """Split documents into semantic, independently understandable chunks."""
    chunks: list[Chunk] = []
    for document in documents:
        sections = _merge_small_sections(_iter_heading_sections(document.text))
        chunk_index = 0
        for section in sections:
            title = str(section["title"])
            parents = list(section["parents"])  # type: ignore[arg-type]
            body = str(section["body"]).strip()
            if not body:
                continue
            for piece in _split_long_section(body):
                text = _chunk_body(title, parents, piece)
                chunks.append(
                    Chunk(
                        source_document=document.source_document,
                        document_title=document.document_title,
                        section=_section_label(title, parents),
                        topic=document.topic,
                        version=document.version,
                        effective_date=document.effective_date,
                        priority=document.priority,
                        chunk_index=chunk_index,
                        text=text,
                    )
                )
                chunk_index += 1
    return chunks


def embed(text: str) -> list[float]:
    """Return an embedding produced by the configured embeddings model."""
    if not text.strip():
        raise ValueError("Cannot embed empty text")
    from ask_summit.clients.four_geeks import embed_text
    from ask_summit.config import get_settings

    return embed_text(text, get_settings())


def _validate_vector(values: list[float], expected_size: int) -> list[float]:
    if not values:
        raise ValueError("embedding vector is empty")
    if len(values) != expected_size:
        raise ValueError(
            f"embedding dimension mismatch: expected {expected_size}, got {len(values)}"
        )
    if not all(isinstance(value, (int, float)) and math.isfinite(float(value)) for value in values):
        raise ValueError("embedding vector contains non-finite or non-numeric values")
    return [float(value) for value in values]


def _chunk_payload(chunk: Chunk) -> dict[str, object]:
    return {
        "source_document": chunk.source_document,
        "document_title": chunk.document_title,
        "section": chunk.section,
        "topic": chunk.topic,
        "version": chunk.version,
        "effective_date": chunk.effective_date.isoformat(),
        "priority": chunk.priority,
        "chunk_index": chunk.chunk_index,
        "text": chunk.text,
    }


def setup() -> None:
    """Recreate and populate the Qdrant collection with all corpus chunks."""
    import logging

    from qdrant_client.http import models as qmodels

    from ask_summit.clients.qdrant import get_qdrant_client
    from ask_summit.config import get_settings

    logger = logging.getLogger(__name__)
    settings = get_settings()
    client = get_qdrant_client(settings)

    # 1-3. Prepare documents, chunks, and embeddings before touching the collection.
    documents = load_documents(settings.knowledge_base_path)
    chunks = chunk_documents(documents)
    if not chunks:
        raise RuntimeError("No chunks produced from the knowledge base")

    prepared: list[tuple[int, list[float], dict[str, object]]] = []
    for point_id, chunk in enumerate(chunks):
        vector = _validate_vector(embed(chunk.text), settings.embedding_vector_size)
        prepared.append((point_id, vector, _chunk_payload(chunk)))
        # Pace requests to reduce classroom-provider rate limits during indexing.
        if point_id + 1 < len(chunks):
            time.sleep(0.35)

    collection = settings.qdrant_collection
    # 4-6. Replace only after preparation succeeds.
    if client.collection_exists(collection):
        client.delete_collection(collection)

    client.create_collection(
        collection_name=collection,
        vectors_config=qmodels.VectorParams(
            size=settings.embedding_vector_size,
            distance=qmodels.Distance.COSINE,
        ),
    )

    batch_size = 32
    for start in range(0, len(prepared), batch_size):
        batch = prepared[start : start + batch_size]
        client.upsert(
            collection_name=collection,
            points=[
                qmodels.PointStruct(id=point_id, vector=vector, payload=payload)
                for point_id, vector, payload in batch
            ],
            wait=True,
        )

    stored = client.count(collection_name=collection, exact=True).count
    if stored != len(prepared):
        raise RuntimeError(
            f"Qdrant point-count mismatch: expected {len(prepared)}, stored {stored}"
        )

    logger.info(
        "Indexed %s documents into %s chunks (collection=%s)",
        len(documents),
        len(prepared),
        collection,
    )
    print(f"document_count {len(documents)}")
    print(f"chunk_count {len(prepared)}")
    print(f"collection {collection}")
    print(f"point_count {stored}")


if __name__ == "__main__":
    setup()
