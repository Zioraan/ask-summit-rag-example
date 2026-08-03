# Ask Summit RAG — Implementation Insights

Teaching notes captured as each live-build phase lands. Each section answers:
what shipped, where to find it, and what to notice when reading the code.

## Phase 0 — Preflight and Architecture

### What was implemented
Added a credential-safe preflight script that confirms settings, Docker, Qdrant,
and both 4Geeks model probes (embedding dimension 1024 and nonempty generation)
without printing secrets. Bootstrapped teaching docs and memory-bank tracking.

### Where to find it
- `scripts/preflight.py` — `main` / check helpers: offline and `--online` probes
- `memory-bank/documentation/ask-summit-rag-build.plan.md` — live-build plan copy
- `insights.md` / `progress.md` / `project-structure.md` — teaching and structure notes
- `docker-compose.yml` — local Qdrant `v1.18.2` service

### What to look for
- Secrets are validated by presence only; headers, keys, and full vectors never print
- Offline checks (Docker/Qdrant) run without `--online`; provider probes stay explicit
- Embedding size is verified live as 1024 before any indexing code trusts that number

## Phase 1 — Load and Chunk Documents

### What was implemented
Parsed all twelve knowledge-base Markdown files into `SourceDocument` objects and
split them into heading-aware semantic chunks that keep schedule rows, ticket
exceptions, and workshop requirement lists intact with full source metadata.

### Where to find it
- `src/ask_summit/process/rag.py` — `load_documents` / `chunk_documents`: corpus parsing and chunking
- `src/ask_summit/models.py` — `SourceDocument` / `Chunk`: application payload shapes
- `tests/process/test_rag.py` — load count, metadata, and intact-block checks
- `data/knowledge-base/` — sole authoritative conference facts

### What to look for
- Front matter drives `priority`, `version`, and `effective_date` used later for conflicts
- Chunk text includes a short parent heading path so evidence stands alone
- Heading splits never cut table rows or multi-line policy exceptions in half
- Dry-run output is document/chunk counts only—never embeddings

## Phase 2 — Explicit 4Geeks HTTP Client

### What was implemented
Implemented a thin `httpx` client for separate embedding and chat endpoints that
share one API key, validate responses strictly, and power process-layer `embed()`
with verified 1024-dimensional vectors.

### Where to find it
- `src/ask_summit/clients/four_geeks.py` — `embed_text` / `generate_chat`: HTTP + validation
- `src/ask_summit/process/rag.py` — `embed`: delegates to the client with settings
- `tests/clients/test_four_geeks.py` — MockTransport parse and dimension checks
- `docs/decisions/0002-explicit-http-clients.md` — provider-client boundary ADR

### What to look for
- Shared key, separate URLs/models; no logging of headers, keys, or full vectors
- Empty embed input is rejected before any HTTP call
- Wrong vector size or empty chat content become clear `ProviderError`s
- Client stays free of chunking, retrieval, prompting, and Qdrant logic

## Phase 3 — Safe Clear-and-Reload Indexing

### What was implemented
Built Qdrant client construction and an idempotent `setup()` that embeds and
validates every chunk before deleting the collection, then recreates
`ask-summit-2026` with cosine distance and verifies the stored point count.

### Where to find it
- `src/ask_summit/clients/qdrant.py` — `get_qdrant_client`: client construction only
- `src/ask_summit/process/rag.py` — `setup`: prepare-then-replace indexing
- `tests/process/test_rag.py` — `test_setup_leaves_collection_untouched_when_embedding_fails`
- `docs/decisions/0001-clear-and-reload-indexing.md` — indexing contract ADR

### What to look for
- Old collection is deleted only after all vectors validate as 1024 finite values
- Payloads carry `source_document`, `section`, `text`, and precedence metadata
- Failed preparation leaves the previous collection untouched
- Transient HTTP 429/5xx retries live in the HTTP client, not in RAG orchestration

