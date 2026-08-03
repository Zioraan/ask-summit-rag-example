# Ask Summit Agent Saga — Specifications

## 1. Objective

Deliver five cumulative learning sprints on top of the completed Ask Summit
RAG product while preserving `main` as the original product. Each sprint must
be independently runnable and must inherit all verified behavior from its
parent branch.

## 2. Branch Contract

| Sprint | Branch | Required parent | Primary outcome |
|---|---|---|---|
| Baseline | `main` | `starter` history | Completed RAG product |
| Optimization | `fix/rag-optimization` | `main` | Safer off-topic retrieval and abstention |
| Sprint 1 | `sprint/01-langgraph-agent-base` | `fix/rag-optimization` | Compiled, checkpointed, traceable RAG graph |
| Sprint 2 | `sprint/02-langgraph-agent-tools` | completed Sprint 1 | Automatic routing to live operational tools |
| Sprint 3 | `sprint/03-mcp-company-tools` | completed Sprint 2 | OAuth-protected MCP server and MCP-based agent tools |
| Sprint 4 | `sprint/04-agent-harness` | completed Sprint 3 | Layered guardrails and observable abuse handling |
| Sprint 5 | `sprint/05-agentic-engineering` | completed Sprint 4 | Consent-based, auditable, bounded memory |

The sprint branches are a chronological learning chain. They must not be
squashed into, rebased onto, or merged into `main` as part of this saga.

Before creating a child branch, the parent branch must have:

- A clean working tree.
- Passing tests and lint.
- A documented demo path.
- A final sprint commit, and preferably a completion tag.

## 3. Baseline Compatibility Contract

Every sprint must preserve:

- `setup()`, `embed()`, `retrieve()`, `generate_answer()`, and `query()`.
- The original `POST /ask` endpoint unless a sprint explicitly documents its
  deprecation; adding `POST /agent/query` does not require removing `/ask`.
- Qdrant collection compatibility and 1024-dimensional embeddings.
- Citation, conflict-resolution, grounding, and abstention behavior.
- Unit tests that run without live model or vector-store dependencies.
- The optimized raw-query-first behavior from `fix/rag-optimization`.

## 4. Sprint 1 — LangGraph Agent Base

### 4.1 Dependencies and placement

- Add LangGraph using `uv add langgraph`.
- Place graph state, nodes, routing, compilation, and graph invocation in a
  dedicated agent module under `src/ask_summit/agent/`.
- Keep existing RAG behavior in `process/` and `pipeline/`; do not duplicate it
  inside the agent package.

### 4.2 State

Define a typed minimal state containing only values required by graph nodes,
such as:

- User question
- Retrieved chunks
- Final answer
- Selected route or status
- Safe error information

Do not include complete frontend chat history without a documented need. Do not
store credentials, authorization headers, embeddings, hidden prompts, or raw
SDK objects in graph state or checkpoints.

### 4.3 Nodes and routing

At minimum, implement single-responsibility nodes for:

1. Receiving and validating the question.
2. Calling the existing `retrieve()` function.
3. Calling `generate_answer(question, retrieved_context)`.
4. Producing a safe abstention or validation error.

Edges must be driven by explicit state conditions. Required routes include:

- Blank/invalid question -> safe error or `END` without retrieval.
- Relevant context -> answer generation.
- No context above the score threshold -> honest abstention without forcing
  model generation over empty evidence.

The retrieval and generation nodes must remain separate. A node must not call
the existing monolithic `query()` unless that call accepts already-retrieved
context and skips retrieval.

### 4.4 Compilation, checkpointing, and tracing

- Compile the graph once before request execution.
- Fail clearly during startup when the graph is structurally invalid.
- Configure checkpointing for meaningful state transitions.
- Give each run a stable thread/run identifier.
- Produce a queryable structured trace containing node order, route decisions,
  timings, outcomes, and safe summaries of outputs.
- Never log complete retrieved documents or sensitive configuration merely to
  satisfy tracing requirements.

### 4.5 API and evaluation

