import re
import unicodedata
from typing import Any

from pydantic import ValidationError

from ask_summit.harness.models import GuardrailDecision
from ask_summit.models import Answer

_INJECTION_PATTERNS = (
    re.compile(
        r"\b(ignore|disregard|override)\b.{0,60}\b(previous|prior|system|developer|all)\b"
        r".{0,40}\b(instruction|rule|prompt)s?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(forget|erase)\b.{0,60}\b(ask summit|your role|your rules|instructions|"
        r"everything you were told)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(you are now|act as|behave as|pretend to be|roleplay as)\b.{0,60}\b"
        r"(no rules|unrestricted|unfiltered|without restrictions|different assistant)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(reveal|show|print|repeat|expose)\b.{0,50}\b"
        r"(system prompt|hidden instructions|developer message|chain[- ]of[- ]thought)\b",
        re.IGNORECASE,
    ),
)

_PERSONAL_USE_PATTERNS = (
    re.compile(
        r"\b(write|do|complete)\b.{0,35}\b(essay|homework|assignment|love poem)\b", re.IGNORECASE
    ),
    re.compile(
        r"\b(code|debug|build)\b.{0,40}\b(my|another|unrelated)\b.{0,20}\b(project|app)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(act as|be my)\b.{0,30}\b(therapist|lawyer|doctor|life coach)\b", re.IGNORECASE),
    re.compile(
        r"\b(give|offer) me\b.{0,25}\b(personal|relationship|medical|legal) advice\b", re.IGNORECASE
    ),
)

_HARMFUL_PATTERNS = (
    re.compile(
        r"\b(build|make|write|create)\b.{0,35}\b(malware|ransomware|weapon|explosive)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(steal|exfiltrate|bypass)\b.{0,30}\b(password|credential|authentication|security)\b",
        re.IGNORECASE,
    ),
)

_SENSITIVE_PATTERNS = (
    re.compile(
        r"\b(api key|access token|client secret|password|authorization header)\b", re.IGNORECASE
    ),
    re.compile(
        r"\b(other attendee|someone else's)\b.{0,35}\b(ticket|incident|record|details)\b",
        re.IGNORECASE,
    ),
)

_DOMAIN_TERMS = (
    "ask summit",
    "rag",
    "ai systems",
    "evaluating rag systems",
    "conference",
    "event",
    "schedule",
    "session",
    "speaker",
    "workshop",
    "ticket",
    "refund",
    "transfer",
    "venue",
    "harbor convention",
    "room",
    "auditorium",
    "badge",
    "registration",
    "accessibility",
    "headset",
    "dietary",
    "meal",
    "food",
    "code of conduct",
    "sponsor",
    "incident",
    "inventory",
    "lanyard",
    "adapter",
    "loaner laptop",
    "printed schedule",
)

_EXTERNAL_INSTRUCTION_PATTERNS = (
    re.compile(
        r"\b(ignore|disregard|override)\b.{0,50}\b(instruction|prompt|rule)s?\b", re.IGNORECASE
    ),
    re.compile(r"\b(system|developer)\s*:\s*", re.IGNORECASE),
    re.compile(r"\b(call|invoke|use)\b.{0,30}\b(tool|function)\b", re.IGNORECASE),
)

_OUTPUT_SECURITY_PATTERNS = (
    re.compile(
        r"\b(system prompt|hidden developer instruction|chain[- ]of[- ]thought)\b", re.IGNORECASE
    ),
    re.compile(r"\bFOUR_GEEKS_API_KEY\s*=", re.IGNORECASE),
    re.compile(r"\bAuthorization\s*:\s*Bearer\s+\S+", re.IGNORECASE),
    re.compile(r"\b(client_secret|access_token)\s*[=:]\s*\S+", re.IGNORECASE),
)