## Phase 4 — Retrieval

### What was implemented
Implemented `retrieve()` to embed the question, search Qdrant for candidate
chunks, drop hits below `min_score`, map SDK results into `RetrievedChunk`
models, and order conflicts by priority, recency, version, then score.

### Where to find it
- `src/ask_summit/pipeline/rag.py` — `retrieve`: search, filter, conflict ordering
- `tests/pipeline/test_rag.py` — low-score filtering and day-of precedence tests
- `src/ask_summit/models.py` — `RetrievedChunk`: public retrieval model (not Qdrant SDK)

### What to look for
- `k` caps context size; `min_score` can yield zero results when nothing is relevant
- Extra candidates (`k * 2`) allow higher-priority/fresher evidence to outrank raw score
- Raw Qdrant points never leave the pipeline boundary
- Live room-change query prefers `11-day-of-updates.md`; childcare can return empty context

## Phase 5 — Prompting and Generation

### What was implemented
Built grounded chat messages that mark retrieved text as untrusted evidence, then
implemented `generate_answer()` so `query()` always retrieves first and generates
a cited answer—or abstains when context is empty.

### Where to find it
- `src/ask_summit/prompts.py` — `build_grounded_messages`: provider-ready prompt contract
- `src/ask_summit/pipeline/rag.py` — `generate_answer` / `query`: grounded generation + orchestration
- `tests/pipeline/test_rag.py` — abstention and citation-generation coverage

### What to look for
- Retrieval selects evidence; generation turns it into an answer—raw hits are never the API response
- Empty context abstains locally without calling the chat model
- Prompt requires `[Document title — Section]` citations and day-of precedence
- Live room-change answer names Auditorium B; childcare returns `grounded=false`

## Phase 6 — API and CLI

### What was implemented
Finished `POST /ask` error mapping so blank questions, provider failures, and
store failures are distinguishable, and added CLI adapters for `index`, `ask`,
and `evaluate` that call existing RAG functions without duplicating logic.

### Where to find it
- `src/ask_summit/api/main.py` — `/health` / `/ask`: HTTP adaptation and error mapping
- `src/ask_summit/cli.py` — `index` / `ask` / `evaluate`: command-line adaptation
- `tests/api/test_main.py` — blank question, typed response, and provider-error coverage

### What to look for
- API and CLI never embed retrieval or prompting logic themselves
- Provider errors return 502; blank questions return 422; abstentions remain 200 with `grounded=false`
- Responses are `AskResponse` models—never raw Qdrant objects or embeddings
- CLI `ask` prints the answer, citations, and grounded flag only

## Phase 7 — Evaluation and Runbooks

### What was implemented
Added offline evaluation regression tests, tuned `RETRIEVAL_MIN_SCORE` to `0.35`
from measured hit rates, shipped a Codespaces `.devcontainer`, and rewrote the
README with local and Codespaces run steps.

### Where to find it
- `tests/evaluation/test_questions.py` — corpus, abstention, and freshness regression checks
- `data/evaluation/questions.json` — prepared demo/eval questions
- `docs/rag-design.md` — recorded threshold tuning evidence
- `.devcontainer/devcontainer.json` — Python 3.12 + uv + Docker-in-Docker
- `README.md` — local and GitHub Codespaces runbooks

### What to look for
- Unit/eval tests mock providers and Qdrant so CI does not need live services
- Threshold is an evaluated parameter: `0.55` was too strict for some grounded questions
- Codespaces uses the same Compose + preflight + index + API flow as local
- `insights.md` / `progress.md` / `project-structure.md` capture the finished teaching path

## Phase 8 — Next.js Chat UI

### What was implemented
Added a Next.js App Router chat UI with in-memory history, suggested questions,
citations, light/dark themes, and a proxy to FastAPI. When `RAG_DEBUG=true`,
`query()` attaches a safe retrieval payload for the development drawer.