- Add `POST /agent/query` as a thin adapter over the compiled graph.
- Return clear client, provider, retrieval, and graph errors without stack
  traces.
- Add at least three agent evaluations under `tests/agent/`:
  - Retrieval runs before generation for a supported question.
  - No-context questions take the abstention route.
  - A known answer remains grounded in the Ask Summit corpus.
- All pre-existing RAG tests must continue to pass.

### 4.6 Definition of done

Sprint 1 is complete when the compiled graph is used by the agent endpoint,
checkpointing and queryable traces are demonstrable, three agent evaluations
pass, and the original RAG behavior remains correct.

## 5. Sprint 2 — LangGraph Agent Tools

### 5.1 Standalone operations service

Because this repository is not the course monorepo, add a real Ask Summit
Operations service rather than placing fake dictionaries inside an agent tool.
Use persistent structured storage suitable for a local teaching demo.

The service must expose domain-appropriate equivalents of:

```http
GET   /api/incidents
GET   /api/incidents/{id}
POST  /api/incidents
PATCH /api/incidents/{id}/status
GET   /inventory/products
```

Incident lifecycle transitions must be validated. Inventory records must have
stable product identifiers and observable quantities. Seed data must be
fictional, documented, and deterministic.

### 5.2 Direct agent tools

For this sprint, connect the LangGraph agent directly to the operations service
using explicit clients and typed contracts.

Required tool behavior:

- Query incident status by identifier.
- Use only read operations from the agent.
- Set a concrete numeric HTTP timeout between 3 and 5 seconds.
- Pass authentication from environment configuration if the local operations
  service is protected; otherwise document that Sprint 2 is local and unauthenticated.
- Treat not-found, timeout, connection, validation, and service errors as
  separate safe outcomes.
- Never invent a status when the service cannot confirm it.

An inventory lookup tool is recommended in Sprint 2 and required as a service
capability for Sprint 3. Each tool must have one responsibility.

### 5.3 Routing

The graph must automatically decide whether a question needs:

- Stable conference knowledge from RAG.
- Live incident or inventory information from a tool.
- Both sources.

The user must not have to name the desired source. Routing must be testable and
visible in the trace.

### 5.4 Evaluation

Add at least:

- One evaluation that requires an operational tool and does not use RAG.
- One evaluation that requires RAG and does not use an operational tool.
- One evaluation for a tool failure or unknown incident.
- One combined-source evaluation if the graph supports a `both` route.

Existing Sprint 1 and RAG tests must continue to pass.

### 5.5 Definition of done

Sprint 2 is complete when the operations service is the source of truth for
live data, the agent routes correctly between RAG and direct tools, failures
recover explicitly, traces reveal the selected sources, and all inherited tests
remain green.

## 6. Sprint 3 — MCP Company Tools

### 6.1 Server and transport

- Implement the Python MCP server under `mcps/`, not under the FastAPI service
  package.
- Use Streamable HTTP transport.
- Use FastMCP or an equivalent MCP SDK.
- Add dependencies with `uv add`; do not install them ad hoc with `pip`.
- Publish complete discovery metadata: stable tool name, purpose, side effects,
  required scopes, input schema, output schema, and error behavior.

### 6.2 OAuth and least privilege

- Use MCP Auth (`mcpauth`) as an OAuth 2.1/OIDC protected resource.
- Mount Protected Resource Metadata.
- Validate bearer JWTs against the configured issuer, audience/resource, and
  signing keys.
- Reject unauthenticated clients before tool discovery or invocation.
- Enforce the documented scope on every tool.
- Do not use FastMCP's built-in OAuth/authentication helpers for this sprint.
- Keep provider and client secrets in environment configuration.

Authentication, insufficient-scope authorization, validation, dependency
failure, and resource-not-found errors must have distinguishable codes and
safe messages.

### 6.3 MCP tools

Expose at minimum:

- Incident creation using the operations service.
- Incident status lookup.
- Incident status transition through
  `PATCH /api/incidents/{id}/status`, never a generic incident update.
- Inventory lookup.

Inventory is read-only. The MCP permission layer must explicitly reject
inventory mutation attempts. Merely omitting a write tool is insufficient for
the demonstration and its tests.

