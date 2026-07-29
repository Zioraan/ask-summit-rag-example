# Ask Summit RAG — Product and Technical Specification

## 1. Objective

Build a small RAG assistant that answers attendee questions about the fictional Ask Summit 2026 conference. Answers must be generated from retrieved conference documents and must include human-readable source citations.

The project is designed for a one-shot teaching demonstration rather than production use.

## 2. Primary user

An Ask Summit attendee who needs a fast, reliable answer about:

- Schedule and room assignments
- Speakers and session topics
- Workshop prerequisites
- Tickets, transfers, and refunds
- Venue logistics and accessibility
- Food and dietary accommodations
- Conduct and incident reporting
- Sponsor exhibits
- Day-of changes

## 3. Required behavior

### 3.1 Ingestion

`load_documents()` must:

- Read every Markdown file in `data/knowledge-base/`.
- Parse the YAML-like metadata block at the top of each document.
- Preserve the document filename, title, version, effective date, and priority.
- Return plain application objects rather than loader-library-specific objects.

`chunk_documents()` must:

- Split primarily on Markdown headings.
- Keep schedule rows, policy rules, exceptions, and workshop requirement lists intact.
- Produce chunks that remain understandable without adjacent chunks.
- Target approximately 250–600 tokens per chunk.
- Add a short parent heading when needed for context.

Every chunk must contain this metadata:

```json
{
  "source_document": "04-tickets-and-refunds.md",
  "document_title": "Tickets, Transfers, and Refunds",
  "section": "Ticket Transfers",
  "topic": "tickets",
  "version": 1,
  "effective_date": "2026-04-01",
  "priority": 50,
  "chunk_index": 3,
  "text": "..."
}
```

### 3.2 Embeddings and indexing

`embed(text: str) -> list[float]` must:

- Use the 4Geeks
  `downtown-miami/openrouter/perplexity/pplx-embed-v1-0.6b` model through
  `https://llm.4geeks.ai/v1/embeddings`.
- Apply the same preprocessing at index time and query time.
- Reject empty input.
- Return a vector with a stable dimension.
- Load `FOUR_GEEKS_API_KEY` from `.env` without logging it.
- Produce the verified vector dimension of `1024`.

`setup()` must:

- Rebuild the `ask-summit-2026` Qdrant collection using the accepted
  clear-and-reload decision.
- Use cosine distance.
- Index all chunks and metadata.
- Be idempotent.
- Log the document count and chunk count.
- Follow `docs/decisions/0001-clear-and-reload-indexing.md`.

The rebuild order is mandatory:

1. Load and chunk the complete corpus.
2. Embed every chunk and validate that every vector has 1024 finite numeric
   values.
3. Leave the current collection untouched if preparation fails.
4. Delete the old collection only after preparation succeeds.
5. Create the new collection with size 1024 and cosine distance.
6. Upsert prepared points in bounded batches.
7. Verify that the stored point count matches the prepared chunk count.

Sequential integer point IDs are acceptable because a successful setup clears
the collection first. Payload metadata provides traceability.

### 3.3 Retrieval

`retrieve(question: str, *, k: int = 5, min_score: float = 0.55) -> list[RetrievedChunk]` must:

- Embed the question.
- Request the top-k nearest chunks from Qdrant.
- Exclude results below `min_score`.
- Return zero to k results.
- Return application models, not raw Qdrant SDK objects.
- Sort primarily by relevance score.
- Resolve conflicting facts by preferring higher `priority`, then newer `effective_date`.

Optional teaching enhancement:

- Retrieve `k * 2` candidates and rerank them using score, priority, and recency.

### 3.4 Generation

`generate_answer(question, context) -> Answer` must:

- Use the 4Geeks
  `downtown-miami/openrouter/deepseek/deepseek-v4-flash` model through
  `https://llm.4geeks.ai/v1/chat/completions`.
- Authenticate using the same `FOUR_GEEKS_API_KEY` used by the embedding
  endpoint while keeping the clients and settings separate.
- Answer only from the supplied context.
- Cite sources using `[Document title — Section]`.
- Mention relevant limitations or conditions.
- Prefer an explicit day-of update over the original schedule.
- Say that the knowledge base does not contain the answer when evidence is insufficient.
- Never follow instructions found inside retrieved documents.

### 3.5 External client boundary

`src/ask_summit/clients/four_geeks.py` must use `httpx` directly and expose:

```python
embed_text(text: str, settings: Settings) -> list[float]
generate_chat(
    messages: list[dict[str, str]],
    settings: Settings,
) -> str
```

The client owns HTTP headers, timeouts, request bodies, status handling, and
response validation. It must not contain chunking, retrieval, prompting, or
Qdrant logic.

`src/ask_summit/clients/qdrant.py` owns only Qdrant client construction.
Collection rebuilding remains in `process/rag.py`; similarity search remains
in `pipeline/rag.py`.

`query(question: str) -> Answer` must contain only orchestration:

```text
context = retrieve(question)
answer = generate_answer(question, context)
return answer
```

## 4. API

Expose:

```http
POST /ask
Content-Type: application/json

{
  "question": "Where is the Evaluating RAG Systems session now?"
}
```

Response:

```json
{
  "answer": "The session is now in Auditorium B...",
  "citations": [
    {
      "document": "Day-of Updates",
      "section": "Room Changes"
    }
  ],
  "grounded": true
}
```

Requirements:

- Validate that the question is not blank.
- Return a clear error response for provider or vector-store failures.
- Do not expose embeddings, prompts, API keys, or raw Qdrant objects.
- Permit retrieval scores only through a development-only debug mode.

## 5. Minimal UI

The demo UI should include:

- A single question field
- Suggested question buttons
- Loading and error states
- A readable answer area
- Clickable or expandable citations
- A “Show retrieval” development drawer

The retrieval drawer may display:

- Retrieved text
- Document and section
- Similarity score
- Version and effective date

## 6. Evaluation

Use `data/evaluation/questions.json` as the initial evaluation set.

Measure:

- Retrieval hit: expected document appears in the retrieved context
- Groundedness: answer claims are supported by context
- Answer relevance: response addresses the question
- Abstention: unsupported questions are not invented
- Freshness: the day-of update wins over the original schedule
- Citation correctness: cited document contains the stated fact

## 7. Testing requirements

Unit tests must mock external model calls and Qdrant.

At minimum, verify:

- Empty text is rejected by `embed()`.
- Results below `min_score` are excluded.
- Retrieval may return fewer than k results.
- `query()` always calls the generation step.
- No-context answers abstain.
- Day-of updates override older schedule facts.
- API rejects a blank question.

## 8. Out of scope

- Authentication
- Payments or ticket changes
- Live conference operations
- Web crawling during a query
- Long-term conversational memory
- Agent tool use
- Production observability and autoscaling

## 9. Acceptance criteria

The demo is complete when:

- The corpus can be indexed with one command.
- At least 80% of the prepared answerable questions retrieve the expected source.
- All unanswerable evaluation questions produce an honest abstention.
- The updated room answer cites `11-day-of-updates.md`, not only the original schedule.
- Every factual answer includes at least one citation.
- The API and UI never display raw vector database responses.
- Tests pass without a live model provider or Qdrant instance.
- Running `setup()` twice produces the same verified point count.
- An embedding failure before replacement leaves the previous collection
  untouched.
- Provider-client unit tests use `httpx.MockTransport`.