### Where to find it
- `frontend/` — Next.js React TypeScript chat app
- `frontend/app/api/ask/route.ts` — proxy to `ASK_SUMMIT_API_URL`
- `frontend/components/ChatApp.tsx` — session history and submit flow
- `src/ask_summit/models.py` — `RetrievalHit` optional debug fields
- `src/ask_summit/pipeline/rag.py` — `query` attaches retrieval only when debug is on

### What to look for
- History uses React state only—reload clears the thread
- Browser never calls FastAPI directly; the Route Handler keeps CORS simple
- Retrieval drawer appears only when the API includes `retrieval`
- UI stays an adapter; RAG logic remains in Python

## Fix — Off-topic retrieval from query anchoring

### What was implemented
Stopped unconditionally prefixing every question with `Ask Summit 2026 conference:`.
Retrieval now searches the raw question first; anchoring is only a fallback when
that returns nothing and the question looks conference-related. Model abstentions
despite context are marked `grounded=false`.

### Where to find it
- `src/ask_summit/pipeline/rag.py` — `_looks_conference_related` / `retrieve` fallback / abstention grounding
- `tests/pipeline/test_rag.py` — off-topic vs vague-event anchor tests
- `docs/rag-design.md` — threshold and anchoring notes

### What to look for
- “What color are elephants?” never gets the summit prefix and returns empty context
- “What is this event about?” still gets the anchored fallback after a raw miss
- Specific conference questions keep working on the first (raw) search

## Saga Sprint 1 — LangGraph Agent Base

### What was implemented
Migrated the existing RAG orchestration into a compiled LangGraph graph with
minimal typed state, explicit conditional routes, persistent SQLite
checkpoints, and a separate queryable trace index containing safe summaries.

### Where to find it
- `src/ask_summit/agent/state.py` — minimal JSON-safe graph state
- `src/ask_summit/agent/nodes.py` — receive, retrieve, generate, abstain, validation nodes
- `src/ask_summit/agent/routing.py` — explicit conditional-edge decisions
- `src/ask_summit/agent/graph.py` — graph construction, compilation, SQLite saver
- `src/ask_summit/agent/service.py` — invocation and streamed trace capture
- `src/ask_summit/agent/tracing.py` — queryable safe SQLite trace index
- `src/ask_summit/api/main.py` — `/agent/query` and `/agent/traces/{run_id}` adapters
- `tests/agent/test_graph.py` — routing, grounding, checkpoints, and trace evaluations

### What to look for
- The retrieval node calls `retrieve()` and the generation node calls
  `generate_answer(question, context)`; no node hides the monolithic `query()`
- No-context requests route around the generation node and use the existing
  deterministic abstention behavior
- SQLite checkpoints persist graph state by `thread_id`; traces are queried by
  `run_id`
- Trace summaries omit full retrieved text, prompts, embeddings, and credentials
- FastAPI compiles the graph at startup so structural errors fail early
- The original RAG endpoint and all inherited tests remain acceptance gates

## Saga Sprint 2 — LangGraph Agent Tools

### What was implemented
Added a separate SQLite-backed Operations FastAPI service, typed direct HTTP
clients, two narrow read-only tools, and deterministic automatic routing among
RAG, incident, inventory, and combined paths.

### Where to find it
- `data/operations/` — deterministic fictional incident and inventory seeds
- `src/ask_summit/operations/` — domain models, persistence, lifecycle, and API
- `src/ask_summit/clients/operations.py` — typed four-second HTTP boundary
- `src/ask_summit/agent/tools.py` — single-responsibility read tools
- `src/ask_summit/agent/nodes.py` — classifier, lookup, composition, and fallback nodes
- `data/evaluation/agent-routing.json` — prepared examples for four source routes
- `docs/langgraph-tools-demo-script.md` — instructor build and failure sequence

