"""Low-level HTTP boundary for the two 4Geeks model endpoints.

Do not add retrieval, prompting, chunking, or Qdrant behavior here.
"""

from __future__ import annotations

import math
import time
from typing import Any

import httpx

from ask_summit.config import Settings

_MAX_RETRIES = 6
_RETRY_STATUS_CODES = {429, 502, 503, 504}


class ProviderError(Exception):
    """Raised when a 4Geeks provider call fails or returns an invalid payload."""


def _auth_headers(settings: Settings) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.four_geeks_api_key}",
        "Content-Type": "application/json",
    }


def _request_error_message(action: str, exc: Exception) -> str:
    return f"{action} failed ({type(exc).__name__})"


def _validate_embedding(values: Any, expected_size: int) -> list[float]:
    if not isinstance(values, list) or not values:
        raise ProviderError("embedding response missing a nonempty embedding list")
    if len(values) != expected_size:
        raise ProviderError(
            f"embedding dimension mismatch: expected {expected_size}, got {len(values)}"
        )
    embedding: list[float] = []
    for value in values:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ProviderError("embedding contains a non-numeric value")
        number = float(value)
        if not math.isfinite(number):
            raise ProviderError("embedding contains a non-finite value")
        embedding.append(number)
    return embedding


def _post_json(
    url: str,
    *,
    settings: Settings,
    payload: dict[str, Any],
    action: str,
) -> dict[str, Any]:
    last_error: Exception | None = None
    for attempt in range(_MAX_RETRIES):
        try:
            response = httpx.post(
                url,
                headers=_auth_headers(settings),
                json=payload,
                timeout=settings.provider_timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            last_error = ProviderError(_request_error_message(f"{action} timed out", exc))
            time.sleep(min(2**attempt, 20))
            continue
        except httpx.HTTPError as exc:
            raise ProviderError(_request_error_message(action, exc)) from exc

        if response.status_code in _RETRY_STATUS_CODES:
            last_error = ProviderError(f"{action} HTTP {response.status_code}")
            retry_after = response.headers.get("Retry-After")
            if retry_after and retry_after.isdigit():
                time.sleep(min(int(retry_after), 60))
            else:
                time.sleep(min(2**attempt, 20))
            continue
        if response.status_code >= 400:
            raise ProviderError(f"{action} HTTP {response.status_code}")

        try:
            body = response.json()
        except ValueError as exc:
            raise ProviderError(f"{action} response was not JSON") from exc
        if not isinstance(body, dict):
            raise ProviderError(f"{action} response JSON must be an object")
        return body

    assert last_error is not None
    raise last_error


def embed_text(text: str, settings: Settings) -> list[float]:
    """Return one verified 1024-dimensional embedding."""
    if not text.strip():
        raise ValueError("Cannot embed empty text")
    if not settings.four_geeks_api_key.strip():
        raise ProviderError("FOUR_GEEKS_API_KEY is missing")

    payload = _post_json(
        settings.embedding_url,
        settings=settings,
        payload={"model": settings.embedding_model, "input": text},
        action="embedding",
    )
    data = payload.get("data")
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise ProviderError("embedding response missing data[0].embedding")
    return _validate_embedding(data[0].get("embedding"), settings.embedding_vector_size)


def generate_chat(
    messages: list[dict[str, str]],
    settings: Settings,
) -> str:
    """Return the nonempty assistant content from one chat completion."""
    if not messages:
        raise ValueError("messages must not be empty")
    if not settings.four_geeks_api_key.strip():
        raise ProviderError("FOUR_GEEKS_API_KEY is missing")

    payload = _post_json(
        settings.generation_url,
        settings=settings,
        payload={"model": settings.generation_model, "messages": messages},
        action="generation",
    )
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ProviderError("generation response missing choices[0].message.content")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise ProviderError("generation response missing choices[0].message.content")
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ProviderError("generation response content was empty")
    return content.strip()
