from typing import Any

import httpx
from pydantic import ValidationError

from ask_summit.config import Settings, get_settings
from ask_summit.operations.models import (
    Incident,
    IncidentCreate,
    IncidentStatusUpdate,
    InventoryProduct,
)


class OperationsError(RuntimeError):
    """Base class for safe failures from the Operations API."""


class OperationsNotFound(OperationsError):
    pass


class OperationsTimeout(OperationsError):
    pass


class OperationsUnavailable(OperationsError):
    pass


class OperationsResponseError(OperationsError):
    pass


class OperationsConflict(OperationsError):
    pass


class OperationsClient:
    """Typed Operations API client used only behind the MCP server in Sprint 3."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._transport = transport

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
    ) -> Any:
        try:
            with httpx.Client(
                base_url=self.settings.operations_url,
                timeout=self.settings.operations_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = client.request(method, path, params=params, json=json)
        except httpx.TimeoutException as exc:
            raise OperationsTimeout("Operations request timed out") from exc
        except httpx.RequestError as exc:
            raise OperationsUnavailable("Operations service is unavailable") from exc

        if response.status_code == 404:
            raise OperationsNotFound("Operational record was not found")
        if response.status_code == 409:
            raise OperationsConflict("The incident status transition is not allowed")
        if response.status_code == 422:
            raise OperationsResponseError("Operations request failed validation")
        if response.status_code >= 400:
            raise OperationsResponseError(
                f"Operations service returned HTTP {response.status_code}"
            )
        try:
            return response.json()
        except ValueError as exc:
            raise OperationsResponseError("Operations service returned invalid JSON") from exc

    def _get(self, path: str, *, params: dict[str, str] | None = None) -> Any:
        return self._request("GET", path, params=params)

    def get_incident(self, incident_id: str) -> Incident:
        try:
            return Incident.model_validate(self._get(f"/api/incidents/{incident_id}"))
        except ValidationError as exc:
            raise OperationsResponseError("Incident response failed validation") from exc

    def search_inventory(self, query: str) -> list[InventoryProduct]:
        try:
            payload = self._get("/inventory/products", params={"query": query})
            return [InventoryProduct.model_validate(item) for item in payload]
        except (ValidationError, TypeError) as exc:
            raise OperationsResponseError("Inventory response failed validation") from exc

    def create_incident(self, request: IncidentCreate) -> Incident:
        try:
            payload = self._request(
                "POST",
                "/api/incidents",
                json=request.model_dump(mode="json"),
            )
            return Incident.model_validate(payload)
        except ValidationError as exc:
            raise OperationsResponseError("Incident response failed validation") from exc

    def transition_incident_status(
        self,
        incident_id: str,
        request: IncidentStatusUpdate,
    ) -> Incident:
        try:
            payload = self._request(
                "PATCH",
                f"/api/incidents/{incident_id}/status",
                json=request.model_dump(mode="json"),
            )
            return Incident.model_validate(payload)
        except ValidationError as exc:
            raise OperationsResponseError("Incident response failed validation") from exc
