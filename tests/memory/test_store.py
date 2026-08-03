import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ask_summit.memory.policy import find_candidate
from ask_summit.memory.store import MemoryStore


def _candidate(text: str):
    candidate = find_candidate(text)
    assert candidate is not None
    return candidate


def test_proposal_is_not_memory_until_approved(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "memory.sqlite3")
    proposal = store.create_proposal("demo-1", _candidate("I prefer concise answers"))

    assert store.list_active("demo-1") == []
    store.resolve(proposal.proposal_id, "approved")
    store.consolidate(proposal, proposal.value)

    memories = store.list_active("demo-1")
    assert [(item.key, item.value) for item in memories] == [("response_style", "concise")]
    assert store.list_proposals("demo-1")[0].status == "approved"


def test_one_pending_proposal_per_profile(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "memory.sqlite3")
    store.create_proposal("demo-1", _candidate("I prefer concise answers"))

    with pytest.raises(sqlite3.IntegrityError):
        store.create_proposal("demo-1", _candidate("Show me advanced sessions"))


def test_rejected_and_ambiguous_proposals_never_consolidate(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "memory.sqlite3")
    for index, outcome in enumerate(("rejected", "ambiguous")):
        profile_id = f"demo-{index}"
        proposal = store.create_proposal(profile_id, _candidate("I prefer concise answers"))
        store.resolve(proposal.proposal_id, outcome)
        assert store.list_active(profile_id) == []


def test_consolidation_deduplicates_and_enforces_profile_bound(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "memory.sqlite3", max_entries=2)
    preferences = (
        "I prefer concise answers",
        "Show me advanced sessions",
        "Use 24-hour time",
    )
    for text in preferences:
        proposal = store.create_proposal("demo-1", _candidate(text))
        store.resolve(proposal.proposal_id, "approved")
        store.consolidate(proposal, proposal.value)

    assert len(store.list_active("demo-1")) == 2

    replacement = store.create_proposal("demo-1", _candidate("I prefer detailed answers"))
    store.resolve(replacement.proposal_id, "edited", "detailed")
    store.consolidate(replacement, "detailed")
    values = {(item.key, item.value) for item in store.list_active("demo-1")}
    assert ("response_style", "detailed") in values


def test_expired_memory_is_archived(tmp_path: Path) -> None:
    path = tmp_path / "memory.sqlite3"
    store = MemoryStore(path)
    proposal = store.create_proposal("demo-1", _candidate("I prefer concise answers"))
    store.resolve(proposal.proposal_id, "approved")
    entry = store.consolidate(proposal, proposal.value)
    expired = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE memory_entries SET expires_at = ? WHERE memory_id = ?",
            (expired, entry.memory_id),
        )

    assert store.list_active("demo-1") == []
