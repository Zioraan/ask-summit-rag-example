# Ask Summit Operations Service Contract

## Purpose

The Operations API is the live source of truth for facts that can change during
the conference. Ticket status and inventory quantities belong here, not in the
vector index. Its records are fictional and deterministic.

Sprint 2 runs this service locally without authentication. It binds to
`127.0.0.1:8001` in the demo and must not be exposed publicly. Sprint 3 adds an
authenticated MCP boundary without changing this domain service.

## Start the service

```powershell
uv run uvicorn ask_summit.operations.api:app --host 127.0.0.1 --port 8001
```

OpenAPI documentation is available at `http://127.0.0.1:8001/docs`.

SQLite data is created at `.runtime/operations.sqlite3`. The database is seeded
only when each table is empty, using:

- `data/operations/incidents.json`
- `data/operations/inventory.json`

Removing the ignored SQLite file resets the local demo to the committed seed.

## HTTP interface

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Service readiness |
| `GET` | `/api/incidents` | List incidents |
| `GET` | `/api/incidents/{id}` | Read one incident |
| `POST` | `/api/incidents` | Create an incident in `open` status |
| `PATCH` | `/api/incidents/{id}/status` | Apply a validated lifecycle transition |
| `GET` | `/inventory/products?query=...` | Search by SKU, name, or category |

The Sprint 2 LangGraph agent uses only the two read paths. Create and status
update exist so the service has a realistic lifecycle and so Sprint 3 can put
separate OAuth scopes around reads and writes.

## Incident lifecycle

```text
open -> acknowledged -> in_progress -> resolved -> closed
                         |       |
                         |       +-> ready_for_pickup -> resolved/closed
                         +-> waiting_for_attendee -> in_progress/resolved

open, acknowledged, in_progress, waiting_for_attendee, and ready_for_pickup
may also transition to cancelled. closed and cancelled are terminal.
```

An invalid transition returns HTTP `409`. An unknown incident returns `404`.
Inventory is deliberately read-only.

## Agent client guarantees

- `OPERATIONS_URL` defaults to `http://127.0.0.1:8001`.
- `OPERATIONS_TIMEOUT_SECONDS` defaults to exactly `4` and is constrained to
  the curriculum range of three to five seconds.
- Not found, timeout, connection, HTTP, JSON, and schema failures become safe,
  distinct outcomes.
- No credential, raw response object, or full operational payload is written to
  the public trace.
- The client exposes no create, update, or delete method to the agent.
