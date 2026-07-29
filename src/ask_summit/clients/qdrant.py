"""Qdrant client construction shared by indexing and retrieval.

Implement this module during Phase 3 of ``plan.md``. Keep collection rebuilding
in ``process/rag.py`` and search behavior in ``pipeline/rag.py``.
"""

from typing import Any

from ask_summit.config import Settings


def get_qdrant_client(settings: Settings) -> Any:
    """Create the configured Qdrant client without performing RAG operations."""
    raise NotImplementedError("Implement during live-build Phase 3")
