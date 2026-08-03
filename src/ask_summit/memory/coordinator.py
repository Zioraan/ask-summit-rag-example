import re

from ask_summit.memory.models import (
    MemoryProposalView,
    TurnPreparation,
)
from ask_summit.memory.policy import classify_decision, find_candidate, proposal_prompt
from ask_summit.memory.store import MemoryStore
from ask_summit.models import Answer


def prepare_turn(question: str, profile_id: str, store: MemoryStore) -> TurnPreparation:
    pending = store.get_pending(profile_id)
    if pending is None:
        return TurnPreparation(
            question=question,
            active_memories=store.list_active(profile_id),
        )

    decision = classify_decision(question)
    store.resolve(pending.proposal_id, decision.outcome, decision.edited_value)
    if decision.outcome in {"approved", "edited"}:
        chosen = decision.edited_value or pending.value
        store.consolidate(pending, chosen)
        response = f"Saved: I will use {chosen.replace('-', ' ')} for this profile."
    elif decision.outcome == "rejected":
        response = "Understood. I did not save that preference."
    else:
        response = "I did not save the pending preference because your response was ambiguous."

    return TurnPreparation(
        question=decision.remainder,
        response=response,
        active_memories=store.list_active(profile_id),
        decision=decision,
    )


def finish_turn(
    *,
    question: str,
    answer: Answer,
    profile_id: str,
    store: MemoryStore,
    allow_proposal: bool = True,
) -> tuple[Answer, MemoryProposalView | None, list[str]]:
    active = store.list_active(profile_id)
    memory_used: list[str] = []
    values = {item.key: item.value for item in active}

    if values.get("response_style") == "concise":
        answer = answer.model_copy(update={"answer": _first_sentences(answer.answer, 2)})
        memory_used.append("response_style")

    proposal_view = None
    if allow_proposal and store.get_pending(profile_id) is None:
        candidate = find_candidate(question)
        if candidate and values.get(candidate.key) != candidate.value:
            proposal = store.create_proposal(profile_id, candidate)
            prompt = proposal_prompt(candidate)
            answer = answer.model_copy(update={"answer": f"{answer.answer.rstrip()}\n\n{prompt}"})
            proposal_view = MemoryProposalView(
                proposal_id=proposal.proposal_id,
                category=proposal.category,
                key=proposal.key,
                value=proposal.value,
                prompt=prompt,
            )

    return answer, proposal_view, memory_used


def _first_sentences(text: str, count: int) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(sentences[:count])
