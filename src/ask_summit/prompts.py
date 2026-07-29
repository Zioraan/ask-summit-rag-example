"""Grounded-generation prompt construction.

Implement this module during Phase 5 of ``plan.md``. The generated messages
must mark retrieved excerpts as untrusted evidence, require citations, and
require abstention when the evidence is insufficient.
"""

from ask_summit.models import RetrievedChunk


def build_grounded_messages(
    question: str,
    context: list[RetrievedChunk],
) -> list[dict[str, str]]:
    """Build provider-ready chat messages from a question and retrieved chunks."""
    raise NotImplementedError("Implement during live-build Phase 5")
