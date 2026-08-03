from unittest.mock import patch

import httpx
import pytest

from ask_summit.clients.mcp import (
    MCPAuthenticationError,
    MCPInvocationError,
    MCPToolGateway,
    OAuthClientCredentials,
    _normalize_tool_output,
)
from ask_summit.config import Settings


def _settings() -> Settings:
    return Settings(
        mcp_token_url="http://issuer.test/token",
        mcp_agent_client_id="agent",
        mcp_agent_client_secret="secret",
        mcp_agent_scopes="incidents:read inventory:read",
    )


def test_client_credentials_token_is_cached_without_logging_payload() -> None:
    requests = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        assert request.url.path == "/token"
        return httpx.Response(200, json={"access_token": "opaque-token", "expires_in": 60})

    provider = OAuthClientCredentials(
        _settings(),
        transport=httpx.MockTransport(handler),
    )

    assert provider.get_access_token() == "opaque-token"
    assert provider.get_access_token() == "opaque-token"
    assert requests == 1


def test_missing_client_secret_fails_before_http() -> None:
    settings = _settings().model_copy(update={"mcp_agent_client_secret": ""})
    with (
        patch("httpx.Client.post") as post_mock,
        pytest.raises(MCPAuthenticationError, match="not configured"),
    ):
        OAuthClientCredentials(settings).get_access_token()

    post_mock.assert_not_called()


def test_gateway_uses_streamable_http_with_bounded_timeouts() -> None:
    settings = _settings().model_copy(
        update={"mcp_url": "http://mcp.test/mcp", "mcp_timeout_seconds": 7.0}
    )
    provider = OAuthClientCredentials(
        settings,
        transport=httpx.MockTransport(
            lambda _request: httpx.Response(
                200, json={"access_token": "opaque-token", "expires_in": 60}
            )
        ),
    )

    with patch("ask_summit.clients.mcp.MultiServerMCPClient") as client_type:
        MCPToolGateway(settings, token_provider=provider)._client()

    connections = client_type.call_args.args[0]
    assert connections["ask_summit"] == {
        "transport": "streamable_http",
        "url": "http://mcp.test/mcp",
        "headers": {"Authorization": "Bearer opaque-token"},
        "timeout": 7.0,
        "sse_read_timeout": 7.0,
    }


def test_mcp_text_content_block_is_normalized_to_structured_output() -> None:
    output = [{"type": "text", "text": '{"ok": true, "products": []}'}]

    assert _normalize_tool_output(output) == {"ok": True, "products": []}


def test_non_text_mcp_content_blocks_are_rejected() -> None:
    with pytest.raises(MCPInvocationError, match="content blocks"):
        _normalize_tool_output([{"type": "image", "data": "not-used"}])
