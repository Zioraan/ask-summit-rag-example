from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock

import pytest
from mcpauth.exceptions import MCPAuthBearerAuthException
from mcpauth.types import AuthInfo

from ask_summit.clients.operations import OperationsClient
from ask_summit.operations.models import Incident, InventoryProduct
from mcps.ask_summit.audit import MCPAuditStore
from mcps.ask_summit.service import AskSummitMCPToolService


def _auth(*scopes: str) -> AuthInfo:
    return AuthInfo(
        token="not-recorded",
        issuer="https://issuer.test",
        client_id="test-client",
        scopes=list(scopes),
        subject="service-account-test-client",
        audience="http://testserver/mcp",
        claims={"azp": "test-client"},
    )


def _incident(status: str = "open") -> Incident:
    return Incident(
        id="ASK-2026-1042",
        category="badge",
        summary="Replacement badge",
        status=status,
        priority="normal",
        source="registration_desk",
        created_at=datetime(2026, 10, 16, 13, 5, tzinfo=UTC),
        updated_at=datetime(2026, 10, 16, 13, 28, tzinfo=UTC),
    )


def _service(
    tmp_path: Path,
    auth_info: AuthInfo,
) -> tuple[AskSummitMCPToolService, Mock, MCPAuditStore]:
    operations = Mock(spec=OperationsClient)
    audit = MCPAuditStore(tmp_path / "audit.sqlite3")
    service = AskSummitMCPToolService(
        auth_info=lambda: auth_info,
        operations_client=operations,
        audit_store=audit,
    )
    return service, operations, audit


def test_read_scope_can_query_incident_and_is_audited(tmp_path: Path) -> None:
    service, operations, audit = _service(tmp_path, _auth("incidents:read"))
    operations.get_incident.return_value = _incident("ready_for_pickup")

    result = service.get_incident_status("ASK-2026-1042", "corr-read")

    assert result.ok is True
    assert result.incident is not None
    assert result.incident.status == "ready_for_pickup"
    event = audit.list_events()[0]
    assert event.client_identity == "test-client"
    assert event.authorization_outcome == "allowed"
    assert event.result_category == "success"
    assert event.correlation_id == "corr-read"


def test_missing_write_scope_is_rejected_and_audited(tmp_path: Path) -> None:
    service, operations, audit = _service(tmp_path, _auth("incidents:read"))

    with pytest.raises(MCPAuthBearerAuthException):
        service.create_incident("venue", "Projector needs attention")

    operations.create_incident.assert_not_called()
    event = audit.list_events()[0]
    assert event.authorization_outcome == "denied"
    assert event.result_category == "insufficient_scope"


def test_operator_can_create_and_transition_incident(tmp_path: Path) -> None:
    service, operations, audit = _service(
        tmp_path,
        _auth("incidents:create", "incidents:update-status"),
    )
    operations.create_incident.return_value = _incident("open")
    operations.transition_incident_status.return_value = _incident("acknowledged")

    created = service.create_incident(
        "venue",
        "Projector needs attention",
        correlation_id="corr-create",
    )
    transitioned = service.transition_incident_status(
        "ASK-2026-1042",
        "acknowledged",
        correlation_id="corr-update",
    )

    assert created.ok is True
    assert transitioned.incident is not None
    assert transitioned.incident.status == "acknowledged"
    assert [event.result_category for event in audit.list_events()] == [
        "success",
        "success",
    ]


def test_inventory_update_attempt_is_explicitly_rejected(tmp_path: Path) -> None:
    service, operations, audit = _service(tmp_path, _auth("inventory:read"))

    result = service.inventory_access("update", "laptop", "corr-inventory-write")

    assert result.ok is False
    assert result.error is not None
    assert result.error.code == "inventory_read_only"
    operations.search_inventory.assert_not_called()
    assert audit.list_events()[0].result_category == "inventory_read_only"


def test_inventory_query_returns_typed_products(tmp_path: Path) -> None:
    service, operations, _ = _service(tmp_path, _auth("inventory:read"))
    operations.search_inventory.return_value = [
        InventoryProduct(
            sku="TECH-LAPTOP-LOANER",
            name="Workshop loaner laptop",
            category="workshop",
            available_quantity=2,
            reserved_quantity=8,
            location="Workshop Help Desk",
            updated_at=datetime(2026, 10, 18, 11, 22, tzinfo=UTC),
        )
    ]

    result = service.inventory_access("query", "laptop")

    assert result.ok is True
    assert result.products[0].available_quantity == 2
