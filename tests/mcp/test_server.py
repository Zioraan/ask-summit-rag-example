import asyncio
from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient
from mcpauth.config import AuthorizationServerMetadata, AuthServerConfig, AuthServerType
from mcpauth.types import AuthInfo

from ask_summit.clients.operations import OperationsClient
from ask_summit.config import Settings
from mcps.ask_summit.audit import MCPAuditStore
from mcps.ask_summit.server import create_app


def _auth_server() -> AuthServerConfig:
    return AuthServerConfig(
        metadata=AuthorizationServerMetadata(
            issuer="https://issuer.test",
            authorization_endpoint="https://issuer.test/authorize",
            token_endpoint="https://issuer.test/token",
            jwks_uri="https://issuer.test/jwks",
            response_types_supported=["code"],
        ),
        type=AuthServerType.OIDC,
    )


def _verify(token: str) -> AuthInfo:
    return AuthInfo(
        token=token,
        issuer="https://issuer.test",
        client_id="protocol-client",
        scopes=["incidents:read", "inventory:read"],
        subject="service-account-protocol-client",
        audience="http://testserver/mcp",
        claims={"azp": "protocol-client"},
    )


def _app(tmp_path: Path):
    return create_app(
        settings=Settings(
            mcp_url="http://testserver/mcp",
            mcp_resource_url="http://testserver/mcp",
            mcp_audit_path=tmp_path / "audit.sqlite3",
        ),
        auth_server_config=_auth_server(),
        verify_access_token=_verify,
        operations_client=Mock(spec=OperationsClient),
        audit_store=MCPAuditStore(tmp_path / "audit.sqlite3"),
    )


def test_discovery_requires_bearer_token(tmp_path: Path) -> None:
    app = _app(tmp_path)
    with TestClient(app) as client:
        response = client.post(
            "/mcp",
            headers={"accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
        )

    assert response.status_code == 401
    assert "resource_metadata=" in response.headers["www-authenticate"]


def test_protected_resource_metadata_lists_issuer_and_scopes(tmp_path: Path) -> None:
    app = _app(tmp_path)
    with TestClient(app) as client:
        response = client.get("/.well-known/oauth-protected-resource/mcp")

    assert response.status_code == 200
    body = response.json()
    assert body["resource"] == "http://testserver/mcp"
    assert body["authorization_servers"] == ["https://issuer.test"]
    assert set(body["scopes_supported"]) == {
        "incidents:read",
        "incidents:create",
        "incidents:update-status",
        "inventory:read",
    }


def test_discovery_publishes_complete_tool_schemas_and_permissions(tmp_path: Path) -> None:
    app = _app(tmp_path)
    tools = asyncio.run(app.state.mcp.list_tools())
    by_name = {tool.name: tool for tool in tools}

    assert set(by_name) == {
        "get_incident_status",
        "create_incident",
        "transition_incident_status",
        "inventory_access",
    }
    for tool in tools:
        assert tool.description
        assert tool.inputSchema["type"] == "object"
        assert tool.outputSchema is not None
        assert tool.meta is not None
        assert tool.meta["security"]["required_scopes"]
        assert tool.meta["errors"]
    assert by_name["inventory_access"].annotations.readOnlyHint is True
    assert "update" in by_name["inventory_access"].inputSchema["properties"]["action"][
        "enum"
    ]
