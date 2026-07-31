import json
from pathlib import Path

from fastapi.testclient import TestClient

from ask_summit.operations.api import app, get_repository
from ask_summit.operations.repository import OperationsRepository


def _repository(tmp_path: Path) -> OperationsRepository:
    incidents = tmp_path / "incidents.json"
    incidents.write_text(
        json.dumps(
            [
                {
                    "id": "ASK-2026-1042",
                    "category": "badge",
                    "summary": "Replacement badge",
                    "status": "open",
                    "priority": "normal",
                    "source": "registration_desk",
                    "created_at": "2026-10-16T13:05:00Z",
                    "updated_at": "2026-10-16T13:05:00Z",
                    "resolution": None,
                }
            ]
        ),
        encoding="utf-8",
    )
    inventory = tmp_path / "inventory.json"
    inventory.write_text(
        json.dumps(
            [
                {
                    "sku": "TECH-LAPTOP-LOANER",
                    "name": "Workshop loaner laptop",
                    "category": "workshop",
                    "available_quantity": 2,
                    "reserved_quantity": 8,
                    "location": "Workshop Help Desk",
                    "updated_at": "2026-10-18T11:22:00Z",
                }
            ]
        ),
        encoding="utf-8",
    )
    return OperationsRepository(
        tmp_path / "operations.sqlite3",
        incidents_seed_path=incidents,
        inventory_seed_path=inventory,
    )


def test_operations_api_reads_persistent_incident_and_inventory(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    app.dependency_overrides[get_repository] = lambda: repository
    try:
        client = TestClient(app)
        incident = client.get("/api/incidents/ASK-2026-1042")
        inventory = client.get("/inventory/products", params={"query": "laptop"})
    finally:
        app.dependency_overrides.clear()

    assert incident.status_code == 200
    assert incident.json()["status"] == "open"
    assert inventory.status_code == 200
    assert inventory.json()[0]["available_quantity"] == 2


def test_operations_api_validates_incident_lifecycle(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    app.dependency_overrides[get_repository] = lambda: repository
    try:
        client = TestClient(app)
        invalid = client.patch(
            "/api/incidents/ASK-2026-1042/status",
            json={"status": "closed"},
        )
        valid = client.patch(
            "/api/incidents/ASK-2026-1042/status",
            json={"status": "acknowledged"},
        )
    finally:
        app.dependency_overrides.clear()

    assert invalid.status_code == 409
    assert valid.status_code == 200
    assert valid.json()["status"] == "acknowledged"


def test_operations_api_can_create_incident(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    app.dependency_overrides[get_repository] = lambda: repository
    try:
        response = TestClient(app).post(
            "/api/incidents",
            json={
                "category": "venue",
                "summary": "Projector needs attention",
                "priority": "high",
                "source": "speaker_support",
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    assert response.json()["id"] == "ASK-2026-1043"
    assert response.json()["status"] == "open"
