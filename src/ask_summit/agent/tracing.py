import sqlite3
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from threading import Lock

from ask_summit.agent.models import AgentTraceEvent
from ask_summit.config import get_settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_trace_events (
    run_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    node TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'error')),
    route TEXT,
    summary TEXT NOT NULL,
    duration_ms REAL NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (run_id, sequence)
)
"""


class TraceStore:
    """Small queryable trace index containing safe node-output summaries."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        with sqlite3.connect(self.path) as connection:
            connection.execute(_SCHEMA)

    def append(
        self,
        *,
        run_id: str,
        thread_id: str,
        sequence: int,
        node: str,
        status: str,
        route: str | None,
        summary: str,
        duration_ms: float,
    ) -> None:
        created_at = datetime.now(UTC).isoformat()
        with self._lock, sqlite3.connect(self.path) as connection:
            connection.execute(
                """
                INSERT INTO agent_trace_events (
                    run_id, thread_id, sequence, node, status, route,
                    summary, duration_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    thread_id,
                    sequence,
                    node,
                    status,
                    route,
                    summary,
                    duration_ms,
                    created_at,
                ),
            )

    def list_events(self, run_id: str) -> list[AgentTraceEvent]:
        with self._lock, sqlite3.connect(self.path) as connection:
            rows = connection.execute(
                """
                SELECT run_id, thread_id, sequence, node, status, route,
                       summary, duration_ms, created_at
                FROM agent_trace_events
                WHERE run_id = ?
                ORDER BY sequence ASC
                """,
                (run_id,),
            ).fetchall()
        return [
            AgentTraceEvent(
                run_id=row[0],
                thread_id=row[1],
                sequence=row[2],
                node=row[3],
                status=row[4],
                route=row[5],
                summary=row[6],
                duration_ms=row[7],
                created_at=datetime.fromisoformat(row[8]),
            )
            for row in rows
        ]


@lru_cache
def get_trace_store() -> TraceStore:
    return TraceStore(get_settings().agent_trace_path)
