# Sprint 3 MCP Design

## Purpose

Sprint 3 converts the Sprint 2 Operations capabilities into reusable,
authenticated MCP tools. The LangGraph agent is now an MCP client and has no
direct dependency on the Operations HTTP client.

## Runtime architecture

```text
LangGraph agent
  -> OAuth client-credentials token from Keycloak (8080)
  -> authenticated MCP discovery/invocation (8002/mcp)
  -> scoped MCP tool service
  -> Operations HTTP client (8001)
  -> Operations SQLite source of truth
```

Stable conference knowledge still follows the original RAG path through
Qdrant. Operational records are never embedded or indexed.

## Compatibility decision

The MCP Python SDK v2 is current, but the current MCP Auth Python example uses
the v1 FastMCP interface. This teaching branch therefore pins `mcp>=1.29,<2`
with `mcpauth==0.2.0b1` and `langchain-mcp-adapters>=0.3,<1`. Upgrade these as a
single tested unit; do not independently cross the SDK major-version boundary.

## Components

- `mcps/ask_summit/server.py` registers the Streamable HTTP tools and mounts
  Protected Resource Metadata plus JWT bearer middleware.
- `mcps/ask_summit/service.py` enforces scopes, calls Operations, normalizes
  failures, and records audits.
- `mcps/ask_summit/audit.py` persists token-free invocation summaries.
- `src/ask_summit/clients/mcp.py` obtains and caches client-credentials tokens,
  discovers LangChain tools, and normalizes MCP content blocks.
- `src/ask_summit/agent/tools.py` is the only agent-facing company-tool
  boundary. It discovers and invokes MCP tools; it never imports Operations.
- `infra/keycloak/ask-summit-realm.json` defines the local demo realm, scopes,
  audience mapper, and two service clients.

## Visible graph path

```text
classify_request
  -> discover_mcp_tools
  -> invoke_mcp_tool
  -> answer_from_mcp | compose_combined_answer | mcp_fallback
```

RAG-only questions never enter MCP discovery. Combined questions retrieve
stable knowledge first, then discover/invoke MCP, preserving the source order
introduced in Sprint 2.

## Error and timeout contract

OAuth authentication, insufficient scope, discovery, invocation, timeout,
unavailable dependency, validation, not-found, invalid transition, and
read-only inventory errors remain distinguishable. Public answers are safe and
never fabricate an operational fact. Both token requests and Streamable HTTP
sessions use the configured bounded MCP timeout.

## Verification

The automated suite covers server metadata, unauthenticated rejection, scope
enforcement, typed tool results, inventory write rejection, audit records,
adapter normalization, graph routes, and the no-direct-Operations boundary.
Use `scripts/sprint3_acceptance.py` for the real local JWT flow.
