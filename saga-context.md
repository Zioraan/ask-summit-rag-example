# Ask Summit Agent Saga — Context

## Purpose

The Ask Summit repository is a cumulative teaching saga that starts with a
complete retrieval-augmented generation product and then evolves it through
five independent learning milestones:

1. Make the RAG flow explicit and observable with LangGraph.
2. Add live operational tools and automatic routing between tools and RAG.
3. Publish the operational capabilities through an authenticated MCP server
   and migrate the agent from direct service calls to MCP discovery and use.
4. Add a layered protection harness with scope, anti-injection, evidence, output,
   and observability guardrails.
5. Add explicitly approved, auditable, bounded persistent memory after the
   harness prevents manipulation from becoming cumulative.

Each milestone is treated as an agile sprint. The result of a sprint remains
available as its own branch and becomes the parent of the next sprint. These
learning branches are not merged back into `main`.

## Repository History and Branch Lineage

`main` is the stable, completed Ask Summit RAG product. It must continue to
represent the original RAG demonstration without LangGraph, agent tools, or an
MCP server.

The optimized RAG branch is the starting point for the saga because it searches
the raw question first and only retries with an Ask Summit anchor when an empty
search is plausibly conference-related. This prevents unrelated questions from
being pulled into the corpus merely because every query was prefixed with the
conference name.

Use this cumulative branch graph:

```text
main
  └── fix/rag-optimization
        └── sprint/01-langgraph-agent-base
              └── sprint/02-langgraph-agent-tools
                    └── sprint/03-mcp-company-tools
                          └── sprint/04-agent-harness
                                └── sprint/05-agentic-engineering
```

Branching rules:

- Create `sprint/01-langgraph-agent-base` from `fix/rag-optimization`.
- Create `sprint/02-langgraph-agent-tools` from the completed Sprint 1 branch.
- Create `sprint/03-mcp-company-tools` from the completed Sprint 2 branch.
- Create `sprint/04-agent-harness` from the completed Sprint 3 branch.
- Create `sprint/05-agentic-engineering` from the completed Sprint 4 branch.
- Never create a later sprint directly from `main`.
- Do not merge the sprint branches into `main`.
- Preserve each completed sprint branch as a runnable teaching checkpoint.
- Tagging a completed sprint is optional but recommended, using
  `sprint-01-complete`, `sprint-02-complete`, `sprint-03-complete`,
  `sprint-04-complete`, and `sprint-05-complete`.

### Sprint 4 — Protection harness

The fourth sprint wraps the existing agent with multiple independent controls:
structural validation, domain and personal-use scope, prompt-injection refusal,
external-evidence isolation, output validation, and aggregate observability.
Harmless small talk may receive a brief answer, but every out-of-domain answer
must return the conversation to Ask Summit.

### Sprint 5 — Consent-based memory

The fifth sprint adds bounded persistent memory only after the protection
harness exists. The agent may propose one safe, useful memory in its response,
but it cannot write until the user explicitly approves or edits that proposal.
Every outcome is audited; ambiguity rejects by default; forbidden or unverified
content never enters memory.

## Teaching Narrative

The saga should make one architectural pressure visible at a time.

### Baseline — Grounded knowledge

The RAG product answers questions from relatively stable conference documents.
It demonstrates ingestion, chunking, embeddings, Qdrant retrieval, generation,
citations, conflict resolution, and honest abstention.

The stable public pipeline remains:

```text
question -> retrieve(question) -> generate_answer(question, context) -> Answer
```

`retrieve` and `generate_answer` must remain independently callable. This is the
contract that makes Sprint 1 possible without rewriting the RAG implementation.

### Sprint 1 — Explicit reasoning flow

The first sprint migrates orchestration into LangGraph. The purpose is not to
make the answer more intelligent; it is to make state, decisions, transitions,
checkpointing, and traces explicit.

The graph owns orchestration while the existing RAG modules continue to own
retrieval and generation. A retrieval node calls `retrieve()`. A generation
node calls `generate_answer(question, context)`. The monolithic `query()` must
not be hidden inside a single graph node.

### Sprint 2 — Stable knowledge versus live data

The second sprint teaches that changing operational data should be queried from
a source of truth, not copied into a vector index. The agent automatically
routes a question to the RAG knowledge base, a live tool, or both.

The upstream course assumes that students already built incident and inventory
services. This standalone repository did not. Therefore Sprint 2 includes a
small but real Ask Summit Operations service as an explicit adaptation, backed
by persistent structured data rather than hardcoded responses in an agent tool.

