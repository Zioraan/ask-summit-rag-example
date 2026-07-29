"""Tests for the explicit 4Geeks HTTP boundary using httpx.MockTransport."""

from __future__ import annotations

import json

import httpx
import pytest

from ask_summit.clients import four_geeks
from ask_summit.clients.four_geeks import ProviderError, embed_text, generate_chat
from ask_summit.config import Settings


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "four_geeks_api_key": "test-key",
        "embedding_url": "https://example.test/v1/embeddings",
        "embedding_model": "test-embed-model",
        "embedding_vector_size": 1024,
        "generation_url": "https://example.test/v1/chat/completions",
        "generation_model": "test-chat-model",
        "provider_timeout_seconds": 5.0,
    }
    base.update(overrides)
    return Settings(**base)


def _patch_post(monkeypatch: pytest.MonkeyPatch, handler: object) -> None:
    transport = httpx.MockTransport(handler)

    def fake_post(url: str, **kwargs: object) -> httpx.Response:
        with httpx.Client(transport=transport) as client:
            return client.post(url, **kwargs)

    monkeypatch.setattr(four_geeks.httpx, "post", fake_post)


def test_embed_text_rejects_empty_before_http(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("HTTP should not be called for empty input")

    _patch_post(monkeypatch, handler)
    with pytest.raises(ValueError, match="empty"):
        embed_text("   ", _settings())


def test_embed_text_parses_mocked_embedding(monkeypatch: pytest.MonkeyPatch) -> None:
    vector = [0.1] * 1024

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://example.test/v1/embeddings"
        assert request.headers["Authorization"] == "Bearer test-key"
        body = json.loads(request.content.decode())
        assert body["model"] == "test-embed-model"
        assert body["input"] == "hello"
        return httpx.Response(200, json={"data": [{"embedding": vector}]})

    _patch_post(monkeypatch, handler)
    result = embed_text("hello", _settings())
    assert len(result) == 1024
    assert result[0] == pytest.approx(0.1)


def test_embed_text_rejects_wrong_dimension(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"embedding": [0.1, 0.2]}]})

    _patch_post(monkeypatch, handler)
    with pytest.raises(ProviderError, match="dimension mismatch"):
        embed_text("hello", _settings())


def test_generate_chat_parses_mocked_content(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://example.test/v1/chat/completions"
        body = json.loads(request.content.decode())
        assert body["model"] == "test-chat-model"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "  grounded answer  "}}]},
        )

    _patch_post(monkeypatch, handler)
    content = generate_chat([{"role": "user", "content": "hi"}], _settings())
    assert content == "grounded answer"
