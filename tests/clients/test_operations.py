from datetime import datetime

import httpx
import pytest

from ask_summit.clients.operations import (
    OperationsClient,
    OperationsNotFound,
    OperationsResponseError,
    OperationsTimeout,
)
from ask_summit.config import Settings


def _settings() -> Settings:
    return Settings(
        operations_url="http://operations.test",
        operations_timeout_seconds=4,
    )


def test_incident_client_returns_typed_record() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/incidents/ASK-2026-1042"
        return httpx.Response(
            200,
            json={
                "id": "ASK-2026-1042",
                "category": "badge",
                "summary": "Replacement badge",
                "status": "ready_for_pickup",
                "priority": "normal",
                "source": "registration_desk",
                "created_at": "2026-10-16T13:05:00Z",
                "updated_at": "2026-10-16T13:28:00Z",
                "resolution": None,
            },
        )

    client = OperationsClient(_settings(), transport=httpx.MockTransport(handler))
    incident = client.get_incident("ASK-2026-1042")

    assert incident.status == "ready_for_pickup"
    assert isinstance(incident.updated_at, datetime)


def test_client_separates_not_found_timeout_and_invalid_response() -> None:
    not_found = OperationsClient(
        _settings(),
        transport=httpx.MockTransport(lambda _: httpx.Response(404, json={})),
    )
    with pytest.raises(OperationsNotFound):
        not_found.get_incident("ASK-2026-9999")

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    timed_out = OperationsClient(_settings(), transport=httpx.MockTransport(timeout))
    with pytest.raises(OperationsTimeout):
        timed_out.get_incident("ASK-2026-1042")

    invalid = OperationsClient(
        _settings(),
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"bad": True})),
    )
    with pytest.raises(OperationsResponseError):
        invalid.get_incident("ASK-2026-1042")
