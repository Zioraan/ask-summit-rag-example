# Sprint 3 MCP Security Contract

## Protected resource

- Resource URL: `MCP_RESOURCE_URL` (local default
  `http://127.0.0.1:8002/mcp`)
- Issuer: `MCP_AUTH_ISSUER` (local Keycloak realm)
- Transport: MCP Streamable HTTP
- Metadata: `/.well-known/oauth-protected-resource/mcp`
- Authentication: bearer JWT validated for issuer, signing key, and resource
  audience by MCP Auth

The `/health` route and Protected Resource Metadata are public. MCP discovery
and invocation require a valid bearer token.

## Clients and least privilege

| Client | Scopes | Intended use |
|---|---|---|
| `ask-summit-agent` | `incidents:read inventory:read` | LangGraph runtime |
| `ask-summit-operator` | both read scopes plus `incidents:create incidents:update-status` | instructor mutation demo |

Inventory has no write scope. `inventory_access(action="update", ...)` exists
only to demonstrate an explicit, controlled `inventory_read_only` rejection.

## Tool permissions

| Tool | Required scope | Side effect |
|---|---|---|
| `get_incident_status` | `incidents:read` | none |
| `create_incident` | `incidents:create` | creates one open incident |
| `transition_incident_status` | `incidents:update-status` | validated status transition only |
| `inventory_access` | `inventory:read` | none; update action rejected |

## Secret handling

Client secrets belong in `.env` or the host secret store and must never be
committed. Access tokens are cached only in memory, never placed in graph state,
traces, public API responses, or audit rows. Demo commands and the acceptance
script print results and tool names, not credentials or token payloads.

## Audit contract

Every authorized tool result and every tool-level scope denial records:

- UTC timestamp
- OAuth client identity
- tool name
- authorization outcome
- safe result category
- correlation identifier

Audit records intentionally omit bearer tokens and request payloads. The local
file is `.runtime/mcp-audit.sqlite3` and is not committed.

Keycloak runs in development mode for the classroom only. Production use would
require HTTPS, persistent production storage, managed secrets, issuer-specific
hardening, and a non-development Keycloak deployment.
