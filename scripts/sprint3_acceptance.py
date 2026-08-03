"""Run the local OAuth/MCP authorization matrix without printing credentials."""

from uuid import uuid4

from ask_summit.clients.mcp import (
    MCPAuthorizationError,
    MCPToolGateway,
    OAuthClientCredentials,
)
from ask_summit.config import Settings
from mcps.ask_summit.audit import MCPAuditStore


def _require(name: str, value: str) -> str:
    value = value.strip()
    if not value:
        raise SystemExit(f"Set {name} before running Sprint 3 acceptance.")
    return value


def _gateway(settings: Settings) -> MCPToolGateway:
    return MCPToolGateway(settings, token_provider=OAuthClientCredentials(settings))


def main() -> None:
    base = Settings()
    _require("MCP_AGENT_CLIENT_SECRET", base.mcp_agent_client_secret)
    agent = _gateway(base)
    names = [tool.name for tool in agent.discover_tools()]
    assert {
        "get_incident_status",
        "create_incident",
        "transition_incident_status",
        "inventory_access",
    }.issubset(names)

    read_id = f"acceptance-read-{uuid4()}"
    incident = agent.invoke_tool(
        "get_incident_status",
        {"incident_id": "ASK-2026-1042", "correlation_id": read_id},
    )
    assert incident["ok"] is True
    assert incident["incident"]["status"] == "ready_for_pickup"

    denied_id = f"acceptance-denied-{uuid4()}"
    try:
        agent.invoke_tool(
            "create_incident",
            {
                "category": "demo",
                "summary": "This read-only agent write must be denied",
                "correlation_id": denied_id,
            },
        )
    except MCPAuthorizationError:
        pass
    else:
        raise AssertionError("Agent client unexpectedly received incident write access")

    operator = base.model_copy(
        update={
            "mcp_agent_client_id": "ask-summit-operator",
            "mcp_agent_client_secret": _require(
                "MCP_OPERATOR_CLIENT_SECRET",
                base.mcp_operator_client_secret,
            ),
            "mcp_agent_scopes": (
                "incidents:read incidents:create "
                "incidents:update-status inventory:read"
            ),
        }
    )
    operator_gateway = _gateway(operator)
    operator_gateway.discover_tools()

    create_id = f"acceptance-create-{uuid4()}"
    created = operator_gateway.invoke_tool(
        "create_incident",
        {
            "category": "demo",
            "summary": "Sprint 3 OAuth acceptance incident",
            "priority": "normal",
            "source": "sprint3_acceptance",
            "correlation_id": create_id,
        },
    )
    assert created["ok"] is True
    incident_id = created["incident"]["id"]

    transition_id = f"acceptance-transition-{uuid4()}"
    transitioned = operator_gateway.invoke_tool(
        "transition_incident_status",
        {
            "incident_id": incident_id,
            "status": "acknowledged",
            "correlation_id": transition_id,
        },
    )
    assert transitioned["ok"] is True
    assert transitioned["incident"]["status"] == "acknowledged"

    inventory_id = f"acceptance-inventory-{uuid4()}"
    inventory = operator_gateway.invoke_tool(
        "inventory_access",
        {
            "action": "update",
            "query": "lanyard",
            "correlation_id": inventory_id,
        },
    )
    assert inventory["ok"] is False
    assert inventory["error"]["code"] == "inventory_read_only"

    events = MCPAuditStore(base.mcp_audit_path).list_events()
    by_correlation = {event.correlation_id: event for event in events}
    assert by_correlation[read_id].authorization_outcome == "allowed"
    assert by_correlation[denied_id].result_category == "insufficient_scope"
    assert by_correlation[create_id].client_identity == "ask-summit-operator"
    assert by_correlation[transition_id].result_category == "success"
    assert by_correlation[inventory_id].result_category == "inventory_read_only"

    print("PASS: authenticated discovery and incident read")
    print("PASS: agent incident write denied by scope")
    print(f"PASS: operator created and transitioned {incident_id}")
    print("PASS: inventory mutation explicitly rejected")
    print("PASS: correlated token-free audit records verified")


if __name__ == "__main__":
    main()
