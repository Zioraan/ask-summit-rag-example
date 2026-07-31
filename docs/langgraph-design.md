# LangGraph Agent Design — Sprint 1

## Objective

Make the completed RAG pipeline explicit as a compiled, checkpointed graph
without rewriting retrieval or generation. This sprint changes orchestration
and observability, not the Ask Summit knowledge or answer contract.

## Graph

```text
START
  |
  v
receive_question
  |-- invalid ----------------------> validation_error --> END
  |
  v
retrieve_context
  |-- no context --> abstain_without_context -----------> END
  |
  v
generate_grounded_answer --------------------------------> END
```

The two conditional edges are based on explicit state values:

- `receive_question` sets `route=invalid` or `route=retrieve`.
- `retrieve_context` sets `route=abstain` or `route=generate`.

The graph is compiled during FastAPI startup. A structural problem therefore
prevents the service from starting instead of failing on a user request.

## State Contract

`AgentState` contains only:

- Normalized user question
- Run and thread identifiers
- Current route
- Retrieved chunks as JSON-safe application data
- Final answer as JSON-safe application data
- Safe validation error text

It does not contain frontend chat history, credentials, authorization headers,
embeddings, prompts, raw Qdrant objects, or hidden reasoning.

## Node Contracts

### `receive_question`

Normalizes the question and clears fields left by a reused checkpoint thread.
Blank input is routed to `validation_error` without calling retrieval.

### `retrieve_context`

Calls the existing `ask_summit.pipeline.rag.retrieve()` function. It does not
copy Qdrant or embedding logic into the graph.

### `generate_grounded_answer`

Reconstructs `RetrievedChunk` application models from graph state and calls
`generate_answer(question, context)`. It never calls the monolithic `query()`.

### `abstain_without_context`

Calls the existing deterministic no-context behavior. `generate_answer()`
returns the honest abstention locally when context is empty, so this route does
not make a generation-model request.

### `validation_error`

Creates a safe, inspectable error state. The service adapter converts this
completed graph route into HTTP 422.

## Checkpointing

The compiled graph uses LangGraph's `SqliteSaver` with the path configured by
`AGENT_CHECKPOINT_PATH`. LangGraph records a checkpoint at each meaningful
state transition and associates the history with `thread_id`.

The default database is:

```text
.runtime/agent-checkpoints.sqlite3
```

`.runtime/` is ignored by Git. Graph state is restricted to JSON-safe values,
and strict MessagePack deserialization is enabled.

An API request may omit `thread_id`; the service then creates a unique one. A
caller may reuse a thread to inspect a related checkpoint history, but the
receive node clears all per-run answer and context fields. This sprint does not
implement conversational memory.

## Queryable Traces

The application consumes LangGraph's `stream_mode="updates"` output to record
node order and safe output summaries in a separate SQLite trace index:

```text
.runtime/agent-traces.sqlite3
```

Each event records:

- Run and thread identifiers
- Sequence number
- Node name
- Success or error status
- Route
- Node duration
- Safe summary

Retrieval summaries include only the number of chunks and source document
identifiers. Generation summaries include only grounded status and citation
count. Full retrieved text, prompts, keys, tokens, and embeddings are excluded.

Traces are queryable through:

```http
GET /agent/traces/{run_id}
```

## API

The original `POST /ask` endpoint remains unchanged.

The graph endpoint is:

```http
POST /agent/query
Content-Type: application/json

{
  "question": "Where is Evaluating RAG Systems now?",
  "thread_id": "optional-teaching-thread"
}
```

The response includes the normal `Answer` fields plus `run_id` and `thread_id`.
Use `run_id` to fetch the trace. The endpoint contains no retrieval, generation,
or graph-routing logic.

## Error Behavior

- Blank graph input: HTTP 422 after the validation route is traced.
- Model provider failure: HTTP 502 with the safe `ProviderError` message.
- Unexpected graph, checkpoint, or retrieval failure: HTTP 503 with only the
  exception type.
- Missing trace: HTTP 404.

## Verification

The Sprint 1 tests verify:

- Retrieval executes before generation.
- The generation node receives the context produced by retrieval.
- Empty retrieval takes the abstention node instead of the generation node.
- Blank input never calls retrieval.
- Checkpoint history contains meaningful state transitions.
- SQLite checkpoints survive a new database connection.
- Traces are queryable and ordered.
- The API returns run/thread identifiers and safe errors.
- All inherited RAG tests continue to pass.
