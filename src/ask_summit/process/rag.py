from pathlib import Path

from ask_summit.models import Chunk, SourceDocument


def load_documents(path: Path) -> list[SourceDocument]:
    """Load and parse the Markdown knowledge-base documents."""
    raise NotImplementedError("Implement Markdown loading and metadata parsing")


def chunk_documents(documents: list[SourceDocument]) -> list[Chunk]:
    """Split documents into semantic, independently understandable chunks."""
    raise NotImplementedError("Implement heading-aware semantic chunking")


def embed(text: str) -> list[float]:
    """Return an embedding produced by the configured embeddings model."""
    if not text.strip():
        raise ValueError("Cannot embed empty text")
    raise NotImplementedError("Call the configured embeddings provider")


def setup() -> None:
    """Recreate and populate the Qdrant collection with all corpus chunks."""
    raise NotImplementedError("Implement idempotent Qdrant indexing")


if __name__ == "__main__":
    setup()
