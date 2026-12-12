"""Bounded, offline entity extraction. Raw URL candidates stay in process memory."""

import re
from collections.abc import Iterable
from typing import Any

from app.schemas.analysis import ExtractedEntities

MAX_TEXT_CHARS = 10000
MAX_URLS = 100
_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s<>\"']+", re.IGNORECASE)
_PHONE = re.compile(r"(?<!\w)(?:\+84|0)(?:[ .-]?\d){8,10}(?!\w)")
_ACCOUNT = re.compile(
    r"(?:số\s*tài\s*khoản|tài\s*khoản|stk|account)\s*[:#-]?\s*([0-9][0-9 .-]{6,24}[0-9])",
    re.IGNORECASE,
)


class _PrivateExtractedEntities(ExtractedEntities):
    """Shared schema with raw URLs hidden from repr; no duplicate fields.

    Long owns the base schema. Keep this guard until its urls field itself is
    declared repr=False. Serialization is still internal only.
    """

    def __repr_args__(self) -> Iterable[tuple[str | None, Any]]:
        return [(key, value) for key, value in super().__repr_args__() if key != "urls"]


def _masked_digits(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    # Deliberately discard all digits; no phone/account correlation is needed.
    return "[đã che số]" if digits else ""


def extract_entities(text: str) -> ExtractedEntities:
    """Extract bounded candidates; does not imply URL validity or account ownership.

    Caller must retain URL candidates only in RAM, validate them in the detector,
    and expose sanitized origins, never this object's raw URL list.
    """
    if not isinstance(text, str) or len(text) > MAX_TEXT_CHARS:
        raise ValueError("Nội dung phải là chuỗi tối đa 10000 ký tự.")
    urls = list(
        dict.fromkeys(match.group().rstrip(".,;!?)\u3002") for match in _URL.finditer(text))
    )
    if len(urls) > MAX_URLS:
        raise ValueError("Nội dung vượt giới hạn số URL có thể phân tích.")
    phones = list(dict.fromkeys(_masked_digits(match.group()) for match in _PHONE.finditer(text)))
    accounts = list(
        dict.fromkeys(_masked_digits(match.group(1)) for match in _ACCOUNT.finditer(text))
    )
    return _PrivateExtractedEntities(urls=urls, phones_masked=phones, bank_accounts_masked=accounts)
