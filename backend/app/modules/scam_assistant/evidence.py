"""Evidence grounding and a conservative module-output safety net.

This is not TK-01's shared PII service. Real AI calls require the integrator's
mask_text hook. The local guard additionally hides numeric identifiers/secrets
in this module's outward quotes, including during dependency outages.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from urllib.parse import urlsplit, urlunsplit

from app.services.preprocessing.text import redact_labelled_secrets, redact_url_candidates

from .normalization import quote_key

_SECRET = re.compile(
    r"(?i)((?:otp|password|mật\s*khẩu|mat\s*khau|mã\s*pin|ma\s*pin)\s*[:=]\s*)[^\s,;.!?]+"
)
_NUMBERS = re.compile(r"(?<!\w)(?:\+?\d[\d .()\-]{2,}\d)(?!\w)")
_LONG_ALPHANUMERIC = re.compile(r"(?i)\b(?:AIza[\w-]{20,}|gh[pousr]_[\w]{20,}|AKIA[A-Z0-9]{16})\b")
_EMAIL = re.compile(r"(?i)\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b")


def sanitize_url(value: str) -> str:
    try:
        parsed = urlsplit(value if "://" in value else "https://" + value)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return "[LIÊN KẾT ĐÃ CHE]"
        host = parsed.hostname
        if ":" in host:
            host = f"[{host}]"
        if parsed.port:
            host += f":{parsed.port}"
        # Paths may themselves contain account IDs, reset tokens or OTPs.
        path = "/…" if parsed.path not in {"", "/"} else parsed.path
        return urlunsplit((parsed.scheme.lower(), host, path, "", ""))
    except (ValueError, UnicodeError):
        return "[LIÊN KẾT ĐÃ CHE]"


def safety_redact(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if c not in "\u200b\u200c\u200d\u2060\ufeff\u00ad")
    text = redact_url_candidates(text, sanitize_url)
    text = _EMAIL.sub("[EMAIL ĐÃ CHE]", text)
    text = _LONG_ALPHANUMERIC.sub("[BÍ MẬT ĐÃ CHE]", text)
    text = _SECRET.sub(lambda match: match.group(1) + "[ĐÃ CHE]", text)
    text = redact_labelled_secrets(text)
    return _NUMBERS.sub("[SỐ ĐÃ CHE]", text)


def safe_evidence(text: str, masker: Callable[[str], str] | None = None) -> str:
    if masker is not None:
        try:
            masked = masker(text)
            if not isinstance(masked, str):
                return "[BẰNG CHỨNG ĐÃ CHE]"
            text = masked
        except Exception:  # noqa: BLE001 - injected privacy helper must never leak text on failure.
            return "[BẰNG CHỨNG ĐÃ CHE]"
    # Keep a single readable line and cap after redaction, not before it.
    return re.sub(r"\s+", " ", safety_redact(text)).strip()[:320]


def grounded_quote(quote: object, source_text: str) -> str | None:
    if not isinstance(quote, str) or not 6 <= len(quote) <= 320:
        return None
    key = quote_key(quote)
    if len(key.replace(" ", "")) < 4 or key not in quote_key(source_text):
        return None
    return quote.strip()
