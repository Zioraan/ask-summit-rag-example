import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from pydantic import BaseModel

_SCHEMA = """
CREATE TABLE IF NOT EXISTS mcp_tool_audit (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    client_identity TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    authorization_outcome TEXT NOT NULL,
    result_category TEXT NOT NULL,
    correlation_id TEXT NOT NULL
)
"""


class MCPAuditEvent(BaseModel):
    sequence: int
    timestamp: datetime
    client_identity: str
    tool_name: str
    authorization_outcome: str
    result_category: str
    correlation_id: str


class MCPAuditStore:
    """Persist token-free MCP authorization and result summaries."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        with sqlite3.connect(self.path) as connection:
            connection.execute(_SCHEMA)

    def append(
        self,
        *,
        client_identity: str,
        tool_name: str,
        authorization_outcome: str,
        result_category: str,
        correlation_id: str,
    ) -> None:
        with self._lock, sqlite3.connect(self.path) as connection:
            connection.execute(
                """
                INSERT INTO mcp_tool_audit (
                    timestamp, client_identity, tool_name, authorization_outcome,
                    result_category, correlation_id
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(UTC).isoformat(),
                    client_identity,
                    tool_name,
                    authorization_outcome,
                    result_category,
                    correlation_id,
                ),
            )

    def list_events(self) -> list[MCPAuditEvent]:
        with self._lock, sqlite3.connect(self.path) as connection:
            rows = connection.execute(
                """
                SELECT sequence, timestamp, client_identity, tool_name,
                       authorization_outcome, result_category, correlation_id
                FROM mcp_tool_audit
                ORDER BY sequence
                """
            ).fetchall()
        return [
            MCPAuditEvent(
                sequence=row[0],
                timestamp=datetime.fromisoformat(row[1]),
                client_identity=row[2],
                tool_name=row[3],
                authorization_outcome=row[4],
                result_category=row[5],
                correlation_id=row[6],
            )
            for row in rows
        ]
