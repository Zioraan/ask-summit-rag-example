from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, status

from ask_summit.config import get_settings
from ask_summit.operations.models import (
    Incident,
    IncidentCreate,
    IncidentStatusUpdate,
    InventoryProduct,
)
from ask_summit.operations.repository import (
    IncidentNotFoundError,
    InvalidIncidentTransitionError,
    OperationsRepository,
)


@lru_cache
def get_repository() -> OperationsRepository:
    settings = get_settings()
    return OperationsRepository(
        settings.operations_db_path,
        incidents_seed_path=settings.operations_incidents_seed_path,
        inventory_seed_path=settings.operations_inventory_seed_path,
    )


RepositoryDependency = Annotated[OperationsRepository, Depends(get_repository)]
InventoryQuery = Annotated[str | None, Query(max_length=100)]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    get_repository()
    yield


app = FastAPI(
    title="Ask Summit Operations",
    description="Fictional live incident and inventory data for the agent-tools demo.",
    version="0.2.0",
    lifespan=lifespan,
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/incidents", response_model=list[Incident])
def list_incidents(
    repository: RepositoryDependency,
) -> list[Incident]:
    return repository.list_incidents()


@app.get("/api/incidents/{incident_id}", response_model=Incident)
def get_incident(
    incident_id: str,
    repository: RepositoryDependency,
) -> Incident:
    incident = repository.get_incident(incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@app.post(
    "/api/incidents",
    response_model=Incident,
    status_code=status.HTTP_201_CREATED,
)
def create_incident(
    request: IncidentCreate,
    repository: RepositoryDependency,
) -> Incident:
    return repository.create_incident(request)


@app.patch("/api/incidents/{incident_id}/status", response_model=Incident)
def update_incident_status(
    incident_id: str,
    request: IncidentStatusUpdate,
    repository: RepositoryDependency,
) -> Incident:
    try:
        return repository.update_incident_status(incident_id, request)
    except IncidentNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Incident not found") from exc
    except InvalidIncidentTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/inventory/products", response_model=list[InventoryProduct])
def inventory_products(
    repository: RepositoryDependency,
    query: InventoryQuery = None,
) -> list[InventoryProduct]:
    return repository.search_inventory(query)
