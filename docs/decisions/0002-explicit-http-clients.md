# ADR 0002: Explicit HTTP Clients for 4Geeks Models

## Status

Accepted for the live demonstration.

## Context

The embedding and generation services expose OpenAI-compatible LiteLLM routes,
but the learning objective is to show the actual responsibilities and data
flow. A RAG framework would hide request construction, response validation, and
the distinction between embedding and generation.

## Decision

Use `httpx` directly in `src/ask_summit/clients/four_geeks.py`.

Expose two small functions:

```python
embed_text(text: str, settings: Settings) -> list[float]
generate_chat(
    messages: list[dict[str, str]],
    settings: Settings,
) -> str
```

Both functions use `FOUR_GEEKS_API_KEY`, but each reads its own URL and model
setting.

## Embedding Contract

```http
POST https://llm.4geeks.ai/v1/embeddings
Authorization: Bearer <key>
Content-Type: application/json

{
  "model": "downtown-miami/openrouter/perplexity/pplx-embed-v1-0.6b",
  "input": "..."
}
```

Read `data[0].embedding` and verify that it contains 1024 numeric values.

## Generation Contract

```http
POST https://llm.4geeks.ai/v1/chat/completions
Authorization: Bearer <key>
Content-Type: application/json

{
  "model": "downtown-miami/openrouter/deepseek/deepseek-v4-flash",
  "messages": [...]
}
```

Read `choices[0].message.content` and require a nonempty string.

## Error Contract

Translate HTTP, timeout, authentication, rate-limit, and malformed-response
failures into clear application exceptions. Never include the API key,
authorization header, or full embedding array in an exception or log.

## Consequences

- Students can see the provider boundary.
- Tests can use `httpx.MockTransport`.
- Model providers can be replaced without changing RAG orchestration.
- A small amount of response-validation code is required.
