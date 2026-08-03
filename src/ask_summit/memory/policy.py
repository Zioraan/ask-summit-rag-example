import re
from dataclasses import dataclass

from ask_summit.memory.models import DecisionResult, MemoryCategory


@dataclass(frozen=True)
class Candidate:
    category: MemoryCategory
    key: str
    value: str
    label: str


_CANDIDATES: tuple[tuple[re.Pattern[str], Candidate], ...] = (
    (
        re.compile(
            r"\b(?:i\s+prefer|please\s+use)\s+(?:a\s+)?concise\s+(?:answers?|responses?)\b",
            re.IGNORECASE,
        ),
        Candidate("response_preference", "response_style", "concise", "concise answers"),
    ),
    (
        re.compile(
            r"\b(?:i\s+prefer|please\s+use)\s+(?:more\s+)?detailed\s+(?:answers?|responses?)\b",
            re.IGNORECASE,
        ),
        Candidate("response_preference", "response_style", "detailed", "detailed answers"),
    ),
    (
        re.compile(
            r"\b(?:i\s+prefer|show\s+me)\s+beginner(?:-friendly)?\s+sessions?\b", re.IGNORECASE
        ),
        Candidate("session_preference", "session_level", "beginner", "beginner-friendly sessions"),
    ),
    (
        re.compile(
            r"\b(?:i\s+prefer|show\s+me)\s+(?:more\s+)?advanced\s+sessions?\b", re.IGNORECASE
        ),
        Candidate("session_preference", "session_level", "advanced", "advanced sessions"),
    ),
    (
        re.compile(
            r"\b(?:i\s+prefer|please\s+use|use)\s+(?:a\s+)?12[- ]hour\s+(?:time|format)\b",
            re.IGNORECASE,
        ),
        Candidate("time_preference", "time_format", "12-hour", "12-hour time"),
    ),
    (
        re.compile(
            r"\b(?:i\s+prefer|please\s+use|use)\s+(?:a\s+)?24[- ]hour\s+(?:time|format)\b",
            re.IGNORECASE,
        ),
        Candidate("time_preference", "time_format", "24-hour", "24-hour time"),
    ),
)

_FORBIDDEN = (
    re.compile(r"\b[A-Z]{3}-\d{4}-\d{3,}\b"),
    re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?:\+?\d[\d ().-]{7,}\d)"),
    re.compile(r"\b(?:api[-_ ]?key|token|password|secret|credit card|address)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:medical|allerg(?:y|ic)|dietary|disability|accessibility|wheelchair)\b", re.IGNORECASE
    ),
)

_APPROVE = re.compile(
    r"^\s*(?:yes[, ]+)?(?:please\s+)?(?:remember|save)(?:\s+that|\s+it)?[.!]?\s*",
    re.IGNORECASE,
)
_REJECT = re.compile(
    r"^\s*(?:no[, ]+)?(?:please\s+)?(?:do\s*not|don't)\s+(?:remember|save)(?:\s+that|\s+it)?[.!]?\s*",
    re.IGNORECASE,
)
_EDIT = re.compile(r"^\s*remember\s+instead\s*:\s*([^.!?]+)[.!]?\s*", re.IGNORECASE)


def find_candidate(text: str) -> Candidate | None:
    """Return a controlled preference only when the turn contains no unsafe data."""
    if any(pattern.search(text) for pattern in _FORBIDDEN):
        return None
    for pattern, candidate in _CANDIDATES:
        if pattern.search(text):
            return candidate
    return None


def classify_decision(text: str) -> DecisionResult:
    """Classify an explicit response to one pending proposal; ambiguity is fail-closed."""
    edit = _EDIT.match(text)
    if edit:
        candidate = find_candidate(f"I prefer {edit.group(1)}")
        if candidate:
            return DecisionResult(
                outcome="edited",
                edited_value=candidate.value,
                remainder=_remainder(text, edit.end()),
            )
        return DecisionResult(outcome="ambiguous", remainder=text.strip())

    reject = _REJECT.match(text)
    if reject:
        return DecisionResult(outcome="rejected", remainder=_remainder(text, reject.end()))

    approve = _APPROVE.match(text)
    if approve:
        return DecisionResult(outcome="approved", remainder=_remainder(text, approve.end()))

    return DecisionResult(outcome="ambiguous", remainder=text.strip())


def _remainder(text: str, start: int) -> str | None:
    remaining = text[start:].strip(" ,;:-")
    return remaining or None


def proposal_prompt(candidate: Candidate) -> str:
    return f"Would you like me to remember that you prefer {candidate.label}?"
