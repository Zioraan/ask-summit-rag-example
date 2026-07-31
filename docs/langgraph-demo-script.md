# LangGraph Sprint 1 — Live Demonstration Guide

## Goal

Show that LangGraph makes the already-working RAG flow inspectable without
changing the knowledge base or rewriting the RAG functions.

## 1. Establish the baseline

Start the API and ask the same question through `POST /ask`:

> Where is Evaluating RAG Systems now?

Confirm the grounded Auditorium B answer. Explain that the output is correct,
but the endpoint only exposes the final result.

## 2. Show the reusable seam

Open `src/ask_summit/pipeline/rag.py` and point to:

```text
retrieve(question)
generate_answer(question, context)
query(question)
```

Emphasize that the graph calls the first two functions separately. It does not
wrap `query()` in one node.

## 3. Build the state and nodes

Open `src/ask_summit/agent/state.py`, then the node module. Explain why state
contains a question, context, answer, route, error, and identifiers—but not the
full chat history or provider credentials.

## 4. Show conditional routing

Open `src/ask_summit/agent/graph.py` and trace the three paths:

1. Supported question -> retrieve -> generate.
2. Unsupported/off-topic question -> retrieve -> abstain.
3. Blank question -> validation error without retrieval.

## 5. Show compilation and checkpointing

Point out that FastAPI's lifespan calls `get_compiled_graph()` during startup.
The compiled graph uses SQLite and requires a `thread_id` for every invocation.

## 6. Run a grounded agent request

```http
POST /agent/query

{
  "question": "Where is Evaluating RAG Systems now?",
  "thread_id": "demo-grounded"
}
```

Copy the returned `run_id`, then request:

```http
GET /agent/traces/{run_id}
```

Expected node order:

```text
receive_question
retrieve_context
generate_grounded_answer
graph
```

## 7. Run the abstention path

Ask:

> What color are elephants?

Expected node order:

```text
receive_question
retrieve_context
abstain_without_context
graph
```

Explain that the no-context branch does not make a chat-model request.

## 8. Run the invalid-input path

Invoke the graph service directly in a test or send a whitespace question. The
trace should contain `receive_question` and `validation_error`, while retrieval
is never called.

## 9. Show the evaluation gates

Run:

```bash
uv run pytest tests/agent tests/api
uv run pytest
uv run ruff check .
```

Finish by emphasizing that the original RAG tests are still part of the
definition of done. A traceable graph with an ungrounded answer is still a
failed agent.