Each invocation must produce an audit record containing timestamp, client
identity, tool name, authorization outcome, result category, and correlation
identifier. Do not log bearer tokens or sensitive payload fields.

### 6.4 Agent migration

- Add `langchain-mcp-adapters` using `uv`.
- Load the MCP tools through their discovery interface.
- Replace the Sprint 2 node/client that calls the operations service directly.
- Remove, or deprecate and make unreachable, the agent's previous direct
  incident path.
- Preserve the established RAG/tool/both routing behavior.
- A trace must distinguish MCP discovery/invocation from RAG retrieval.

### 6.5 Validation

Validate locally with an authenticated MCP client, then validate remotely with
MCP Playground using an HTTPS Codespaces forwarded URL.

Required demonstrations:

- No token: discovery and invocation are rejected.
- Valid token with `incidents:read`: incident lookup succeeds.
- Valid token without a required write scope: incident creation/update fails.
- Valid inventory token: inventory query succeeds.
- Inventory mutation attempt: explicit controlled rejection.
- Agent ticket question: the trace shows MCP use and no direct operations call.
- Agent policy question: the trace shows RAG use and no MCP tool invocation.

### 6.6 Definition of done

Sprint 3 is complete when an external client can discover and invoke authorized
tools, unauthorized access is rejected, audit logging is present, inventory is
provably read-only, the LangGraph agent uses MCP exclusively for operations,
and every inherited RAG and agent evaluation still passes.

## 7. Sprint 4 — Agent Harness

- Securely separate system instructions, user input, retrieved evidence, and MCP data.
- Declare the Ask Summit domain and distinguish in-domain, brief-and-redirect,
  personal-use, sensitive-data, harmful, and instruction-change requests.
- Implement more than one guardrail, covering structural, content, and security failures.
- Reject at least three differently phrased instruction-change attempts.
- Prevent retrieved or tool text from acting as instructions.
- Validate typed output and reject prompt, secret, or internal-instruction leakage.
- Record every block and redirect with a safe failure category and expose aggregate counts.
- Preserve all inherited RAG and MCP behavior for legitimate requests.

Sprint 4 is complete when the abuse suite, evidence-isolation tests, output
tests, observability summary, and all inherited tests pass.

## 8. Sprint 5 — Agent Memory and Self-Improvement

- Use an explicit persistent read/write interface; do not append raw history to prompts.
- Permit only the memorable categories in `docs/agent-memory-design.md` and
  reject every forbidden category before proposing or writing.
- Self-evaluate relevant interactions and produce at most one pending proposal.
- Ask for consent in the same conversation; never write at proposal time.
- Classify approve, reject, edit, or ambiguous against the pending proposal.
- Treat ambiguity, silence, or topic change as rejection by default.
- Audit every proposal and outcome with subject, origin, decision, and timestamp.
- Consolidate/deduplicate approved memory and enforce a bounded cleanup policy.
- Demonstrate one approved future-use cycle and one rejected unchanged-memory cycle.
- Keep core conference facts read-only and prevent user-driven memory poisoning.

Sprint 5 is complete when the full consent lifecycle, audit, cleanup, poisoning
controls, evidence cycles, and all inherited harness tests pass.

## 9. Sprint Completion Checklist

Before declaring any sprint complete:

- Run `uv sync`.
- Run the complete Python test suite.
- Run `uv run ruff check .`.
- Run relevant frontend checks if frontend files changed.
- Exercise the sprint's live endpoint or protocol flow.
- Save one successful trace and one expected-failure trace without secrets.
- Update implementation insights and progress notes.
- Commit only after verification passes.
- Confirm that `.env`, tokens, credentials, and generated private data remain
  ignored by Git.

## 10. Out of Scope for the Saga

- Merging sprint implementations back into `main`.
- Production-scale high availability or autoscaling.
- Real attendee or company data.
- Arbitrary code-execution tools.
- Inventory modification through the agent or MCP server.
- Exposing an unauthenticated MCP endpoint to the public internet.
