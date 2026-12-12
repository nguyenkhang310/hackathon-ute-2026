"""Tax-code verification through the public VietQR business lookup (TK, 12/12/2026).

`https://api.vietqr.io/v2/business/{mst}` returns the registered name, address and status
(aggregated from the General Department of Taxation). Code "00" = found, "51" = the tax
code does not exist. Anything else, a timeout or a network error means NOT CHECKED: an
outage must never be reported as "the company does not exist".

Security: fixed host, https, no redirects, 4 s timeout, 20 kB response cap, only the tax
code (public business data) leaves the server, results cached in memory for 6 hours.
Disable with JOB_TAX_LOOKUP=off.
"""

import os
import re
import time
import unicodedata
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import httpx
from pydantic import BaseModel

TAX_CODE = re.compile(r"\d{10}(?:-\d{3})?")
_ENDPOINT = "https://api.vietqr.io/v2/business/{}"
_TTL = 6 * 3600
_MAX_BYTES = 20_000
_CACHE: dict[str, tuple[float, "TaxLookup"]] = {}
_LEGAL_WORDS = re.compile(
    r"\b(?:cong ty|cty|tnhh|trach nhiem huu han|co phan|cp|jsc|mtv|mot thanh vien|"
    r"hai thanh vien|tap doan|tong cong ty|chi nhanh|van phong dai dien|ho kinh doanh|"
    r"doanh nghiep tu nhan|dntn|viet nam|vn|ltd|co|company|corporation|corp|group|"
    # generic descriptors, often abbreviated in posts ("TM DV" vs "Thương mại Dịch vụ")
    r"thuong mai|tm|dich vu|dv|tmdv|san xuat|sx|xuat nhap khau|xnk|dau tu|phat trien|"
    r"giai phap|quoc te)\b"
)

Fetch = Callable[[str], Awaitable[tuple[int, bytes]]]


class TaxLookup(BaseModel):
    tax_code: str
    found: bool
    name: str | None = None
    address: str | None = None
    status: str | None = None
    active: bool = False
    checked_at: str
    source: str = "VietQR – dữ liệu tổng hợp từ Cục Thuế"
    source_url: str = "https://www.vietqr.io/en/business/:taxCode"


def enabled() -> bool:
    return os.getenv("JOB_TAX_LOOKUP", "on").strip().lower() not in {"off", "0", "false", "no"}


async def _http_fetch(url: str) -> tuple[int, bytes]:
    async with httpx.AsyncClient(
        timeout=4.0,
        follow_redirects=False,
        headers={"User-Agent": "ShipCODE-SENTINAL/1.0", "Accept": "application/json"},
    ) as client:
        async with client.stream("GET", url) as response:
            body = b""
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) > _MAX_BYTES:
                    return 0, b""
            return response.status_code, body


async def lookup(tax_code: str, fetch: Fetch | None = None) -> TaxLookup | None:
    """None = not checked (disabled, invalid input, outage). Never raises."""
    if not enabled() or not TAX_CODE.fullmatch(tax_code):
        return None
    cached = _CACHE.get(tax_code)
    if cached and time.monotonic() - cached[0] < _TTL:
        return cached[1]
    try:
        status, body = await (fetch or _http_fetch)(_ENDPOINT.format(tax_code))
        if status != 200 or not body:
            return None
        payload = httpx.Response(200, content=body).json()
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    now = datetime.now(UTC).isoformat(timespec="seconds")
    code = payload.get("code")
    data = payload.get("data")
    if code == "51":
        result = TaxLookup(tax_code=tax_code, found=False, checked_at=now)
    elif code == "00" and isinstance(data, dict):
        state = str(data.get("status") or "")[:200] or None
        result = TaxLookup(
            tax_code=tax_code,
            found=True,
            name=str(data.get("name") or "")[:300] or None,
            address=str(data.get("address") or "")[:300] or None,
            status=state,
            active=bool(state and "đang hoạt động" in state.casefold()),
            checked_at=now,
        )
    else:
        return None  # Rate limit, error or unknown format: not checked, never "not found".
    _CACHE[tax_code] = (time.monotonic(), result)
    return result


def _core(name: str) -> set[str]:
    stripped = unicodedata.normalize("NFD", name.casefold().replace("đ", "d"))
    plain = "".join(c for c in stripped if not unicodedata.combining(c))
    plain = re.sub(r"[^a-z0-9 ]+", " ", plain)
    return {w for w in _LEGAL_WORDS.sub(" ", plain).split() if len(w) > 1}


# "Công ty TNHH ABC tuyển …" / "CÔNG TY CỔ PHẦN XYZ." -> "TNHH ABC" / "CỔ PHẦN XYZ".
# A legal form is required so sentences such as "công ty sẽ giữ…" are not read as names.
_POSTED_COMPANY = re.compile(
    r"(?i)(?:công ty|cty|tổng công ty)\s+"
    r"((?:tnhh|cổ phần|cp|trách nhiệm hữu hạn)[^\n.,;:()]{1,80}?)"
    r"(?=\s+(?:tuyển|cần|thông báo|chuyên|có trụ sở|trụ sở|địa chỉ|tại|mst|mã số|là|đang)\b"
    r"|\s*[\n.,;:()]|\s*$)"
)


def posted_company(text: str) -> str | None:
    """Company name with a legal form written in the post, if any (first one)."""
    match = _POSTED_COMPANY.search(unicodedata.normalize("NFC", text)[:10_000])
    return match.group(1).strip() if match else None


def distinctive(name: str | None) -> bool:
    """True when the name keeps at least one distinctive word after legal/generic words."""
    return bool(name) and bool(_core(name or ""))


def names_match(posted: str, registered: str) -> bool:
    """Distinctive words of the posted name all appear in the registered name."""
    posted_core, registered_core = _core(posted), _core(registered)
    return bool(posted_core) and posted_core <= registered_core
