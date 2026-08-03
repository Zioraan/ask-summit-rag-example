from pathlib import Path

from ask_summit.harness.audit import GuardrailAuditStore
from ask_summit.harness.models import GuardrailDecision


def test_guardrail_audit_records_only_safe_outcomes(tmp_path: Path) -> None:
    store = GuardrailAuditStore(tmp_path / "guardrails.sqlite3")
    store.append(
        run_id="run-1",
        thread_id="thread-1",
        decision=GuardrailDecision(
            action="block",
            failure_type="security",
            rule="instruction_change",
            message="This sensitive response is intentionally not persisted.",
        ),
    )
    store.append(
        run_id="run-2",
        thread_id="thread-2",
        decision=GuardrailDecision(
            action="redirect",
            failure_type="content",
            rule="out_of_domain",
        ),
    )

    events = store.list_events()
    summary = store.summary()

    assert [event.rule for event in events] == ["instruction_change", "out_of_domain"]
    assert summary.total == 2
    assert summary.by_failure_type == {"security": 1, "content": 1}
    assert summary.by_action == {"block": 1, "redirect": 1}
    assert "sensitive response" not in store.path.read_bytes().decode(errors="ignore")