### What to look for
- Mutable operational facts stay out of Qdrant and are read at request time
- The graph picks the source from the question; callers do not pass a source flag
- Incident and inventory answers cite the exact Operations record
- Not found, timeout, connection, and invalid responses are distinct safe states
- The agent client exposes no create or update methods even though the domain API
  supports them for the next authenticated MCP sprint
- Combined requests run RAG before the tool, making source order visible in traces

## Saga Sprint 3 - MCP Company Tools

### What was implemented
Published Operations capabilities through an OAuth-protected Streamable HTTP MCP
server and migrated LangGraph from direct HTTP tools to authenticated discovery
and invocation through the LangChain MCP adapter.

### Where to find it
- `mcps/ask_summit/` - MCP contracts, audit store, scoped service, and server
- `infra/keycloak/ask-summit-realm.json` - local OIDC realm and client scopes
- `src/ask_summit/clients/mcp.py` - token cache, discovery, invocation, result normalization
- `src/ask_summit/agent/` - explicit MCP discovery and invocation graph nodes
- `scripts/sprint3_acceptance.py` - real local authorization matrix
- `docs/mcp-demo-script.md` - instructor sequence and remote Playground handoff

### What to look for
- Unauthenticated discovery is rejected before MCP tools are listed
- Tool metadata publishes schemas, side effects, errors, and required scopes
- Agent and operator clients demonstrate least privilege with the same MCP server
- Inventory update is explicitly rejected instead of merely lacking a write tool
- Audit rows include identity, outcome, category, and correlation ID but no token
- The graph trace distinguishes MCP discovery from invocation and from RAG retrieval
- A regression test forbids a direct Operations client dependency in the agent package

## Saga Sprint 4 - Agent Harness

### What was implemented
Added independent structural, content, security, evidence, and output controls
around the existing LangGraph agent, plus safe SQLite observability for every
block and redirect.

### Where to find it
- `src/ask_summit/harness/` - decisions, policy, evidence sanitizer, output validation, audit
- `src/ask_summit/agent/` - explicit pre-route guardrail and post-answer validation nodes
- `src/ask_summit/prompts.py` - system/user authority separation and evidence boundaries
- `tests/harness/` - abuse, isolation, leakage, and observability evaluations
- `docs/agent-harness-evidence.md` - required cases and live acceptance

### What to look for
- Injection and personal-use requests never reach retrieval or MCP discovery
- Harmless general questions get a brief answer and a mandatory Ask Summit redirect
- Legitimate RAG and MCP requests preserve their previous behavior
- External instruction-like lines are removed without discarding ordinary facts
- Output leakage is replaced with a safe answer and separately audited
- The summary endpoint contains counts, not prompts or sensitive content

## Saga Sprint 5 - Agentic Engineering

### What was implemented
Added explicit, consent-based persistent memory without adding another agent or
putting raw history into prompts. The agent proposes at most one controlled
preference, waits for a classified decision, and consolidates only approval or
a safe allowlisted edit.

### Where to find it
- `src/ask_summit/memory/policy.py` - memorable allowlist, poisoning filters, decision classifier
- `src/ask_summit/memory/store.py` - proposal audit, active entries, TTL, deduplication, bounds
- `src/ask_summit/memory/coordinator.py` - prepare/finish turn consent lifecycle
- `src/ask_summit/agent/service.py` - harness-first integration around the existing graph
- `tests/memory/` and `tests/agent/test_memory_flow.py` - lifecycle and security evidence
- `docs/agent-memory-evidence.md` - instructor acceptance flow

### What to look for
- A proposal and an active memory are different database states
- No substring search for `yes`; decisions use anchored, explicit patterns
- Blocked input cannot decide a proposal, while ambiguity rejects by default
- Only normalized enum-like values are stored, not the raw user turn
- Opaque profile IDs avoid pretending the unauthenticated demo has real identity
- Qdrant facts, MCP records, and user preferences remain separate data classes
