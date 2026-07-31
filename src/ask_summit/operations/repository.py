import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from ask_summit.operations.models import (
    Incident,
    IncidentCreate,
    IncidentStatusUpdate,
    InventoryProduct,
)

_TRANSITIONS: dict[str, frozenset[str]] = {
    "open": frozenset({"acknowledged", "cancelled"}),
    "acknowledged": frozenset({"in_progress", "waiting_for_attendee", "cancelled"}),
    "in_progress": frozenset(
        {"waiting_for_attendee", "ready_for_pickup", "resolved", "cancelled"}
    ),
    "waiting_for_attendee": frozenset({"in_progress", "resolved", "cancelled"}),
    "ready_for_pickup": frozenset({"resolved", "closed", "cancelled"}),
    "resolved": frozenset({"closed"}),
    "closed": frozenset(),
    "cancelled": frozenset(),
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    summary TEXT NOT NULL,
    status TEXT NOT NULL,
    priority TEXT NOT NULL,
    source TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolution TEXT
);
CREATE TABLE IF NOT EXISTS inventory_products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    available_quantity INTEGER NOT NULL CHECK (available_quantity >= 0),
    reserved_quantity INTEGER NOT NULL CHECK (reserved_quantity >= 0),
    location TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


class IncidentNotFoundError(LookupError):
    pass


class InvalidIncidentTransitionError(ValueError):
    pass


class OperationsRepository:
    """SQLite source of truth for deterministic fictional operations data."""

    def __init__(
        self,
        path: Path,
        *,
        incidents_seed_path: Path,
        inventory_seed_path: Path,
    ) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        with sqlite3.connect(self.path) as connection:
            connection.executescript(_SCHEMA)
            self._seed_if_empty(connection, incidents_seed_path, inventory_seed_path)

    @staticmethod
    def _seed_if_empty(
        connection: sqlite3.Connection,
        incidents_path: Path,
        inventory_path: Path,
    ) -> None:
        incident_count = connection.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
        if incident_count == 0:
            incidents = json.loads(incidents_path.read_text(encoding="utf-8"))
            connection.executemany(
                """
                INSERT INTO incidents (
                    id, category, summary, status, priority, source,
                    created_at, updated_at, resolution
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        item["id"], item["category"], item["summary"], item["status"],
                        item["priority"], item["source"], item["created_at"],
                        item["updated_at"], item.get("resolution"),
                    )
                    for item in incidents
                ],
            )
        inventory_count = connection.execute(
            "SELECT COUNT(*) FROM inventory_products"
        ).fetchone()[0]
        if inventory_count == 0:
            products = json.loads(inventory_path.read_text(encoding="utf-8"))
            connection.executemany(
                """
                INSERT INTO inventory_products (
                    sku, name, category, available_quantity, reserved_quantity,
                    location, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        item["sku"], item["name"], item["category"],
                        item["available_quantity"], item["reserved_quantity"],
                        item["location"], item["updated_at"],
                    )
                    for item in products
                ],
            )

    def list_incidents(self) -> list[Incident]:
        with self._lock, sqlite3.connect(self.path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT * FROM incidents ORDER BY created_at DESC"
            ).fetchall()
        return [Incident.model_validate(dict(row)) for row in rows]

    def get_incident(self, incident_id: str) -> Incident | None:
        with self._lock, sqlite3.connect(self.path) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT * FROM incidents WHERE id = ?", (incident_id.upper(),)
            ).fetchone()
        return Incident.model_validate(dict(row)) if row else None

    def create_incident(self, request: IncidentCreate) -> Incident:
        now = datetime.now(UTC).isoformat()
        with self._lock, sqlite3.connect(self.path) as connection:
            next_number = connection.execute(
                """
                SELECT COALESCE(MAX(CAST(SUBSTR(id, 10) AS INTEGER)), 1104) + 1
                FROM incidents
                """
            ).fetchone()[0]
            incident_id = f"ASK-2026-{next_number:04d}"
            connection.execute(
                """
                INSERT INTO incidents (
                    id, category, summary, status, priority, source,
                    created_at, updated_at, resolution
                ) VALUES (?, ?, ?, 'open', ?, ?, ?, ?, NULL)
                """,
                (
                    incident_id, request.category, request.summary, request.priority,
                    request.source, now, now,
                ),
            )
        incident = self.get_incident(incident_id)
        assert incident is not None
        return incident

    def update_incident_status(
        self,
        incident_id: str,
        request: IncidentStatusUpdate,
    ) -> Incident:
        current = self.get_incident(incident_id)
        if current is None:
            raise IncidentNotFoundError(incident_id)
        allowed = _TRANSITIONS[current.status]
        if request.status not in allowed:
            raise InvalidIncidentTransitionError(
                f"Cannot transition {current.status} to {request.status}"
            )
        now = datetime.now(UTC).isoformat()
        with self._lock, sqlite3.connect(self.path) as connection:
            connection.execute(
                """
                UPDATE incidents
                SET status = ?, resolution = ?, updated_at = ?
                WHERE id = ?
                """,
                (request.status, request.resolution, now, current.id),
            )
        updated = self.get_incident(current.id)
        assert updated is not None
        return updated

    def search_inventory(self, query: str | None = None) -> list[InventoryProduct]:
        sql = "SELECT * FROM inventory_products"
        parameters: tuple[str, ...] = ()
        if query and query.strip():
            pattern = f"%{query.strip().lower()}%"
            sql += " WHERE LOWER(sku) LIKE ? OR LOWER(name) LIKE ? OR LOWER(category) LIKE ?"
            parameters = (pattern, pattern, pattern)
        sql += " ORDER BY name"
        with self._lock, sqlite3.connect(self.path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(sql, parameters).fetchall()
        return [InventoryProduct.model_validate(dict(row)) for row in rows]
