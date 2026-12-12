"""Deterministic masking of personal data in text (TK-01).

Owner: Trung Khang. Used for logs, stored evidence, entities and, when possible,
text sent to the AI provider. Contract: ``mask_text(text: str) -> str``
(docs/api.md section 2).

Design rules:
- Only the *value* is masked; the keyword around it ("mã OTP", "mật khẩu",
  "chuyển vào tài khoản") is kept, so detectors still see the context.
- Deterministic and idempotent: masking already-masked text changes nothing.
- No network, no I/O. Raw audio/image bytes are NOT covered: this works on text only.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import parse_qsl, urlsplit, urlunsplit

MASK_CHAR = "*"
MASKED_VALUE = "***"

# URL candidates: scheme URLs and bare "www." hosts. Trailing punctuation is trimmed later.
_URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"'`]+")
_URL_TRAILING = ".,;:!?)]}>…"

# "mật khẩu: abc123", "password = x", "pass là y", "mk: z".
_PASSWORD_RE = re.compile(
    r"(?i)(?<!\w)(mật\s*khẩu|mat\s*khau|password|passwd|pwd|pass|mk)"
    r"(\s*(?:là|la|:|=)\s*)"
    r"(\S+)"
)

# "mã OTP là 123456", "OTP: 4821", "mã xác thực 123 456", "mã PIN 1234".
_OTP_RE = re.compile(
    r"(?i)(?<!\w)(otp|mã\s*otp|ma\s*otp|mã\s*xác\s*(?:thực|nhận|minh)|ma\s*xac\s*(?:thuc|nhan|minh)"
    r"|mã\s*pin|ma\s*pin|pin|mã\s*bảo\s*mật|passcode|cvv)"
    r"(\W{0,3}(?:(?:là|la|:|=|-)\s*)?)"
    r"([0-9](?:\s?[0-9]){3,7})(?![0-9*])"  # not glued to an already-masked value
)

_EMAIL_RE = re.compile(r"(?<![\w.+-])([\w.+-])[\w.+-]*@([\w-]+(?:\.[\w-]+)+)")

# Vietnamese phone numbers: 0xxxxxxxxx or +84/84xxxxxxxxx, optional space/dot/dash groups.
_PHONE_RE = re.compile(r"(?<![0-9*])(?:\+84|84|0)(?:[\s.-]?[0-9]){8,10}(?![0-9*])")

# Long digit runs (bank account, card, CCCD): 8-19 digits, optional space/dash groups.
# Dots are not separators here, so amounts like 20.000.000 and IP hosts stay readable.
_ACCOUNT_RE = re.compile(r"(?<![0-9*.,])[0-9](?:[ -]?[0-9]){7,18}(?![0-9*])")
# Base currency unit as a WHOLE word right after the number ("20000000đ", "20000000 đồng").
# Must not match words that merely start with "đ" ("đừng", "đọc"): a fuzz test caught
# "1903456789012 đừng nói" being left unmasked. Multiplier units (triệu, tỷ, k) are not
# accepted: 8+ digits followed by "triệu" is not a plausible amount.
_MONEY_AFTER = re.compile(r"(?i)^\s*(?:đ|₫|d|vnd|vnđ|đồng|dong)(?!\w)")
MAX_AMOUNT_DIGITS = 12  # up to 999 tỷ đồng


def _digits(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


def _keep_ends(digits: str, head: int, tail: int) -> str:
    if len(digits) <= head + tail:
        return MASK_CHAR * len(digits)
    return digits[:head] + MASK_CHAR * (len(digits) - head - tail) + digits[-tail:]


def mask_phone(value: str) -> str:
    """0912345678 -> 091*****78 (keeps the prefix and the last 2 digits)."""
    digits = _digits(value)
    if value.strip().startswith("+"):
        return "+" + _keep_ends(digits, 4, 2)
    return _keep_ends(digits, 3, 2)


def mask_account(value: str) -> str:
    """Bank account/card/CCCD -> only the last 3 digits stay visible."""
    digits = _digits(value)
    return _keep_ends(digits, 0, 3)


def _mask_url(raw: str) -> str:
    """Drop userinfo, mask query values and fragment; keep scheme, host and path."""
    candidate = raw if "://" in raw else "http://" + raw
    try:
        parts = urlsplit(candidate)
        host = parts.hostname or ""
        port = parts.port
    except ValueError:
        return MASKED_VALUE  # Malformed URL: do not echo it back.
    netloc = host + (f":{port}" if port else "")
    query = ""
    if parts.query:
        keys = [key for key, _ in parse_qsl(parts.query, keep_blank_values=True)]
        query = "&".join(f"{key}={MASKED_VALUE}" for key in keys) if keys else MASKED_VALUE
    fragment = MASKED_VALUE if parts.fragment else ""
    masked = urlunsplit((parts.scheme, netloc, parts.path, query, fragment))
    return masked if "://" in raw else masked.split("://", 1)[1]


def _replace_urls(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        raw = match.group(0)
        trimmed = raw.rstrip(_URL_TRAILING)
        return _mask_url(trimmed) + raw[len(trimmed) :]

    return _URL_RE.sub(repl, text)


def _replace_accounts(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        digits = _digits(match.group(0))
        # Amounts never start with 0; CCCD (12 digits) does: "079203001234 đồng" must be masked.
        if (
            not digits.startswith("0")
            and len(digits) <= MAX_AMOUNT_DIGITS
            and _MONEY_AFTER.match(text[match.end() :])
        ):
            return match.group(0)  # Amount of money, not an identifier.
        return mask_account(match.group(0))

    return _ACCOUNT_RE.sub(repl, text)


def mask_text(text: str) -> str:
    """Mask phone, account/card/CCCD numbers, OTP/PIN, passwords, e-mails and URL secrets.

    The order matters: URLs first (so credentials/query never reach the other rules),
    then labelled secrets (password, OTP), then free-standing identifiers.
    """
    if not text:
        return text
    masked = _replace_urls(text)
    masked = _PASSWORD_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}{MASKED_VALUE}", masked)
    masked = _OTP_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{MASK_CHAR * len(_digits(m.group(3)))}", masked
    )
    masked = _EMAIL_RE.sub(lambda m: f"{m.group(1)}***@{m.group(2)}", masked)
    masked = _PHONE_RE.sub(lambda m: mask_phone(m.group(0)), masked)
    return _replace_accounts(masked)


class RedactingFilter(logging.Filter):
    """Safety net for logs: mask PII in the message, its args, tracebacks and stack info.

    Attach to every handler (Long, core logging):
    ``handler.addFilter(RedactingFilter())``. It does not make it acceptable to log
    request bodies or transcripts: the policy is still "do not log them" (D-07).
    """

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except (TypeError, ValueError, KeyError):  # Bad format args must not break logging or leak.
            message = f"{record.msg} [unformattable log args]"
        record.msg = mask_text(str(message))
        record.args = None
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = mask_text(record.exc_text)
        if record.stack_info:
            record.stack_info = mask_text(record.stack_info)
        return True
