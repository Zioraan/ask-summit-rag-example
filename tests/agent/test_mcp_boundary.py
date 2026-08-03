from pathlib import Path


def test_agent_has_no_direct_operations_client_dependency() -> None:
    """Sprint 3 requires all company operations to cross the MCP boundary."""
    agent_root = Path("src/ask_summit/agent")
    source = "\n".join(path.read_text() for path in agent_root.glob("*.py"))

    assert "OperationsClient" not in source
    assert "ask_summit.clients.operations" not in source
