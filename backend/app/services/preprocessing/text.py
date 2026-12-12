"""Bounded, offline entity extraction. Raw URL candidates stay in process memory."""

import re
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import urlsplit

from tldextract import TLDExtract

from app.schemas.analysis import ExtractedEntities

MAX_TEXT_CHARS = 10000
MAX_URLS = 100
_HOST = r"(?:[^\W_](?:[\w-]{0,61}[^\W_])?\.)+(?:[^\W\d_][\w-]{1,62})"
_URL = re.compile(
    r"(?<![\w@./\\-])(?:[a-z][a-z0-9+.-]*://[^\s<>\"'`]+|"
    + _HOST
    + r"(?![\w.-])(?::\d{1,5})?(?:[/?#][^\s<>\"'`]+)?)",
    re.IGNORECASE,
)
_TRAILING = ".,;!?:)]}\u3002"
# Packaged PSL only: recognizing a link must never perform DNS/HTTP or create a cache.
_PSL = TLDExtract(suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True)
_LABELLED_SECRET = re.compile(
    r"(?i)\b(?:token|password|passwd|api[_-]?key|secret|authorization)"
    r"\s*[:=]\s*(?:bearer\s+)?\S+"
)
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


def redact_url_candidates(text: str, replace: Callable[[str], str]) -> str:
    """Redact URL-shaped text, including unknown suffixes, before AI/output.

    Privacy is deliberately broader than detection. This does not validate or
    visit any candidate; callers decide which safe replacement to expose.
    """

    def substitute(match: re.Match[str]) -> str:
        raw = match.group().rstrip(_TRAILING)
        return replace(raw) + match.group()[len(raw) :]

    return _URL.sub(substitute, text)


def redact_labelled_secrets(text: str) -> str:
    """Defense in depth for labelled secrets, including Authorization: Bearer."""
    return _LABELLED_SECRET.sub("[SECRET_MASKED]", text)


def _link_candidate(raw: str) -> str | None:
    if "://" in raw:
        return raw  # Existing detector remains responsible for strict validation.
    candidate = "https://" + raw
    try:
        parts = urlsplit(candidate)
        host = (parts.hostname or "").encode("idna").decode("ascii").lower()
        if len(raw) > 2048 or (parts.port is not None and not 1 <= parts.port <= 65535):
            return None
        if any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", x) for x in host.split(".")
        ):
            return None
        domain = _PSL(host)
        return candidate if domain.domain and domain.suffix else None
    except (ValueError, UnicodeError):
        return None


def extract_entities(text: str) -> ExtractedEntities:
    """Extract bounded candidates; does not imply URL validity or account ownership.

    Caller must retain URL candidates only in RAM, validate them in the detector,
    and expose sanitized origins, never this object's raw URL list.
    """
    entities, complete = extract_entities_bounded(text)
    if not complete:
        raise ValueError("Nội dung vượt giới hạn số URL có thể phân tích.")
    return entities


def extract_entities_bounded(text: str) -> tuple[ExtractedEntities, bool]:
    """Retain at most MAX_URLS for media; callers must report incomplete coverage.

    This does not relax the text length/type boundary or the strict public helper.
    Raw URL candidates remain internal and need validation/redaction before output.
    """
    if not isinstance(text, str) or len(text) > MAX_TEXT_CHARS:
        raise ValueError("Nội dung phải là chuỗi tối đa 10000 ký tự.")
    # Schemeless public domains receive an internal HTTPS default, not a claim
    # that the site supports HTTPS. Explicit URL requests retain their strict API.
    urls = list(
        dict.fromkeys(
            candidate
            for match in _URL.finditer(text)
            if (candidate := _link_candidate(match.group().rstrip(_TRAILING))) is not None
        )
    )
    complete = len(urls) <= MAX_URLS
    phones = list(dict.fromkeys(_masked_digits(match.group()) for match in _PHONE.finditer(text)))
    accounts = list(
        dict.fromkeys(_masked_digits(match.group(1)) for match in _ACCOUNT.finditer(text))
    )
    return (
        _PrivateExtractedEntities(
            urls=urls[:MAX_URLS], phones_masked=phones, bank_accounts_masked=accounts
        ),
        complete,
    )
