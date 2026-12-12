"""Request-scoped URL relationships and OCR brand cues; no network or history mining."""

from __future__ import annotations

import re
from itertools import combinations
from typing import Any

from app.modules.phishing.rules import _PSL, URLValidationError, validate_url

# Small operator-reviewed catalog, not an exhaustive brand/reputation registry.
# Public domain references, reviewed 12/12/2026; not a live verification service.
# Mentioning a brand is not impersonation; availability does not certify authenticity.
BRANDS = (
    ("Vietcombank", r"\bvietcombank\b", "vietcombank.com.vn"),
    ("BIDV", r"\bbidv\b", "bidv.com.vn"),
    ("MoMo", r"\bmomo\b", "momo.vn"),
)


def request_graph(urls: list[str]) -> dict[str, Any]:
    """Edges prove shared registrable domain only, never common ownership/crime.

    Collapse paths/queries into masked origins before creating public identifiers.
    Do not connect separate users, cases, masked phone numbers or bank accounts.
    """
    nodes: list[dict[str, str]] = []
    groups: dict[str, str] = {}
    seen: set[str] = set()
    for raw in urls[:10]:
        try:
            parsed = validate_url(raw)
        except URLValidationError:
            continue
        origin = parsed.public_url
        # Numeric hostname redaction can collide: omit it rather than fabricate a relation.
        if origin in seen or "[redacted]" in origin:
            continue
        seen.add(origin)
        node_id = f"u{len(nodes)}"
        nodes.append({"id": node_id, "origin": origin})
        domain = _PSL(parsed.hostname).top_domain_under_public_suffix
        if domain and not parsed.is_ip:
            groups[node_id] = domain
    edges = [
        {"source": a, "target": b, "relation": "SAME_REGISTERED_DOMAIN"}
        for a, b in combinations(groups, 2)
        if groups[a] == groups[b]
    ]
    return {"scope": "CURRENT_INPUT", "nodes": nodes, "edges": edges}


def screenshot_cues(text: str | None, urls: list[str], complete: bool) -> dict[str, Any]:
    """Compare actual OCR text to observed URL hosts, not to a claimed logo identity.

    Separate from captions: callers must supply extraction.text, never combined input.
    All mismatches need review; linking news/payment providers is often legitimate.
    """
    observations = []
    for brand, pattern, official in BRANDS:
        if not re.search(pattern, text or "", flags=re.IGNORECASE):
            continue
        domains: set[str] = set()
        for raw in urls[:10]:
            try:
                parsed = validate_url(raw)
            except URLValidationError:
                continue
            domain = _PSL(parsed.hostname).top_domain_under_public_suffix
            if domain and domain != official and "[redacted]" not in parsed.public_url:
                domains.add(parsed.public_url)
        observations.append(
            {
                "brand": brand,
                "official_domain": official,
                "reference_url": f"https://www.{official}/",
                "different_origins": sorted(domains),
            }
        )
    return {
        "basis": "OCR_TEXT_ONLY",
        "credential_prompt": bool(
            re.search(
                r"\b(?:đăng nhập|mật khẩu|otp|login|password)\b",
                text or "",
                re.IGNORECASE,
            )
        ),
        "status": "NEED_REVIEW" if observations else "NO_BRAND_CUE" if text else "UNREADABLE",
        "extraction_complete": complete,
        "logo_authenticity": "UNVERIFIED",
        "observations": observations,
        "limitations_vi": [
            "Chỉ đối chiếu chữ đọc từ ảnh với 3 thương hiệu; OCR có thể sai.",
            "Khác tên miền chưa chứng minh giả mạo. Chưa so ảnh/logo hoặc xác thực website.",
        ],
    }