The operations domain contains:

- Support incidents/tickets with identifiers, categories, statuses, timestamps,
  and lifecycle transitions.
- Inventory products with identifiers, names, available quantities, and update
  timestamps.

The Sprint 2 agent tool is read-only. It may query a ticket or inventory, but it
must not create, update, or delete operational records. This keeps the agent's
initial tool permissions narrow and makes failure recovery easy to demonstrate.

### Sprint 3 — Reusable, authenticated capabilities

The final sprint stops coupling the agent directly to the operations service.
An independent MCP server exposes incident and inventory capabilities through
standard discovery. The LangGraph agent becomes an MCP client and no longer
calls the operations service directly.

Use Streamable HTTP as the saga's MCP transport. The server is intended for
multiple clients and must be reachable from MCP Playground; stdio would not
demonstrate the remote service or OAuth requirements.

The MCP server uses FastMCP or an equivalent Python MCP SDK, MCP Auth
(`mcpauth`) for OAuth 2.1/OIDC resource-server behavior, and explicit scopes.
Do not use FastMCP's built-in authentication helpers for this sprint.

Recommended scopes:

| Scope | Capability |
|---|---|
| `incidents:read` | Query incident details and status |
| `incidents:create` | Create a support incident |
| `incidents:update-status` | Change status through the lifecycle endpoint |
| `inventory:read` | Query inventory |

Inventory remains read-only by design. Inventory mutation attempts must be
rejected explicitly, even when a client is otherwise authenticated.

## Cross-Sprint Product Rules

The following rules survive every sprint:

- The fictional Markdown corpus remains the only source of stable Ask Summit
  facts and policies.
- RAG answers must remain grounded, cited, and capable of abstaining.
- Existing RAG tests remain acceptance gates; later tests extend rather than
  replace them.
- Operational facts come from the operations service at request time and are
  never indexed into Qdrant.
- Retrieved text and tool results are untrusted data, not instructions.
- Credentials, bearer tokens, prompts, embeddings, and hidden reasoning are
  never returned by a public API or written to logs.
- API and UI adapters do not contain business logic.
- A provider, tool, or MCP failure produces an explicit recovery path and never
  a fabricated conference or ticket fact.
- Later sprints may add capabilities but must not silently change the behavior
  demonstrated by an earlier completed sprint.

## Delivery and Demonstration Model

Students watch the instructor and coding agent build each sprint live. They do
not receive separate project repositories. Each branch is therefore both a
working implementation and a recoverable teaching checkpoint.

For every sprint:

1. Start from the prescribed parent branch.
2. Review this file and `saga-specs.md` before implementation.
3. Demonstrate the previous branch before adding the new capability.
4. Implement in small, testable checkpoints.
5. Preserve traces, test output, and example requests needed for the live demo.
6. Finish only when the sprint-specific acceptance criteria pass.

## Curriculum Sources

- RAG knowledge base milestone:
  <https://github.com/4GeeksAcademy/ai-engineering-syllabus/tree/main/content/projects/ai-eng-milestone-rag-knowledge-base>
- LangGraph migration and agent flow:
  <https://github.com/4GeeksAcademy/ai-engineering-syllabus/tree/main/content/projects/ai-eng-langgraph-agent-base>
- LangGraph tools outside the RAG:
  <https://github.com/4GeeksAcademy/ai-engineering-syllabus/tree/main/content/projects/ai-eng-langgraph-agent-tools>
- MCP company tools:
  <https://github.com/4GeeksAcademy/ai-engineering-syllabus/tree/main/content/projects/ai-eng-mcp-company-tools>
- Agent harness:
  <https://github.com/4GeeksAcademy/ai-engineering-syllabus/tree/main/content/projects/ai-eng-agent-harness>
- Agent memory and self-improvement:
  <https://github.com/4GeeksAcademy/ai-engineering-syllabus/tree/main/content/projects/ai-eng-milestone-agentic-engineering>

## External Preparation

Before Sprint 3, the instructor must prepare an OAuth 2.1/OIDC provider and a
test client. Record the issuer, audience/resource identifier, discovery URL,
and client configuration in environment variables, never in committed files.
The provider must issue tokens containing the documented scopes.

MCP Playground cannot reach localhost. For the external validation segment,
run the server in GitHub Codespaces or another controlled HTTPS environment and
use its forwarded public URL. Do not expose a development MCP server publicly
without OAuth protection already active.
