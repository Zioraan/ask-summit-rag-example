# Sprint 2 Design — LangGraph Tools

## Teaching objective

Sprint 1 made RAG orchestration visible. Sprint 2 adds a second kind of source:
live structured operations data. The graph must choose the source from the
question; the attendee does not select RAG or a tool manually.

## Source boundaries

| Information | Source of truth | Access path |
|---|---|---|
| Schedule, venue, policies, accessibility guidance | Markdown knowledge base | Embedding search in Qdrant |
| Incident status | Operations SQLite database | Read-only HTTP tool |
| Available inventory | Operations SQLite database | Read-only HTTP tool |

Operational records are never embedded. Stable documents remain the only
conference knowledge indexed in Qdrant.

## Runtime architecture

```text
Attendee -> POST /agent/query -> compiled LangGraph
                                  |
                 +----------------+----------------+
                 |                                 |
                 v                                 v
            RAG nodes                     read-only tool node
       Qdrant + 4Geeks models        HTTP (4s) -> Operations API
                                                   |
                                                   v
                                                SQLite
```

The RAG API runs on port `8000`; Operations runs on port `8001`. The Operations
API is a separate FastAPI application so students can see a genuine service
boundary. Sprint 3 will place MCP between the graph and this same API.

## Graph routes

```text
receive_question
  -> invalid -> validation_error -> END
  -> classify_request
       -> rag -> retrieve_context -> generate or abstain -> END
       -> incident -> lookup_operations -> answer or fallback -> END
       -> inventory -> lookup_operations -> answer or fallback -> END
       -> both -> retrieve_context -> lookup_operations
                                      -> compose_combined_answer -> END
```

Routing is deterministic and testable. A normalized `ASK-2026-####` identifier
selects incident lookup. Known supply names select inventory. A question that
also asks for policy, permission, or location guidance uses both sources. All
other questions remain on the inherited RAG route.

This deliberately small classifier is easy to explain live. It can later be
replaced with a model-based classifier without changing the node contracts.

## Tool contracts

`get_incident_status(incident_id)` reads one incident. `search_inventory(query)`
reads product matches. Each tool has one responsibility and the agent client
contains no mutation operations.

Successful tool answers cite `Ask Summit Operations` and the exact incident or
inventory record. Missing or unavailable data produces an ungrounded fallback,
never a guessed status or quantity.

For a combined request, the classifier separates the stable knowledge clause
from the live identifier, then RAG runs first and operations second. The resulting
answer labels the live portion and joins citations from both sources. If one
source cannot answer, the response says so while preserving any confirmed fact
from the other source.

## Trace safety

The trace makes route and order observable while retaining only summaries:

- classifier: chosen intent and tool name;
- retrieval: count and source document names;
- tool: result kind or safe failure category;
- final node: grounded flag and citation count.

It does not store complete documents, complete tool results, credentials,
prompts, embeddings, or hidden model reasoning.

## Verification contract

Automated tests cover:

- Operations persistence, creation, inventory search, and lifecycle validation;
- typed client parsing and separated failure categories;
- RAG-only with no tool call;
- incident-only with no retrieval;
- inventory intent;
- combined RAG then tool order;
- explicit timeout fallback;
- all inherited RAG, API, graph, checkpoint, and trace behavior.
