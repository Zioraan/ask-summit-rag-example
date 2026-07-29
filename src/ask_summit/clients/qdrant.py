"""Qdrant client construction shared by indexing and retrieval.

Keep collection rebuilding in ``process/rag.py`` and search behavior in
``pipeline/rag.py``.
"""

from __future__ import annotations

from qdrant_client import QdrantClient

from ask_summit.config import Settings


def get_qdrant_client(settings: Settings) -> QdrantClient:
    """Create the configured Qdrant client without performing RAG operations."""
    return QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key or None,
        prefer_grpc=False,
    )
