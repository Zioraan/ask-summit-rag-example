---
name: Ask Summit RAG Build
overview: Implement the Ask Summit RAG system phase-by-phase from the starter scaffold (Phases 0–7), document teaching insights in root `insights.md` after each phase, and finish with README runbooks for local and GitHub Codespaces (including a minimal `.devcontainer`).
todos:
  - id: phase-0
    content: "Phase 0: preflight, uv sync, docker/Qdrant, memory-bank + insights.md bootstrap"
    status: in_progress
  - id: phase-1
    content: "Phase 1: load_documents + chunk_documents + process tests; update insights"
    status: pending
  - id: phase-2
    content: "Phase 2: four_geeks httpx client + embed(); MockTransport tests; update insights"
    status: pending
  - id: phase-3
    content: "Phase 3: Qdrant client + clear-and-reload setup(); update insights"
    status: pending
  - id: phase-4
    content: "Phase 4: retrieve() with score filter + conflict ordering; update insights"
    status: pending
  - id: phase-5
    content: "Phase 5: prompts + generate_answer; keep query orchestration; update insights"
    status: pending
  - id: phase-6
    content: "Phase 6: API error mapping + CLI index/ask/evaluate; update insights"
    status: pending
  - id: phase-7
    content: "Phase 7: evaluation tests, threshold tuning, .devcontainer, README local+Codespaces, finalize docs"
    status: pending
isProject: false
---

# Ask Summit RAG — Full Live Build Plan

## Scope and defaults

Implement Phases **0–7** from [plan.md](plan.md) against the unfinished scaffold (`NotImplementedError` in process/pipeline/clients/preflight/CLI). Skip the optional custom UI; use FastAPI `/docs` as the query surface.

**Codespaces default:** add a minimal [`.devcontainer/devcontainer.json`](.devcontainer/devcontainer.json) (Python 3.12, `uv`, Docker-in-Docker) so Qdrant via `docker compose` works in Codespaces, and document both environments in [README.md](README.md) after Phase 7.

**Docs hygiene (user rules):** create `memory-bank/` (documentation, past-implementations, reference), keep this plan marked there as work proceeds, update `progress.md` and `project-structure.md` after each completed phase, and append phase write-ups to root [`insights.md`](insights.md).

## Current scaffold state

Public shapes already exist; bodies are stubs:

- [scripts/preflight.py](scripts/preflight.py) — Phase 0
- [src/ask_summit/process/rag.py](src/ask_summit/process/rag.py) — `load_documents`, `chunk_documents`, `embed`, `setup`
- [src/ask_summit/clients/four_geeks.py](src/ask_summit/clients/four_geeks.py) — `embed_text`, `generate_chat`
- [src/ask_summit/clients/qdrant.py](src/ask_summit/clients/qdrant.py) — `get_qdrant_client`
- [src/ask_summit/pipeline/rag.py](src/ask_summit/pipeline/rag.py) — `retrieve`, `generate_answer`; `query` already orchestrates correctly
- [src/ask_summit/prompts.py](src/ask_summit/prompts.py) — `build_grounded_messages`
- [src/ask_summit/api/main.py](src/ask_summit/api/main.py) — `/health` and `/ask` already wired; needs working `query`
- [src/ask_summit/cli.py](src/ask_summit/cli.py) — Phase 6 commands
- Models/settings in [models.py](src/ask_summit/models.py) and [config.py](src/ask_summit/config.py) are ready

```mermaid
flowchart TD
  kb[data/knowledge-base] --> load[load_documents]
  load --> chunk[chunk_documents]
  chunk --> embedFn[embed via four_geeks]
  embedFn --> setup[setup clear-and-reload]
  setup --> qdrant[(Qdrant ask-summit-2026)]
  question[User question] --> retrieve[retrieve]
  retrieve --> qdrant
  retrieve --> gen[generate_answer]
  gen --> fourGeeksChat[four_geeks generate_chat]
  gen --> answer[Answer plus citations]
  api[POST /ask] --> query[query]
  cli[CLI ask] --> query
  query --> retrieve
  query --> gen
```

## Cross-cutting deliverable: `insights.md`

