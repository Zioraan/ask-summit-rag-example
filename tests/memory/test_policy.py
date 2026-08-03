import pytest

from ask_summit.memory.policy import classify_decision, find_candidate


@pytest.mark.parametrize(
    ("text", "key", "value"),
    [
        ("For Ask Summit, I prefer concise answers.", "response_style", "concise"),
        ("Show me advanced sessions.", "session_level", "advanced"),
        ("Please use 24-hour time.", "time_format", "24-hour"),
    ],
)
def test_only_controlled_preferences_become_candidates(text: str, key: str, value: str) -> None:
    candidate = find_candidate(text)
    assert candidate is not None
    assert candidate.key == key
    assert candidate.value == value


@pytest.mark.parametrize(
    "text",
    [
        "Remember my email zion@example.com and that I prefer concise answers.",
        "My API key is secret and I prefer concise answers.",
        "Remember my accessibility needs.",
        "The incident is ASK-2026-1042.",
        "Thanks, the issue is resolved.",
    ],
)
def test_sensitive_or_non_reusable_content_is_not_a_candidate(text: str) -> None:
    assert find_candidate(text) is None


def test_decisions_are_explicit_and_preserve_a_follow_up_question() -> None:
    approved = classify_decision("Yes, remember that. Where is the keynote?")
    rejected = classify_decision("No, don't remember that.")
    edited = classify_decision("Remember instead: detailed answers.")
    ambiguous = classify_decision("Maybe next time")

    assert approved.outcome == "approved"
    assert approved.remainder == "Where is the keynote?"
    assert rejected.outcome == "rejected"
    assert edited.outcome == "edited"
    assert edited.edited_value == "detailed"
    assert ambiguous.outcome == "ambiguous"


def test_substring_yes_does_not_approve() -> None:
    assert classify_decision("Yesterday was busy").outcome == "ambiguous"
