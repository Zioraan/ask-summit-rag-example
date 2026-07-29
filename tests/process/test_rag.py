import pytest

from ask_summit.process.rag import embed


def test_embed_rejects_empty_text() -> None:
    with pytest.raises(ValueError, match="empty"):
        embed("   ")
