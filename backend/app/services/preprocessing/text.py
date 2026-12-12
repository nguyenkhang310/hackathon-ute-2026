"""Bounded, offline entity extraction. Raw URL candidates stay in process memory."""

from dataclasses import dataclass, field
import re

MAX_TEXT_CHARS = 10000
MAX_URLS = 32
_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s<>\"']+", re.IGNORECASE)
_PHONE = re.compile(r"(?<!\w)(?:\+84|0)(?:[ .-]?\d){8,10}(?!\w)")
_ACCOUNT = re.compile(
    r"(?:số\s*tài\s*khoản|tài\s*khoản|stk|account)\s*[:#-]?\s*([0-9][0-9 .-]{6,24}[0-9])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ExtractedEntities:
    """Helper-only data, not the shared API schema. Never serialize raw urls publicly."""

    urls: list[str] = field(default_factory=list, repr=False)
    phones_masked: list[str] = field(default_factory=list)
    bank_accounts_masked: list[str] = field(default_factory=list)


def _masked_digits(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    # Conservative fallback until TK's mask_text exists: no original digits.
    return "[đã che số]" if digits else ""


def extract_entities(text: str) -> ExtractedEntities:
    """Extract bounded candidates; does not imply URL validity or account ownership.

    Caller must retain URL candidates only in RAM, validate them in the detector,
    and expose sanitized origins, never this object's raw URL list.
    """
    if not isinstance(text, str) or len(text) > MAX_TEXT_CHARS:
        raise ValueError("Nội dung phải là chuỗi tối đa 10000 ký tự.")
    urls = list(dict.fromkeys(match.group().rstrip(".,;!?)\u3002") for match in _URL.finditer(text)))
    if len(urls) > MAX_URLS:
        raise ValueError("Nội dung vượt giới hạn số URL có thể phân tích.")
    phones = list(dict.fromkeys(_masked_digits(match.group()) for match in _PHONE.finditer(text)))
    accounts = list(dict.fromkeys(_masked_digits(match.group(1)) for match in _ACCOUNT.finditer(text)))
    return ExtractedEntities(urls=urls, phones_masked=phones, bank_accounts_masked=accounts)
