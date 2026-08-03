# Ask Summit RAG — Progress

## Completed

### Phase 0 — Preflight
- Credential-safe `scripts/preflight.py`; Docker/Qdrant; online probes (1024-dim embed)
- Bootstrapped `memory-bank/`, `insights.md`, `progress.md`, `project-structure.md`

### Phase 1 — Load and chunk
- `load_documents` / `chunk_documents` for 12 Markdown sources → 23 semantic chunks

### Phase 2 — 4Geeks HTTP client
- `embed_text` / `generate_chat` via `httpx` with validation and 429 retries
- Process-layer `embed()` delegates to the client

### Phase 3 — Clear-and-reload indexing
- `get_qdrant_client` + idempotent `setup()` (23 points verified twice)

### Phase 4 — Retrieval
- `retrieve()` with score filter, `RetrievedChunk` mapping, priority/recency ordering

### Phase 5 — Generation
- Grounded prompts; `generate_answer`; abstention on empty context; `query` orchestration

### Phase 6 — API and CLI
- `/ask` error mapping; CLI `index` / `ask` / `evaluate`; API unit tests

### Phase 7 — Evaluation and runbooks
- Evaluation regression tests; `RETRIEVAL_MIN_SCORE=0.35` (100% expected-source hit on answerable set)
- `.devcontainer` for Codespaces; README local + Codespaces runbooks
- Updated `docs/rag-design.md` threshold notes

### Phase 8 — Next.js chat UI
- `frontend/` App Router chat with session-only history, suggestions, citations, light/dark
- Next.js `/api/ask` proxy to FastAPI; optional retrieval drawer when `RAG_DEBUG=true`
- `npm run build` passes

### Fix — Off-topic anchoring
- Raw search first; summit prefix only for conference-like questions after an empty raw result
- Abstention text with context now returns `grounded=false`

### Saga Sprint 1 — LangGraph agent base
- Typed minimal state and single-responsibility receive/retrieve/generate/abstain nodes
- Conditional routes for invalid input, context generation, and no-context abstention
- Compiled graph with persistent SQLite checkpoints and strict JSON-safe state
- Queryable safe SQLite traces through `GET /agent/traces/{run_id}`
- `POST /agent/query` coexists with the original `/ask` endpoint
- Agent, checkpoint, routing, trace, and API regression coverage
- Live acceptance: 12 documents / 23 Qdrant points, grounded Auditorium B answer,
  correct day-of citation, and persisted receive/retrieve/generate trace

### Saga Sprint 2 — LangGraph agent tools
- Separate FastAPI Operations service backed by SQLite and deterministic fictional seeds
- Incident list/read/create/status endpoints with validated lifecycle transitions
- Read-only inventory search with stable SKUs and observable quantities
- Typed direct HTTP client with a constrained four-second timeout and safe failure categories
- Automatic RAG, incident, inventory, and combined source routing in LangGraph
- Operational answers cite exact records; failures never invent status or quantity
- Routing, service, client, fallback, trace, and inherited regression coverage
- Live acceptance: incident and inventory reads, combined three-citation answer,
  visible RAG-before-tool order, and controlled unavailable-service fallback

### Saga Sprint 3 - MCP company tools
- Independent FastMCP Streamable HTTP server under `mcps/`
- Local Keycloak OIDC realm with separate least-privilege agent and operator clients
- MCP Auth JWT/resource validation and Protected Resource Metadata
- Four schema-described tools for incident read/create/status transition and inventory access
- Explicit scope enforcement, read-only inventory rejection, and token-free SQLite audit trail
- LangGraph migrated to authenticated MCP discovery/invocation with no direct Operations import
- Real local JWT acceptance: read success, write denial, operator mutation, inventory rejection
- Saved successful and controlled-failure graph traces; inherited tests remain green

### Saga Sprint 4 - Agent harness
- Layered structural, content, scope, sensitive-data, harmful, and injection controls
- Secure system/user/evidence separation and instruction-like external-text removal
- Brief harmless general answers with mandatory Ask Summit redirection
- Typed output validation with credential and internal-instruction leakage blocking
- Token- and prompt-free SQLite guardrail audit with aggregate API summary
- Live security block, personal-use block, general redirect, and MCP regression acceptance
- Four injection variants plus inherited RAG, Operations, MCP, and graph coverage

### Saga Sprint 5 - Agentic engineering
- Explicit SQLite memory interface separate from prompts, checkpoints, and Qdrant
- Controlled proposals for response style, session level, and time format only
- One pending proposal per opaque profile with approve/reject/edit/ambiguous decisions
- Harness-before-memory ordering; blocked and redirected turns cannot create memory
- Ambiguity rejects by default, while combined approval plus new question continues normally
- Prompt-free proposal audit, 90-day TTL, deduplication, and 20-entry active bound
- Approved future-use, rejected unchanged-state, poisoning, expiration, and regression coverage

## Architecture snapshot

Ingestion (`process`) prepares and indexes chunks. Query path (`pipeline`) retrieves
application models and generates cited answers. API/CLI/Next.js UI only adapt I/O.
Clients own HTTP and Qdrant construction.

On Sprint 1, `agent/` owns graph orchestration only. Its nodes reuse the pipeline's
`retrieve` and `generate_answer` functions; checkpointing and trace storage remain
outside the RAG implementation.

On Sprint 2, `operations/` owns mutable incident and inventory data. The graph
reaches it through narrow read-only functions in `agent/tools.py` and an explicit
HTTP client; operational data remains outside the vector index.

On Sprint 3, the agent reaches Operations only through the authenticated MCP
server. Keycloak issues scoped tokens; MCP Auth validates them; MCP tools enforce
least privilege and write token-free audit summaries.

On Sprint 4, the harness surrounds the graph: input controls run before source
routing, external evidence is isolated, output validation runs after every
answer path, and only aggregate guardrail outcomes are exposed.

On Sprint 5, `agent/service.py` coordinates a narrow memory interface around the
already-protected graph. Qdrant remains the authoritative conference store;
SQLite retains only explicitly approved, controlled preference values.
