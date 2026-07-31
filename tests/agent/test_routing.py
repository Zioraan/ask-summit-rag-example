import json
from pathlib import Path

from ask_summit.agent.nodes import classify_request


def test_prepared_questions_route_to_expected_source() -> None:
    path = Path("data/evaluation/agent-routing.json")
    cases = json.loads(path.read_text(encoding="utf-8"))

    for case in cases:
        update = classify_request({"question": case["question"]})
        assert update["intent"] == case["expected_intent"], case["question"]
