# Ask Summit RAG — Live Agent Build Plan

## Goal

Starting from the `starter` tag, have Cursor build a complete RAG system while
the instructor narrates the purpose, implementation, and verification of each
layer.

Expected duration: 90–120 minutes. A custom frontend is optional and outside
the core build.

## Definition of Done

- Twelve fictional knowledge-base documents load successfully.
- Semantic chunks preserve schedule rows, rules, exceptions, and metadata.
- The 4Geeks embedding endpoint returns 1024-dimensional vectors.
- `setup()` safely rebuilds and verifies the Qdrant collection.
- `retrieve()` returns zero to k application models above the threshold.
- The day-of update outranks the original schedule.
- `query()` always performs retrieval followed by model generation.
- Answers cite their supporting document sections.
- Unsupported questions produce an honest abstention.
- `POST /ask` returns a typed answer response.
- Unit tests do not require live Qdrant or live model calls.

## Phase 0 — Preflight and Architecture

### Explain

- RAG separates knowledge retrieval from language generation.
- Embedding and generation are different model responsibilities.
- Qdrant stores vectors and payload metadata, not final answers.

### Actions

1. Confirm `uv` is installed; do not substitute `pip`.
2. Run `uv sync` and commit the generated `uv.lock`.
3. Run `docker compose up -d`.
4. Implement the checks described in `scripts/preflight.py`.
5. Run `uv run python scripts/preflight.py --online`.
6. Open Qdrant at `http://localhost:6333/dashboard`.
7. Review `context.md`, `specs.md`, and the source-precedence rule.

### Verification

- Docker is running.
- Qdrant responds.
- Both configured models are available.
- The embedding probe returns dimension 1024.
- No credential is printed.

## Phase 1 — Load and Chunk Documents

### Files

- `src/ask_summit/process/rag.py`
- `src/ask_summit/models.py`
- `tests/process/test_rag.py`

### Implement

- Parse the front matter from every Markdown document.
- Split primarily on Markdown headings.
- Preserve tables, policy rules, exceptions, and list blocks.
- Produce independently understandable chunks.
- Attach all required metadata.

### Teaching Point

A vector database retrieves chunks, not abstract “documents.” Chunk boundaries
directly affect whether the correct evidence can be found.

### Verification

- Exactly 12 source documents load.
- Every chunk contains nonempty text and source metadata.
- No schedule row or ticket exception is cut in half.
- A dry run prints document and chunk counts, not full embeddings.

## Phase 2 — Explicit 4Geeks HTTP Client

### Files

- `src/ask_summit/clients/four_geeks.py`
- `src/ask_summit/process/rag.py`
- `tests/clients/test_four_geeks.py`

### Implement

- `embed_text(text, settings)` using `httpx`.
- `generate_chat(messages, settings)` using `httpx`.
- Timeouts and clear provider error messages.
- Strict response validation.
- No logging of headers, keys, or full vectors.

### Teaching Point

The embedding and generation calls share authentication but have different
endpoints, models, request bodies, and response shapes.

### Verification

- Empty embedding input is rejected before an HTTP request.
- A mocked embedding response is parsed.
- Wrong vector dimensions are rejected.
- A mocked chat response is parsed.
- One live embedding probe returns 1024 values.

## Phase 3 — Safe Clear-and-Reload Indexing

### Files

- `src/ask_summit/clients/qdrant.py`
- `src/ask_summit/process/rag.py`
- `tests/process/test_rag.py`

### Implement

Follow `docs/decisions/0001-clear-and-reload-indexing.md` exactly:

1. Load and chunk all documents.
2. Embed every chunk before deleting the current collection.
3. Validate every vector dimension.
4. Delete the old collection only after preparation succeeds.
5. Create `ask-summit-2026` with size 1024 and cosine distance.
6. Upsert chunks in batches with complete payload metadata.
7. Verify stored point count equals prepared chunk count.

### Teaching Point

Clear-and-reload is selected because the corpus is small and the demo must be
deterministic. Preparing vectors first prevents an API failure from destroying
the last usable index.

### Verification

- Running `setup()` twice produces the same point count.
- No duplicate points appear.
- Every point contains `source_document`, `section`, and `text`.
- A failed embedding preparation leaves the previous collection untouched.

## Phase 4 — Retrieval

### Files

- `src/ask_summit/pipeline/rag.py`
- `tests/pipeline/test_rag.py`

### Implement

- Embed the attendee question.
- Search Qdrant for more candidates than the final k when useful.
- Filter below the minimum score.
- Convert SDK hits into `RetrievedChunk` models.
- Order conflicts by priority, effective date, version, then similarity.

### Teaching Point

Top-k and minimum score solve different problems: k caps context size, while the
threshold allows zero results when nothing is relevant.

### Verification

- Fewer than k results may be returned.
- Low-score results are removed.
- The room-change query prefers the day-of update.
- The childcare question does not force unrelated context.

## Phase 5 — Prompting and Generation

### Files

- `src/ask_summit/prompts.py`
- `src/ask_summit/pipeline/rag.py`
- `tests/pipeline/test_rag.py`

### Implement

- Build messages from the question and retrieved chunks.
- Mark retrieved excerpts as untrusted evidence.
- Require cited, grounded answers.
- Require abstention when evidence is insufficient.
- Implement `generate_answer`.
- Keep `query()` as retrieval followed by generation.

### Teaching Point

Retrieval selects evidence; the generation model turns evidence into a useful
answer. Returning raw search hits is search, not RAG.

### Verification

- `query()` never bypasses generation.
- Citations match retrieved metadata.
- No-context generation abstains.
- The room-change answer says Auditorium B, not Room 204.

## Phase 6 — API and CLI

### Files

- `src/ask_summit/api/main.py`
- `src/ask_summit/cli.py`

### Implement

- Complete `POST /ask`.
- Add CLI commands for `index`, `ask`, and `evaluate`.
- Keep API and CLI free of retrieval or generation logic.

### Verification

- Blank questions return validation errors.
- `/health` returns successfully.
- `/ask` returns answer, citations, and grounded status.
- Provider failures are distinguishable from valid abstentions.

## Phase 7 — Evaluation

### Files

- `data/evaluation/questions.json`
- `tests/evaluation/test_questions.py`

### Implement

- Run every prepared question.
- Record expected-source retrieval.
- Check required and forbidden facts.
- Tune `RETRIEVAL_MIN_SCORE` from observed scores.

### Teaching Point

The threshold is an evaluated parameter, not a magic constant. RAG quality
requires retrieval and answer-level tests.

## Optional Phase — Prepared UI

Use FastAPI `/docs` during the core live build. Add a custom UI only if time
remains. It should display answers normally and keep raw retrieval details
behind a development-only inspector.

## Recovery Strategy

If a phase becomes blocked:

1. Explain the failed verification.
2. Do not edit around the acceptance criterion.
3. Switch to the last verified commit.
4. Apply the prepared checkpoint or completed solution locally.
5. Resume at the next teaching boundary.

Keep precomputed embeddings and saved model responses as emergency fallbacks,
but disclose their use if the live provider is unavailable.