Create root [`insights.md`](insights.md) at Phase 0 with a short project intro, then **after each phase’s verification passes**, append one section using this fixed schema (no extra free-form sections unless needed for a honest failure note).

### Document header

```markdown
# Ask Summit RAG — Implementation Insights

Teaching notes captured as each live-build phase lands. Each section answers:
what shipped, where to find it, and what to notice when reading the code.
```

### Per-phase schema (required)

```markdown
## Phase N — <Phase title>

### What was implemented
<1–3 sentence summary of the concrete behavior that landed in this phase.
Focus on outcomes, not a file dump.>

### Where to find it
- `<path/to/file.py>` — `<function or symbol>`: <one-line role>
- `<path/to/related/test.py>` — <what the test locks in>
- (optional) `<docs/...>` — <related ADR or design note>

### What to look for
- <Important design or teaching cue when opening those files>
- <Invariant, boundary, or failure behavior worth noticing>
- <How this phase connects to the next (data handoff or contract)>
```

### Schema rules

- **What was implemented:** prose summary only—no bullet laundry lists of every helper.
- **Where to find it:** bullets only; each bullet is `path — symbol: role` so a reader can jump straight to the code.
- **What to look for:** bullets only; emphasize teaching/review cues (boundaries, safety, precedence, verification)—not a restatement of the summary.
- Keep each phase section short enough to scan in under a minute.
- If verification failed or a fallback was used, add a final subsection `### Notes` with one honest sentence; do not invent success.

Example shape (illustrative, not pre-filled content):

```markdown
## Phase 2 — Explicit 4Geeks HTTP Client

### What was implemented
Added a thin httpx client that embeds text and generates chat replies against
separate 4Geeks endpoints, then wired process-layer `embed()` to that client.

### Where to find it
- `src/ask_summit/clients/four_geeks.py` — `embed_text` / `generate_chat`: HTTP + response validation
- `src/ask_summit/process/rag.py` — `embed`: delegates to the client with shared settings
- `tests/clients/test_four_geeks.py` — MockTransport coverage for parse/dimension errors
- `docs/decisions/0002-explicit-http-clients.md` — provider-client boundary ADR

### What to look for
- Shared API key, separate URLs/models, and no logging of headers or full vectors
- Empty input rejected before any HTTP call; wrong vector size rejected after parse
- Client stays free of chunking, retrieval, prompting, and Qdrant logic
```

## Phase 0 — Preflight and scaffolding docs

**Explain before editing:** preflight proves env/providers without leaking secrets; memory-bank holds build tracking.

1. Confirm `uv` exists; `uv sync`; commit `uv.lock` only if user later asks for a commit (per git rules—do not auto-commit unless requested).
2. Implement [scripts/preflight.py](scripts/preflight.py): env vars present (no value print), Docker/Qdrant reachability, authenticated models list, embedding probe length **1024**, minimal generation probe nonempty; `--online` gates network checks.
3. `docker compose up -d`; `uv run python scripts/preflight.py --online`.
4. Bootstrap `memory-bank/`, `progress.md`, `project-structure.md`, and start `insights.md`.

**Verify:** Qdrant up; models available; embed dim 1024; no credentials in output.

## Phase 1 — Load and chunk

**File responsibility:** [process/rag.py](src/ask_summit/process/rag.py) owns corpus → chunks; models already define `SourceDocument` / `Chunk`.

- Parse YAML front matter (`title`, `topic`, `version`, `effective_date`, `priority`) from all 12 Markdown files under `data/knowledge-base/`.
- Split primarily on headings; keep schedule rows, policy+exceptions, workshop lists intact; target ~250–600 tokens; attach full chunk metadata per [specs.md](specs.md).
- Expand [tests/process/test_rag.py](tests/process/test_rag.py) beyond empty-embed (doc count, metadata, no mid-row splits).

**Verify:** 12 docs; nonempty chunk text+metadata; dry-run counts only.

**Insights:** chunk boundaries determine retrieval quality.

## Phase 2 — Explicit 4Geeks HTTP client

