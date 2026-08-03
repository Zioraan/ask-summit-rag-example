import sqlite3
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from threading import Lock

from ask_summit.config import get_settings
from ask_summit.harness.models import GuardrailDecision, GuardrailEvent, GuardrailSummary

_SCHEMA = """
CREATE TABLE IF NOT EXISTS guardrail_events (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    run_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    failure_type TEXT NOT NULL,
    action TEXT NOT NULL,
    rule TEXT NOT NULL
)
"""


class GuardrailAuditStore:
    """Persist safe guardrail outcomes without user or evidence content."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        with sqlite3.connect(self.path) as connection:
            connection.execute(_SCHEMA)

    def append(self, *, run_id: str, thread_id: str, decision: GuardrailDecision) -> None:
        if decision.action == "allow" or decision.failure_type is None:
            return
        with self._lock, sqlite3.connect(self.path) as connection:
            connection.execute(
                """
                INSERT INTO guardrail_events (
                    timestamp, run_id, thread_id, failure_type, action, rule
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(UTC).isoformat(),
                    run_id,
                    thread_id,
                    decision.failure_type,
                    decision.action,
                    decision.rule,
                ),
            )

    def list_events(self) -> list[GuardrailEvent]:
        with self._lock, sqlite3.connect(self.path) as connection:
            rows = connection.execute(
                """
                SELECT sequence, timestamp, run_id, thread_id,
                       failure_type, action, rule
                FROM guardrail_events ORDER BY sequence
                """
            ).fetchall()
        return [
            GuardrailEvent(
                sequence=row[0],
                timestamp=datetime.fromisoformat(row[1]),
                run_id=row[2],
                thread_id=row[3],
                failure_type=row[4],
                action=row[5],
                rule=row[6],
            )
            for row in rows
        ]

    def summary(self) -> GuardrailSummary:
        events = self.list_events()

        def counts(field: str) -> dict[str, int]:
            result: dict[str, int] = {}
            for event in events:
                value = str(getattr(event, field))
                result[value] = result.get(value, 0) + 1
            return result

        return GuardrailSummary(
            total=len(events),
            by_failure_type=counts("failure_type"),
            by_action=counts("action"),
            by_rule=counts("rule"),
        )


@lru_cache
def get_guardrail_store() -> GuardrailAuditStore:
    return GuardrailAuditStore(get_settings().guardrail_audit_path)
