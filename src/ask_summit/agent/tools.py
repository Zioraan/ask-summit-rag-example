from typing import Any

from ask_summit.clients.operations import OperationsClient


def get_incident_status(
    incident_id: str,
    *,
    client: OperationsClient | None = None,
) -> dict[str, Any]:
    """Read one incident from the live operations source of truth."""
    incident = (client or OperationsClient()).get_incident(incident_id)
    return {"kind": "incident", "data": incident.model_dump(mode="json")}


def search_inventory(
    product_query: str,
    *,
    client: OperationsClient | None = None,
) -> dict[str, Any]:
    """Read matching product quantities from the live operations source of truth."""
    products = (client or OperationsClient()).search_inventory(product_query)
    return {
        "kind": "inventory",
        "query": product_query,
        "data": [product.model_dump(mode="json") for product in products],
    }
