# Sprint 3 MCP Company Tools Demo

## Teaching goal

Show why reusable operational capabilities need a protocol boundary and
authorization, then migrate the existing LangGraph tool path without changing
the RAG behavior.

Expected duration: 45-75 minutes. Keep the Sprint 2 branch available as the
before-state.

## Before class

1. Check out `sprint/03-mcp-company-tools` and run `uv sync`.
2. Copy the new MCP/Keycloak entries from `.env.example` into `.env` and choose
   local demo secrets. Do not display `.env` while presenting.
3. Confirm Docker Desktop is running and ports `8000`, `8001`, `8002`, `8080`,
   and `6333` are free.
4. Run the complete tests and style check.
5. For the external segment, open this branch in Codespaces and prepare HTTPS
   forwarded URLs before configuring MCP Playground.

## Build sequence

### 1. Revisit the Sprint 2 coupling

Show the Sprint 2 `agent/tools.py`: the agent imports a service-specific HTTP
client. Explain that this works for one application but does not publish a
discoverable capability or express client permissions.

### 2. Establish the security contract

Review `docs/mcp-security-contract.md`. Emphasize the two clients:

- The normal agent can read incidents and inventory.
- The operator demo client can also create incidents and transition status.
- No client can mutate inventory through MCP.

### 3. Build the protected MCP server

Walk through `contracts.py`, `audit.py`, `service.py`, then `server.py`. Point
out complete tool metadata, Protected Resource Metadata, bearer middleware,
per-tool scopes, structured results, and correlation identifiers.

### 4. Migrate LangGraph

Show token acquisition and discovery in `clients/mcp.py`, then the very small
`agent/tools.py`. Search the agent package for `OperationsClient`; the result
must be empty. Walk through the separate graph nodes for discovery and
invocation.

## Local run

Start infrastructure and services in separate terminals:

```powershell
docker compose up -d keycloak qdrant
uv run uvicorn ask_summit.operations.api:app --host 127.0.0.1 --port 8001
uv run uvicorn mcps.ask_summit.server:create_app --factory --host 127.0.0.1 --port 8002
uv run uvicorn ask_summit.api.main:app --host 127.0.0.1 --port 8000
```

Run the authorization matrix:

```powershell
uv run python scripts/sprint3_acceptance.py
```

Expected results:

1. Authenticated discovery and incident read pass.
2. The read-only agent is denied incident creation.
3. The operator creates an incident and transitions it to acknowledged.
4. Inventory update returns `inventory_read_only`.
5. Correlated, token-free audit records are present.

Then call `POST /agent/query` with:

```json
{
  "question": "What is the status of ASK-2026-1042?",
  "thread_id": "sprint-03-demo"
}
```

Fetch its trace. The visible node order must be classification, MCP discovery,
MCP invocation, and MCP answer. Repeat a policy-only question and show that it
uses retrieval without any MCP node.

## Failure demonstration

Temporarily set `MCP_URL` to an unused local port in a separate terminal and
repeat the incident question. The graph should return an ungrounded, explicit
discovery fallback with no invented status. Restore `MCP_URL` afterward.

## MCP Playground / Codespaces

MCP Playground cannot call localhost. In Codespaces:

1. Replace the local issuer/resource URLs with the public HTTPS forwarded URLs
   before importing a fresh Keycloak realm.
2. Make Keycloak and MCP forwarded ports public only for the demo window.
3. Confirm the MCP URL ends in `/mcp` and the issuer is the public realm URL.
4. Connect without a token and show rejection plus the Protected Resource
   Metadata challenge.
5. Connect with the agent client and show discovery/read success and write
   denial.
6. Return both ports to private and rotate/delete the demo client secrets after
   class.

Do not expose the MCP development service publicly before OAuth validation is
active.

## Verification and checkpoint

```powershell
uv sync
uv run pytest
uv run ruff check .
```

The saved local evidence is in `docs/traces/sprint-03-live-success.json` and
`docs/traces/sprint-03-live-failure.json`.
