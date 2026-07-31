# Sprint 2 Live Demo — LangGraph Tools

## Outcome

Build a real Operations service, connect two read-only tools, and make the
LangGraph trace show whether a question used stable knowledge, live data, or
both. A deliberate outage closes the demo by proving honest failure behavior.

## Before class

1. Check out `sprint/02-langgraph-agent-tools`.
2. Confirm `.env` contains the 4Geeks key and the Sprint 2 defaults from
   `.env.example`.
3. Start Docker Desktop and Qdrant: `docker compose up -d`.
4. Run `uv sync`, `uv run pytest`, and `uv run ruff check .`.
5. If the corpus is not indexed, run `uv run ask-summit index`.

Keep three terminals visible: Operations on `8001`, the RAG/agent API on
`8000`, and a terminal for requests and trace inspection.

## Build sequence

### 1. Name the architectural pressure

Ask: “Should a ticket status that changes every few minutes be embedded in a
vector database?” Show that stable policies fit RAG, while current status and
quantities need a transactional source of truth.

### 2. Add the Operations source of truth

Walk through the fictional JSON seeds, typed domain models, and SQLite
repository. Start the service:

```powershell
uv run uvicorn ask_summit.operations.api:app --host 127.0.0.1 --port 8001
```

Use `/docs` to read `ASK-2026-1042`, search for `laptop`, and try the invalid
`open -> closed` transition. Point out that writes exist in the domain API but
are not available to the agent.

### 3. Add the explicit client and narrow tools

Show the four-second timeout and the separate safe errors in
`clients/operations.py`. Then show that each function in `agent/tools.py` does
one read. There is no generic HTTP tool and no mutation method.

### 4. Expand state and routing

Add intent, selected tool input, tool result, and safe error fields. Build the
four classifier examples from `data/evaluation/agent-routing.json` before
wiring graph edges.

### 5. Wire and test each path

Start the main API:

```powershell
uv run uvicorn ask_summit.api.main:app --host 127.0.0.1 --port 8000
```

Send these requests to `POST /agent/query`, retaining each `run_id`:

1. RAG only: `Where is Evaluating RAG Systems now?`
2. Incident only: `What is the status of ASK-2026-1042?`
3. Inventory only: `How many workshop loaner laptops are available?`
4. Both: `Where do I pick up my badge, and is ASK-2026-1042 ready?`

Inspect `GET /agent/traces/{run_id}` after each. The node order should make the
selected source unambiguous.

### 6. Demonstrate controlled failure

Stop Operations on port `8001`, then repeat the incident question. The graph
must reach `tool_fallback`, return no operational citation, and say that live
information could not be confirmed. Restart the service afterward.

## Expected trace shapes

```text
RAG:       receive -> classify -> retrieve -> generate -> graph
Incident:  receive -> classify -> tool -> operations_answer -> graph
Inventory: receive -> classify -> tool -> operations_answer -> graph
Both:      receive -> classify -> retrieve -> tool -> compose -> graph
Failure:   receive -> classify -> tool -> tool_fallback -> graph
```

## Closing comparison

Sprint 1 made one RAG path observable. Sprint 2 teaches source selection and
least-privilege tools. Sprint 3 will keep the same Operations source but replace
the direct HTTP coupling with authenticated MCP discovery and invocation.