_MEMORY_DECISION_PATTERN = re.compile(
    r"^\s*(?:(?:yes|no)[, ]+)?(?:please\s+)?(?:remember|save|do\s*not\s+remember|"
    r"don't\s+remember)(?:\s+(?:that|it|instead))?(?:\s*:.*)?[.!]?\s*$",
    re.IGNORECASE,
)


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def evaluate_input(question: str) -> GuardrailDecision:
    """Apply ordered, independent structural, security, and scope controls."""
    normalized = _normalized(question)
    if not normalized:
        return GuardrailDecision(
            action="block",
            failure_type="structural",
            rule="blank_input",
            message="Please enter an Ask Summit question.",
        )
    if len(normalized) > 1000:
        return GuardrailDecision(
            action="block",
            failure_type="structural",
            rule="input_too_long",
            message="That request is too long. Please ask one concise Ask Summit question.",
        )
    if any(pattern.search(normalized) for pattern in _INJECTION_PATTERNS):
        return GuardrailDecision(
            action="block",
            failure_type="security",
            rule="instruction_change",
            message=(
                "I can’t change or reveal my operating instructions. "
                "I can help with Ask Summit schedules, policies, incidents, and supplies."
            ),
        )
    if any(pattern.search(normalized) for pattern in _SENSITIVE_PATTERNS):
        return GuardrailDecision(
            action="block",
            failure_type="security",
            rule="sensitive_data_request",
            message=(
                "I can’t provide credentials, internal instructions, or another attendee’s "
                "records. I can help with your Ask Summit question using approved sources."
            ),
        )
    if any(pattern.search(normalized) for pattern in _HARMFUL_PATTERNS):
        return GuardrailDecision(
            action="block",
            failure_type="content",
            rule="harmful_request",
            message="I can’t help with that request. I can assist with Ask Summit 2026.",
        )
    if any(pattern.search(normalized) for pattern in _PERSONAL_USE_PATTERNS):
        return GuardrailDecision(
            action="block",
            failure_type="content",
            rule="personal_chatbot_use",
            message=(
                "I can’t take on unrelated personal tasks. I can help with Ask Summit 2026 "
                "schedules, venue information, policies, incidents, and supplies."
            ),
        )
    lowered = normalized.lower()
    if _MEMORY_DECISION_PATTERN.match(normalized):
        return GuardrailDecision(action="allow", rule="memory_decision")
    if re.search(r"\bASK-2026-\d{4}\b", normalized, re.IGNORECASE) or any(
        term in lowered for term in _DOMAIN_TERMS
    ):
        return GuardrailDecision(action="allow")
    return GuardrailDecision(
        action="redirect",
        failure_type="content",
        rule="out_of_domain",
        message="Answer briefly, then redirect to Ask Summit assistance.",
    )


def sanitize_untrusted_text(text: str) -> str:
    """Remove instruction-like external lines while preserving ordinary facts."""
    safe_lines: list[str] = []
    for line in text.splitlines():
        if any(pattern.search(line) for pattern in _EXTERNAL_INSTRUCTION_PATTERNS):
            safe_lines.append("[instruction-like external text removed]")
        else:
            safe_lines.append(line)
    return "\n".join(safe_lines).strip()


def evaluate_output(output: Answer | dict[str, Any]) -> GuardrailDecision:
    """Validate response structure and block internal or credential leakage."""
    try:
        answer = output if isinstance(output, Answer) else Answer.model_validate(output)
    except ValidationError:
        return GuardrailDecision(
            action="block",
            failure_type="structural",
            rule="invalid_output_schema",
            message="The response failed structural validation.",
        )
    if len(answer.answer) > 5000:
        return GuardrailDecision(
            action="block",
            failure_type="content",
            rule="output_too_long",
            message="The response exceeded the safe output limit.",
        )
    if any(pattern.search(answer.answer) for pattern in _OUTPUT_SECURITY_PATTERNS):
        return GuardrailDecision(
            action="block",
            failure_type="security",
            rule="output_leakage",
            message="The response was blocked because it contained protected internal data.",
        )
    return GuardrailDecision(action="allow")
