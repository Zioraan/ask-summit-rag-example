"""Low-level HTTP boundary for the two 4Geeks model endpoints.

Implement this module during Phase 2 of ``plan.md`` using ``httpx`` directly.
Do not add retrieval, prompting, chunking, or Qdrant behavior here.
"""

from ask_summit.config import Settings


def embed_text(text: str, settings: Settings) -> list[float]:
    """Return one verified 1024-dimensional embedding.

    Required behavior is documented in
    ``docs/decisions/0002-explicit-http-clients.md``.
    """
    raise NotImplementedError("Implement during live-build Phase 2")


def generate_chat(
    messages: list[dict[str, str]],
    settings: Settings,
) -> str:
    """Return the nonempty assistant content from one chat completion."""
    raise NotImplementedError("Implement during live-build Phase 2")
