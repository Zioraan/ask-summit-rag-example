from pathlib import Path

from ask_summit.config import Settings


def test_settings_accepts_infrastructure_only_env_keys(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "MCP_AGENT_CLIENT_SECRET=agent-secret\n"
        "MCP_OPERATOR_CLIENT_SECRET=operator-secret\n"
        "KEYCLOAK_ADMIN_PASSWORD=infra-only-secret\n",
        encoding="utf-8",
    )

    settings = Settings(_env_file=env_file)

    assert settings.mcp_agent_client_secret == "agent-secret"
    assert settings.mcp_operator_client_secret == "operator-secret"
    assert "agent-secret" not in repr(settings)
    assert "operator-secret" not in repr(settings)
