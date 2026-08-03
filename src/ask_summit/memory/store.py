import sqlite3
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from threading import Lock
from uuid import uuid4

from ask_summit.config import get_settings
from ask_summit.memory.models import MemoryEntry, MemoryProposalRecord
from ask_summit.memory.policy import Candidate

_SCHEMA = """
CREATE TABLE IF NOT EXISTS memory_proposals (
    proposal_id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    category TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected', 'edited', 'ambiguous')),
    edited_value TEXT,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_memory_proposal
ON memory_proposals(profile_id) WHERE status = 'pending';
CREATE TABLE IF NOT EXISTS memory_entries (
    memory_id TEXT PRIMARY KEY,
    profile_id TEXT NOT NULL,
    category TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    source_proposal_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    UNIQUE(profile_id, category, key)
);
"""


class MemoryStore:
    """Bounded SQLite memory with an explicit proposal and decision audit."""

    def __init__(self, path: Path, *, max_entries: int = 20, ttl_days: int = 90) -> None:
        self.path = path
        self.max_entries = max_entries
        self.ttl_days = ttl_days
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        with sqlite3.connect(self.path) as connection:
            connection.executescript(_SCHEMA)

    def create_proposal(self, profile_id: str, candidate: Candidate) -> MemoryProposalRecord:
        proposal_id = str(uuid4())
        created_at = datetime.now(UTC)
        with self._lock, sqlite3.connect(self.path) as connection:
            connection.execute(
                """
                INSERT INTO memory_proposals (
                    proposal_id, profile_id, category, key, value, reason,
                    status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    proposal_id,
                    profile_id,
                    candidate.category,
                    candidate.key,
                    candidate.value,
                    "explicit reusable preference",
                    created_at.isoformat(),
                ),
            )
        proposal = self.get_pending(profile_id)
        if proposal is None:  # pragma: no cover - protects against database corruption
            raise RuntimeError("Created memory proposal could not be loaded")
        return proposal

    def get_pending(self, profile_id: str) -> MemoryProposalRecord | None:
        with self._lock, sqlite3.connect(self.path) as connection:
            row = connection.execute(
                """
                SELECT proposal_id, profile_id, category, key, value, reason,
                       status, edited_value, created_at, resolved_at
                FROM memory_proposals
                WHERE profile_id = ? AND status = 'pending'
                """,
                (profile_id,),
            ).fetchone()
        return _proposal(row) if row else None

    def resolve(self, proposal_id: str, outcome: str, edited_value: str | None = None) -> None:
        resolved_at = datetime.now(UTC).isoformat()
        with self._lock, sqlite3.connect(self.path) as connection:
            cursor = connection.execute(
                """
                UPDATE memory_proposals
                SET status = ?, edited_value = ?, resolved_at = ?
                WHERE proposal_id = ? AND status = 'pending'
                """,
                (outcome, edited_value, resolved_at, proposal_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Memory proposal is missing or already resolved")

    def consolidate(self, proposal: MemoryProposalRecord, value: str) -> MemoryEntry:
        now = datetime.now(UTC)
        expires_at = now + timedelta(days=self.ttl_days)
        memory_id = str(uuid4())
        with self._lock, sqlite3.connect(self.path) as connection:
            connection.execute(
                """
                INSERT INTO memory_entries (
                    memory_id, profile_id, category, key, value, source_proposal_id,
                    created_at, updated_at, expires_at, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                ON CONFLICT(profile_id, category, key) DO UPDATE SET
                    value = excluded.value,
                    source_proposal_id = excluded.source_proposal_id,
                    updated_at = excluded.updated_at,
                    expires_at = excluded.expires_at,
                    active = 1
                """,
                (
                    memory_id,
                    proposal.profile_id,
                    proposal.category,
                    proposal.key,
                    value,
                    proposal.proposal_id,
                    now.isoformat(),
                    now.isoformat(),
                    expires_at.isoformat(),
                ),
            )
            self._bound_entries(connection, proposal.profile_id, now)
        return next(
            item for item in self.list_active(proposal.profile_id) if item.key == proposal.key
        )

    def list_active(self, profile_id: str) -> list[MemoryEntry]:
        now = datetime.now(UTC)
        with self._lock, sqlite3.connect(self.path) as connection:
            connection.execute(
                "UPDATE memory_entries SET active = 0 WHERE expires_at <= ?",
                (now.isoformat(),),
            )
            self._bound_entries(connection, profile_id, now)
            rows = connection.execute(
                """
                SELECT memory_id, profile_id, category, key, value,
                       source_proposal_id, created_at, updated_at, expires_at
                FROM memory_entries
                WHERE profile_id = ? AND active = 1
                ORDER BY updated_at DESC
                """,
                (profile_id,),
            ).fetchall()
        return [_entry(row) for row in rows]

    def list_proposals(self, profile_id: str) -> list[MemoryProposalRecord]:
        with self._lock, sqlite3.connect(self.path) as connection:
            rows = connection.execute(
                """
                SELECT proposal_id, profile_id, category, key, value, reason,
                       status, edited_value, created_at, resolved_at
                FROM memory_proposals WHERE profile_id = ? ORDER BY created_at DESC
                """,
                (profile_id,),
            ).fetchall()
        return [_proposal(row) for row in rows]

    def _bound_entries(
        self, connection: sqlite3.Connection, profile_id: str, now: datetime
    ) -> None:
        connection.execute(
            """
            UPDATE memory_entries SET active = 0
            WHERE memory_id IN (
                SELECT memory_id FROM memory_entries
                WHERE profile_id = ? AND active = 1 AND expires_at > ?
                ORDER BY updated_at DESC LIMIT -1 OFFSET ?
            )
            """,
            (profile_id, now.isoformat(), self.max_entries),
        )


def _proposal(row: tuple[object, ...]) -> MemoryProposalRecord:
    return MemoryProposalRecord(
        proposal_id=str(row[0]),
        profile_id=str(row[1]),
        category=str(row[2]),
        key=str(row[3]),
        value=str(row[4]),
        reason=str(row[5]),
        status=str(row[6]),
        edited_value=str(row[7]) if row[7] is not None else None,
        created_at=datetime.fromisoformat(str(row[8])),
        resolved_at=datetime.fromisoformat(str(row[9])) if row[9] else None,
    )


def _entry(row: tuple[object, ...]) -> MemoryEntry:
    return MemoryEntry(
        memory_id=str(row[0]),
        profile_id=str(row[1]),
        category=str(row[2]),
        key=str(row[3]),
        value=str(row[4]),
        source_proposal_id=str(row[5]),
        created_at=datetime.fromisoformat(str(row[6])),
        updated_at=datetime.fromisoformat(str(row[7])),
        expires_at=datetime.fromisoformat(str(row[8])),
    )


@lru_cache
def get_memory_store() -> MemoryStore:
    settings = get_settings()
    return MemoryStore(
        settings.memory_db_path,
        max_entries=settings.memory_max_entries,
        ttl_days=settings.memory_ttl_days,
    )
