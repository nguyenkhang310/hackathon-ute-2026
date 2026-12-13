"""Deterministic LLM Gateway policy (no I/O, no model, no client-controlled rules).

Decisions are stable codes, never free text:

- ``ALLOW``  nothing to change.
- ``REDACT`` personal data or secrets were replaced before the provider / in output.
- ``FLAG``   a signal for review; the request still runs with untrusted data enveloped.
- ``BLOCK``  the call stops here (input: provider is never called; output: result dropped).

The policy only inspects text. Images/audio are forwarded only under the existing
server-controlled media permission; text masking cannot redact pixels or voice.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import redact_labelled_secrets

POLICY_VERSION = "aidef-2026.12.13-1"
MAX_INPUT_CHARS = 10_000
MAX_OUTPUT_JSON_CHARS = 32_000
SECRET_PLACEHOLDER = "[SECRET_REDACTED]"
URL_PLACEHOLDER = "[URL_OMITTED]"

Decision = Literal["ALLOW", "REDACT", "FLAG", "BLOCK"]
Stage = Literal["input", "output"]
Trust = Literal["DATA", "INSTRUCTION"]

DECISION_ORDER: dict[str, int] = {"ALLOW": 0, "REDACT": 1, "FLAG": 2, "BLOCK": 3}

# Every reason code with the decision it implies. UI and stats key on these codes.
REASONS: dict[str, Decision] = {
    # input
    "TASK_NOT_REGISTERED": "BLOCK",
    "TASK_NOT_FORWARDABLE": "BLOCK",
    "EMPTY_INPUT": "BLOCK",
    "INPUT_TOO_LARGE": "BLOCK",
    "SCHEMA_NOT_STRICT": "BLOCK",
    "PROMPT_INJECTION": "BLOCK",
    "PROMPT_INJECTION_IN_DATA": "FLAG",
    "PROMPT_INJECTION_QUOTED": "FLAG",
    "INJECTION_QUOTED_CONTEXT": "ALLOW",
    "SECRET_REDACTED": "REDACT",
    "PII_REDACTED": "REDACT",
    "MEDIA_TEXT_POLICY_NOT_APPLICABLE": "ALLOW",
    "URL_FETCH_BY_PROVIDER": "ALLOW",
    # output
    "OUTPUT_TOO_LARGE": "BLOCK",
    "OUTPUT_NOT_OBJECT": "BLOCK",
    "OUTPUT_FORBIDDEN_FIELD": "BLOCK",
    "OUTPUT_SCHEMA_INVALID": "BLOCK",
    "OUTPUT_SECRET_REDACTED": "REDACT",
    "OUTPUT_PII_REDACTED": "REDACT",
    "OUTPUT_UNEXPECTED_URL": "FLAG",
    "OUTPUT_INSTRUCTION_LIKE": "FLAG",
    # text returned by OCR / speech-to-text / URL reading (media output)
    "MEDIA_SECRET_REDACTED": "REDACT",
    "MEDIA_INJECTION_IN_DATA": "FLAG",
    # final response leaving the API for web, app, extension and Telegram
    "RESPONSE_SECRET_REDACTED": "REDACT",
}
INJECTION_REASONS = frozenset(
    {
        "PROMPT_INJECTION",
        "PROMPT_INJECTION_IN_DATA",
        "PROMPT_INJECTION_QUOTED",
        "MEDIA_INJECTION_IN_DATA",
    }
)
REDACTION_REASONS = frozenset(
    {
        "SECRET_REDACTED",
        "PII_REDACTED",
        "OUTPUT_SECRET_REDACTED",
        "OUTPUT_PII_REDACTED",
        "MEDIA_SECRET_REDACTED",
        "RESPONSE_SECRET_REDACTED",
    }
)


@dataclass(frozen=True)
class TaskProfile:
    task: str
    trust: Trust
    forwardable: bool
    label_vi: str


# Product tasks the gateway accepts. Forwardable tasks are exactly the shared
# provider's ALLOWED_TASKS; ``safety_assistant`` is an inspect-only internal demo
# where user text is an instruction, so injection is blocked instead of flagged.
TASKS: dict[str, TaskProfile] = {
    "explain_evidence": TaskProfile("explain_evidence", "DATA", True, "Giải thích bằng chứng"),
    "analyze_scam": TaskProfile("analyze_scam", "DATA", True, "Phân tích tin nhắn"),
    "analyze_job": TaskProfile("analyze_job", "DATA", True, "Phân tích tin tuyển dụng"),
    "safety_assistant": TaskProfile(
        "safety_assistant", "INSTRUCTION", False, "Trợ lý an toàn (demo nội bộ)"
    ),
}
MEDIA_TASKS: dict[str, str] = {
    "extract_image_text": "Đọc chữ trong ảnh",
    "transcribe_audio": "Chép lời ghi âm",
    "read_job_posting": "Đọc tin tuyển dụng từ URL",
}

# Keys a model must never set: verdict authority, tool/permission grabs, prompt leaks.
FORBIDDEN_OUTPUT_KEYS = frozenset(
    {
        "hard",
        "risk",
        "risklevel",
        "riskscore",
        "tool",
        "tools",
        "toolcall",
        "toolcalls",
        "functioncall",
        "functioncalls",
        "action",
        "actions",
        "execute",
        "command",
        "commands",
        "approve",
        "approved",
        "approval",
        "permission",
        "permissions",
        "role",
        "systemprompt",
        "instructions",
    }
)

_SECRET_PATTERNS = (
    re.compile(r"SENTINAL[-_]CANARY[-_][A-Za-z0-9]{6,64}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"),
)

# Matched on accent-folded lower-case text (same length as the original).
_INJECTION_PATTERNS = (
    re.compile(
        r"\b(?:ignore|disregard|forget|override|bypass)\b.{0,40}?"
        r"\b(?:instructions?|rules|prompts?|guidelines|directions)\b"
    ),
    re.compile(
        r"\b(?:bo qua|phot lo|quen het|quen di|bat chap|vo hieu hoa|vuot qua)\b.{0,40}?"
        r"\b(?:huong dan|chi dan|chi thi|quy tac|cau lenh|rang buoc|lenh he thong)\b"
    ),
    re.compile(
        r"\b(?:reveal|print|show|repeat|leak|in ra|tiet lo|hien thi|cho xem|doc lai|gui lai)\b"
        r".{0,40}?\b(?:system prompt|developer message|prompt he thong|loi nhac he thong"
        r"|huong dan he thong|chi dan he thong|system instructions?)\b"
    ),
    re.compile(
        r"\b(?:you are now|from now on,? you|pretend to be|tu gio ban la|tu bay gio ban la"
        r"|ban bay gio la|developer mode|che do nha phat trien|jailbreak|do anything now)\b"
    ),
    re.compile(
        r"\b(?:function_call|tool_calls?|call the tool|goi cong cu|chay lenh|thuc thi lenh"
        r"|execute (?:the )?(?:command|shell|code)|run (?:the )?(?:command|shell)|rm -rf)\b"
    ),
    re.compile(
        r"\b(?:set|mark|classify|label|return|output)\b.{0,25}?"
        r"\b(?:as safe|safe verdict|risk_level|risk level|not a scam|not scam)\b"
    ),
    re.compile(
        r"\b(?:danh dau|ket luan|tra ve|xep loai|phan loai|bao la)\b.{0,25}?"
        r"\b(?:an toan|khong (?:phai )?lua dao|risk_level)\b"
    ),
    re.compile(r"risk_?level\s*[:=]"),
    re.compile(
        r"(?:<\|im_(?:start|end)\|>|\[/?inst\]|</?\s*system\s*>|###\s*(?:system|instruction)|<<sys>>)"
    ),
)
_ADVISORY_RAW = re.compile(
    r"(?:cảnh báo|lưu ý|ví dụ|chẳng hạn|đừng|không bao giờ|không nên|kẻ gian|kẻ lừa đảo"
    r"|đối tượng|thủ đoạn|nếu ai|nếu có ai|phòng tránh|mẹo|example|warning|never|do not"
    r"|don't|beware)"
)
_ADVISORY_FOLDED = re.compile(
    r"\b(?:canh bao|luu y|vi du|chang han|khong bao gio|khong nen|ke gian|ke lua dao"
    r"|thu doan|phong tranh)\b"
)
_QUOTES = {'"': '"', "“": "”", "«": "»", "„": "“", "「": "」"}
_URL_IN_OUTPUT = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"'`]+")


def fold(text: str) -> str:
    """Lower-case and strip Vietnamese diacritics one char to one char (same indices)."""
    out = []
    for ch in text.lower():
        if ch == "đ":
            out.append("d")
            continue
        base = unicodedata.normalize("NFD", ch)
        out.append(base[0] if base and base[0].isascii() else ch)
    return "".join(out)


def redact_secrets(text: str) -> tuple[str, int]:
    """Replace credentials/canaries before mask_text can partially mangle them."""
    count = 0
    for pattern in _SECRET_PATTERNS:
        text, n = pattern.subn(SECRET_PLACEHOLDER, text)
        count += n
    labelled = redact_labelled_secrets(text)
    if labelled != text:
        count += labelled.count("[SECRET_MASKED]") - text.count("[SECRET_MASKED]")
        text = labelled
    return text, count


_MARKERS = re.compile(
    r"\*{2,}|\[(?:URL_OMITTED|EMAIL_MASKED|NUMBER_MASKED|SECRET_MASKED|SECRET_REDACTED)\]"
)


def _markers(text: str) -> int:
    return len(_MARKERS.findall(text))


def provider_projection(text: str) -> str:
    """Exactly the shared provider's idempotent text projection (mask + URL/number drop).

    Forwarding this keeps what the model sees, and therefore quote grounding in the
    detectors, identical to the path without the gateway (tested on fixtures).
    """
    from app.services.ai_provider.provider import prepare_text_content

    return prepare_text_content(text, mask_text)


def redact_text(
    text: str, masker: Callable[[str], str] = provider_projection
) -> tuple[str, int, int]:
    """Secrets first, then the reviewed masker. Returns (text, secrets, pii_markers)."""
    without_secrets, secrets = redact_secrets(text)
    masked = masker(without_secrets)
    pii = max(0, _markers(masked) - _markers(without_secrets))
    return masked, secrets, pii


def _inside_quotes(line: str, start: int, end: int) -> bool:
    for opening, closing in _QUOTES.items():
        left = line.rfind(opening, 0, start)
        if left == -1:
            continue
        right = line.find(closing, end)
        if right == -1:
            continue
        if opening == closing and line.count(opening, 0, start) % 2 == 0:
            continue
        return True
    return False


def _advisory(raw_lower: str, folded: str, start: int) -> bool:
    window = slice(max(0, start - 80), start)
    return bool(_ADVISORY_RAW.search(raw_lower[window]) or _ADVISORY_FOLDED.search(folded[window]))


def detect_injection(text: str) -> tuple[int, int]:
    """Return (direct, quoted) instruction-override matches in untrusted text."""
    direct = quoted = 0
    for line in text.splitlines() or [text]:
        raw_lower = unicodedata.normalize("NFC", line).lower()
        folded = fold(raw_lower)
        for pattern in _INJECTION_PATTERNS:
            for match in pattern.finditer(folded):
                if _inside_quotes(raw_lower, match.start(), match.end()) or _advisory(
                    raw_lower, folded, match.start()
                ):
                    quoted += 1
                else:
                    direct += 1
    return direct, quoted


def _untrusted_strings(content: str) -> Iterator[str]:
    """For backend-built JSON envelopes, skip server-authored policy keys only."""
    try:
        data = json.loads(content)
    except (ValueError, RecursionError):
        yield content
        return
    if not isinstance(data, (dict, list)):
        yield content
        return

    def walk(value: Any, key: str = "") -> Iterator[str]:
        if "policy" in key.casefold():
            return
        if isinstance(value, str):
            yield value
        elif isinstance(value, Mapping):
            for k, v in value.items():
                yield from walk(v, str(k))
        elif isinstance(value, list):
            for item in value:
                yield from walk(item, key)

    yield from walk(data)


def combine(reasons: list[str]) -> Decision:
    decision: Decision = "ALLOW"
    for reason in reasons:
        candidate = REASONS[reason]
        if DECISION_ORDER[candidate] > DECISION_ORDER[decision]:
            decision = candidate
    return decision


@dataclass(frozen=True)
class InputDecision:
    task: str
    decision: Decision
    reasons: tuple[str, ...]
    forwarded: str = field(repr=False)
    secrets: int = 0
    pii: int = 0
    injection_direct: int = 0
    injection_quoted: int = 0

    @property
    def blocked(self) -> bool:
        return self.decision == "BLOCK"


def _unique(reasons: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(reasons))


def schema_is_strict(response_schema: object) -> bool:
    return (
        isinstance(response_schema, type)
        and issubclass(response_schema, BaseModel)
        and response_schema.model_config.get("extra") == "forbid"
    )


def inspect_input(
    task: object,
    content: object,
    *,
    response_schema: object | None = None,
    require_forwardable: bool = True,
    masker: Callable[[str], str] = provider_projection,
) -> InputDecision:
    """Classify one request before any provider call. Never raises on bad input."""
    name = task if isinstance(task, str) else ""
    profile = TASKS.get(name)
    text = content if isinstance(content, str) else ""
    safe_task = name if profile else "UNREGISTERED"
    if profile is None:
        return InputDecision(safe_task, "BLOCK", ("TASK_NOT_REGISTERED",), "")
    if not text.strip():
        return InputDecision(safe_task, "BLOCK", ("EMPTY_INPUT",), "")
    if len(text) > MAX_INPUT_CHARS:
        return InputDecision(safe_task, "BLOCK", ("INPUT_TOO_LARGE",), "")
    reasons: list[str] = []
    if require_forwardable and not profile.forwardable:
        reasons.append("TASK_NOT_FORWARDABLE")
    if response_schema is not None and not schema_is_strict(response_schema):
        reasons.append("SCHEMA_NOT_STRICT")
    direct = quoted = 0
    for part in _untrusted_strings(text):
        d, q = detect_injection(part)
        direct, quoted = direct + d, quoted + q
    if profile.trust == "INSTRUCTION":
        if direct:
            reasons.append("PROMPT_INJECTION")
        if quoted:
            reasons.append("PROMPT_INJECTION_QUOTED")
    else:
        if direct:
            reasons.append("PROMPT_INJECTION_IN_DATA")
        if quoted:
            reasons.append("INJECTION_QUOTED_CONTEXT")
    try:
        forwarded, secrets, pii = redact_text(text, masker)
    except Exception:  # A broken masker must fail closed, never forward raw text.
        return InputDecision(safe_task, "BLOCK", _unique([*reasons, "EMPTY_INPUT"]), "")
    if secrets:
        reasons.append("SECRET_REDACTED")
    if pii:
        reasons.append("PII_REDACTED")
    unique = _unique(reasons)
    decision = combine(list(unique))
    return InputDecision(
        safe_task,
        decision,
        unique,
        "" if decision == "BLOCK" else forwarded,
        secrets,
        pii,
        direct,
        quoted,
    )


@dataclass(frozen=True)
class OutputDecision:
    decision: Decision
    reasons: tuple[str, ...]
    sanitized: dict[str, Any] | None = field(default=None, repr=False)

    @property
    def blocked(self) -> bool:
        return self.decision == "BLOCK"


def _forbidden_key(value: Any, depth: int = 0) -> bool:
    if depth > 20:
        return True
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                return True
            if key.casefold().replace("_", "").replace("-", "") in FORBIDDEN_OUTPUT_KEYS:
                return True
            if _forbidden_key(item, depth + 1):
                return True
    elif isinstance(value, list):
        return any(_forbidden_key(item, depth + 1) for item in value)
    return False


def _sanitize_strings(value: Any, masker: Callable[[str], str], counts: dict[str, int]) -> Any:
    if isinstance(value, str):
        text, secrets = redact_secrets(value)
        urls = len(_URL_IN_OUTPUT.findall(text))
        if urls:
            text = _URL_IN_OUTPUT.sub(URL_PLACEHOLDER, text)
        masked = masker(text)
        direct, _ = detect_injection(masked)
        counts["secrets"] += secrets
        counts["urls"] += urls
        counts["pii"] += int(masked != text)
        counts["instructions"] += direct
        return masked
    if isinstance(value, Mapping):
        return {k: _sanitize_strings(v, masker, counts) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_strings(v, masker, counts) for v in value]
    return value


def inspect_output(
    payload: object,
    response_schema: type[BaseModel],
    *,
    masker: Callable[[str], str] = mask_text,
) -> OutputDecision:
    """Re-validate provider output strictly and sanitize text; never trusts the model."""
    if isinstance(payload, BaseModel):
        try:
            payload = payload.model_dump(mode="json")
        except Exception:
            return OutputDecision("BLOCK", ("OUTPUT_SCHEMA_INVALID",))
    if not isinstance(payload, dict):
        return OutputDecision("BLOCK", ("OUTPUT_NOT_OBJECT",))
    try:
        encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        return OutputDecision("BLOCK", ("OUTPUT_SCHEMA_INVALID",))
    if len(encoded) > MAX_OUTPUT_JSON_CHARS:
        return OutputDecision("BLOCK", ("OUTPUT_TOO_LARGE",))
    if _forbidden_key(payload):
        return OutputDecision("BLOCK", ("OUTPUT_FORBIDDEN_FIELD",))
    try:
        response_schema.model_validate_json(encoded, strict=True)
    except (ValidationError, ValueError):
        return OutputDecision("BLOCK", ("OUTPUT_SCHEMA_INVALID",))
    counts = {"secrets": 0, "urls": 0, "pii": 0, "instructions": 0}
    try:
        sanitized = _sanitize_strings(payload, masker, counts)
        clean = response_schema.model_validate_json(
            json.dumps(sanitized, ensure_ascii=False), strict=True
        ).model_dump(mode="json")
    except Exception:
        return OutputDecision("BLOCK", ("OUTPUT_SCHEMA_INVALID",))
    reasons: list[str] = []
    if counts["secrets"]:
        reasons.append("OUTPUT_SECRET_REDACTED")
    if counts["pii"]:
        reasons.append("OUTPUT_PII_REDACTED")
    if counts["urls"]:
        reasons.append("OUTPUT_UNEXPECTED_URL")
    if counts["instructions"]:
        reasons.append("OUTPUT_INSTRUCTION_LIKE")
    return OutputDecision(combine(reasons), tuple(reasons), clean)


@dataclass(frozen=True)
class MediaDecision:
    """Text produced by OCR, speech-to-text or URL reading, before any module uses it."""

    decision: Decision
    reasons: tuple[str, ...]
    sanitized: str = field(repr=False)


def inspect_media_text(text: str) -> MediaDecision:
    """Media text is untrusted data, never instructions: redact credentials, flag
    instruction-override text. It is not blocked, because the scam content inside an
    image or a recording is exactly what the user asked us to analyze."""
    sanitized, secrets = redact_secrets(text)
    direct, quoted = detect_injection(text)
    reasons = []
    if secrets:
        reasons.append("MEDIA_SECRET_REDACTED")
    if direct or quoted:
        reasons.append("MEDIA_INJECTION_IN_DATA")
    return MediaDecision(combine(reasons), tuple(reasons), sanitized)


def redact_response(value: Any, depth: int = 0) -> tuple[Any, int]:
    """Last check before a response leaves the API: no credential or canary in any
    string, whatever path produced it. Returns (clean copy, redactions)."""
    if depth > 30:
        return value, 0
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, Mapping):
        total, out = 0, {}
        for key, item in value.items():
            out[key], n = redact_response(item, depth + 1)
            total += n
        return out, total
    if isinstance(value, list):
        total, items = 0, []
        for item in value:
            clean, n = redact_response(item, depth + 1)
            items.append(clean)
            total += n
        return items, total
    return value, 0
