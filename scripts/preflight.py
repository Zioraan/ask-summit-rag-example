"""Credential-safe environment checks for the Ask Summit live build.

Required checks:

- required environment variables exist without printing their values;
- Docker is available and running;
- Qdrant responds on the configured URL;
- both model IDs appear in the authenticated 4Geeks model list;
- the embedding probe returns exactly 1024 values;
- a minimal generation probe returns nonempty content.

Use ``--online`` so network calls to model providers are explicit.
"""

from __future__ import annotations

import argparse
import math
import shutil
import subprocess
import sys
from typing import Any

import httpx

from ask_summit.config import Settings, get_settings


class PreflightError(Exception):
    """Raised when a preflight check fails."""


def _ok(label: str) -> None:
    print(f"[ok] {label}")


def _fail(label: str, detail: str) -> None:
    raise PreflightError(f"{label}: {detail}")


def check_required_settings(settings: Settings) -> None:
    """Confirm required settings exist without printing secret values."""
    if not settings.four_geeks_api_key.strip():
        _fail("FOUR_GEEKS_API_KEY", "missing or empty in environment / .env")
    if not settings.embedding_url.strip():
        _fail("EMBEDDING_URL", "missing or empty")
    if not settings.generation_url.strip():
        _fail("GENERATION_URL", "missing or empty")
    if not settings.qdrant_url.strip():
        _fail("QDRANT_URL", "missing or empty")
    if settings.embedding_vector_size != 1024:
        _fail(
            "EMBEDDING_VECTOR_SIZE",
            f"expected 1024, found {settings.embedding_vector_size}",
        )
    _ok("required settings present (values not shown)")


def check_docker() -> None:
    """Confirm Docker CLI is available and the daemon responds."""
    if shutil.which("docker") is None:
        _fail("docker", "Docker CLI not found on PATH")
    result = subprocess.run(
        ["docker", "info"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        _fail("docker", "Docker daemon is not running or not reachable")
    _ok("Docker available and running")


def check_qdrant(settings: Settings) -> None:
    """Confirm Qdrant answers on the configured URL."""
    url = settings.qdrant_url.rstrip("/") + "/readyz"
    headers: dict[str, str] = {}
    if settings.qdrant_api_key:
        headers["api-key"] = settings.qdrant_api_key
    try:
        response = httpx.get(url, headers=headers, timeout=10.0)
    except httpx.HTTPError as exc:
        _fail("qdrant", f"request failed ({type(exc).__name__})")
    if response.status_code >= 400:
        _fail("qdrant", f"HTTP {response.status_code} from {url}")
    _ok("Qdrant ready at configured URL")


def _auth_headers(settings: Settings) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.four_geeks_api_key}",
        "Content-Type": "application/json",
    }


def _model_ids(payload: Any) -> set[str]:
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list):
        return set()
    ids: set[str] = set()
    for item in data:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            ids.add(item["id"])
    return ids


def check_models(settings: Settings) -> None:
    """Confirm both configured model IDs appear in the provider model list."""
    try:
        response = httpx.get(
            settings.four_geeks_models_url,
            headers=_auth_headers(settings),
            timeout=settings.provider_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        _fail("models", f"request failed ({type(exc).__name__})")
    if response.status_code >= 400:
        _fail("models", f"HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError:
        _fail("models", "response was not JSON")
    ids = _model_ids(payload)
    missing = [
        model
        for model in (settings.embedding_model, settings.generation_model)
        if model not in ids
    ]
    if missing:
        _fail("models", f"configured model(s) not listed: {', '.join(missing)}")
    _ok("embedding and generation models listed by provider")


def check_embedding_probe(settings: Settings) -> None:
    """Send one embedding request and verify dimension 1024."""
    try:
        response = httpx.post(
            settings.embedding_url,
            headers=_auth_headers(settings),
            json={
                "model": settings.embedding_model,
                "input": "Ask Summit preflight probe",
            },
            timeout=settings.provider_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        _fail("embedding", f"request failed ({type(exc).__name__})")
    if response.status_code >= 400:
        _fail("embedding", f"HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError:
        _fail("embedding", "response was not JSON")
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list) or not data:
        _fail("embedding", "missing data[0].embedding")
    embedding = data[0].get("embedding") if isinstance(data[0], dict) else None
    if not isinstance(embedding, list) or not embedding:
        _fail("embedding", "embedding must be a nonempty list")
    if len(embedding) != 1024:
        _fail("embedding", f"expected dimension 1024, got {len(embedding)}")
    if not all(isinstance(value, (int, float)) and math.isfinite(float(value)) for value in embedding):
        _fail("embedding", "embedding contains non-finite or non-numeric values")
    _ok("embedding probe returned 1024 finite values")


def check_generation_probe(settings: Settings) -> None:
    """Send one tiny chat completion and require nonempty content."""
    try:
        response = httpx.post(
            settings.generation_url,
            headers=_auth_headers(settings),
            json={
                "model": settings.generation_model,
                "messages": [
                    {
                        "role": "user",
                        "content": "Reply with the single word ready.",
                    }
                ],
            },
            timeout=settings.provider_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        _fail("generation", f"request failed ({type(exc).__name__})")
    if response.status_code >= 400:
        _fail("generation", f"HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError:
        _fail("generation", "response was not JSON")
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not isinstance(choices, list) or not choices:
        _fail("generation", "missing choices[0].message.content")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        _fail("generation", "assistant content was empty")
    _ok("generation probe returned nonempty content")


def run_offline_checks(settings: Settings) -> None:
    check_required_settings(settings)
    check_docker()
    check_qdrant(settings)


def run_online_checks(settings: Settings) -> None:
    check_models(settings)
    check_embedding_probe(settings)
    check_generation_probe(settings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ask Summit credential-safe preflight")
    parser.add_argument(
        "--online",
        action="store_true",
        help="Also probe 4Geeks models, embeddings, and generation",
    )
    args = parser.parse_args(argv)

    try:
        get_settings.cache_clear()
        settings = get_settings()
        print("Ask Summit preflight")
        run_offline_checks(settings)
        if args.online:
            run_online_checks(settings)
        else:
            print("[skip] online provider probes (pass --online to run)")
        print("preflight passed")
        return 0
    except PreflightError as exc:
        print(f"[fail] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