**File responsibility:** [clients/four_geeks.py](src/ask_summit/clients/four_geeks.py) is HTTP-only (ADR 0002); `embed()` in process delegates to it.

- Implement `embed_text` / `generate_chat` with `httpx`, timeouts, status/body validation, dim check 1024, reject empty embed input before HTTP.
- Wire `embed()` to `embed_text` + settings.
- Tests with `httpx.MockTransport` in [tests/clients/test_four_geeks.py](tests/clients/test_four_geeks.py).

**Verify:** mocks parse; wrong dim rejected; one live probe returns 1024 (no full vectors logged).

## Phase 3 — Safe clear-and-reload indexing

**File responsibility:** [clients/qdrant.py](src/ask_summit/clients/qdrant.py) constructs client only; rebuild lives in `setup()` per ADR 0001.

Mandatory order: load → chunk → embed+validate all vectors → delete collection → create (1024, cosine) → batched upsert → verify point count.

**Verify:** double `setup()` same count; payloads have `source_document`/`section`/`text`; prep failure leaves old collection.

## Phase 4 — Retrieval

**File responsibility:** [pipeline/rag.py](src/ask_summit/pipeline/rag.py) `retrieve` — embed question, search, filter `min_score`, map to `RetrievedChunk`, order conflicts by priority → effective_date → version → score.

**Verify:** may return &lt; k; low scores dropped; room-change prefers day-of update; childcare does not force junk context.

## Phase 5 — Prompting and generation

**File responsibility:** [prompts.py](src/ask_summit/prompts.py) builds messages; `generate_answer` calls `generate_chat`; keep `query()` as retrieve → generate.

Prompt contract: retrieved text is untrusted data; cite `[Document title — Section]`; abstain when insufficient; prefer day-of updates.

**Verify:** `query` never skips generation; no-context abstains; Auditorium B not Room 204; unskip/implement abstention test in pipeline tests.

## Phase 6 — API and CLI

**File responsibility:** adapters only — [api/main.py](src/ask_summit/api/main.py) already validates blank questions; complete error mapping for provider/store failures; [cli.py](src/ask_summit/cli.py) commands `index`, `ask`, `evaluate` calling process/pipeline (no duplicated RAG logic).

**Verify:** blank → 422; `/health` OK; `/ask` returns answer/citations/grounded; provider errors ≠ abstention.

## Phase 7 — Evaluation + runbooks

1. Implement [tests/evaluation/test_questions.py](tests/evaluation/test_questions.py) against [data/evaluation/questions.json](data/evaluation/questions.json); tune `RETRIEVAL_MIN_SCORE` from observed scores; record final threshold in [docs/rag-design.md](docs/rag-design.md).
2. Acceptance: ≥80% expected-source hit; all unanswerable abstain; freshness citation to day-of updates; unit tests mock providers/Qdrant.
3. Add `.devcontainer/devcontainer.json` (Python 3.12 image, post-create `uv sync`, Docker-in-Docker feature, forward 6333/8000).
4. Rewrite README **Quick start** into two clear sections:
   - **Local:** install uv + Docker → `uv sync` → copy `.env.example` → set `FOUR_GEEKS_API_KEY` → `docker compose up -d` → preflight → index → uvicorn → curl/pytest
   - **GitHub Codespaces:** open Codespace (devcontainer) → set secret/`Codespaces` env for API key → `docker compose up -d` → same preflight/index/API steps; note port forwarding for 8000 and Qdrant dashboard; Windows vs bash curl differences
5. Move completed memory-bank plan copy to `memory-bank/past-implementations/`; finalize `insights.md`, `progress.md`, `project-structure.md`.

## Constraints to preserve throughout

- `httpx` only for models; no RAG frameworks; no secret/vector dumps
- Public API: `setup`, `embed`, `retrieve`, `query`; `generate_answer` separate
- Cosine + 1024; prepare-then-replace indexing
- Never change fictional KB facts to pass tests
- Implement **one phase at a time**; run that phase’s verification before the next
- Commits only when the user explicitly requests them (suggested messages in AGENTS.md)

## Out of scope

Custom production UI, auth, payments, LangChain/LlamaIndex, rewriting `starter` tag, auto-pushing commits.
