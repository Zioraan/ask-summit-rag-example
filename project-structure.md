# Ask Summit RAG — Project Structure

```text
ask-summit-rag-example/
├── .devcontainer/
│   └── devcontainer.json        # Codespaces: Python 3.12, uv, Docker-in-Docker
├── data/
│   ├── evaluation/questions.json
│   ├── evaluation/agent-routing.json
│   ├── operations/              # deterministic incident + inventory seeds
│   └── knowledge-base/          # 12 fictional Markdown sources
├── docs/
│   ├── decisions/               # ADRs (indexing, httpx clients)
│   ├── demo-script.md
│   ├── langgraph-demo-script.md
│   ├── langgraph-design.md
│   ├── langgraph-tools-design.md
│   ├── langgraph-tools-demo-script.md
│   ├── operations-contract.md
│   └── rag-design.md
├── frontend/                    # Next.js chat UI (session history)
│   ├── app/
│   │   ├── api/ask/route.ts     # proxy to FastAPI /ask
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   └── page.tsx
│   ├── components/              # ChatApp, Composer, citations, retrieval drawer
│   ├── lib/types.ts
│   └── package.json
├── memory-bank/
│   ├── documentation/
│   ├── past-implementations/
│   └── reference/
├── scripts/
│   └── preflight.py
├── src/ask_summit/
│   ├── agent/                    # LangGraph state, nodes, routing, tools, traces
│   ├── api/main.py
│   ├── clients/
│   ├── operations/               # SQLite repository + separate FastAPI app
│   ├── pipeline/rag.py
│   ├── process/rag.py
│   ├── cli.py
│   ├── config.py
│   ├── models.py                # includes optional RetrievalHit debug fields
│   └── prompts.py
├── tests/
├── insights.md
├── progress.md
├── project-structure.md
├── AGENTS.md
├── context.md
├── plan.md
├── specs.md
├── docker-compose.yml
└── pyproject.toml
```

## Dependency direction

```text
frontend (Next.js) → /api/ask proxy → api/main.py
cli.py ─────────────────────────────→ pipeline/rag.py
                                           → process/rag.py, prompts.py
                                               → clients/four_geeks.py, clients/qdrant.py
                                                   → config.py, models.py

POST /agent/query → api/main.py → agent/service.py → compiled graph
                                      ├─ agent/nodes.py → pipeline/rag.py
                                      ├─ agent/tools.py → OAuth MCP client
                                      │                     → MCP server → Operations HTTP client
                                      │                                      → Operations API → SQLite
                                      ├─ SQLite checkpoints
                                      └─ safe SQLite trace index
```

## Sprint 3 additions

```text
infra/keycloak/
└── ask-summit-realm.json       # local OIDC scopes, audience, and clients
mcps/ask_summit/
├── contracts.py                # typed MCP results and safe error codes
├── audit.py                    # token-free SQLite audit records
├── service.py                  # scope enforcement and Operations delegation
└── server.py                   # Streamable HTTP + Protected Resource Metadata
src/ask_summit/clients/mcp.py   # OAuth token cache, discovery, invocation
scripts/sprint3_acceptance.py   # real local authorization matrix
docs/
├── mcp-design.md
├── mcp-security-contract.md
└── mcp-demo-script.md
```

## Sprint 4 additions

```text
src/ask_summit/harness/
├── models.py                   # typed guardrail decisions and summaries
├── policy.py                   # input, evidence, and output controls
├── prompts.py                  # harmless-general answer and redirect contract
└── audit.py                    # prompt-free SQLite observability
docs/
├── agent-harness-design.md
├── agent-harness-evidence.md
└── agent-memory-design.md      # translated Sprint 5 contract
tests/harness/                  # abuse, isolation, leakage, and audit coverage
```

## Sprint 5 additions

```text
src/ask_summit/memory/
├── models.py                   # public views, records, decisions, active entries
├── policy.py                   # safe candidates, poisoning filters, decision parsing
├── store.py                    # bounded SQLite proposal audit and approved memory
└── coordinator.py              # pre/post graph consent lifecycle
docs/
├── agent-memory-design.md
└── agent-memory-evidence.md
tests/memory/                   # policy, consent, retention, and audit coverage
tests/agent/test_memory_flow.py # future-use and harness-order integration
```
