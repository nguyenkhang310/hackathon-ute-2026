"""Bounded reputation lookup; never visit the submitted URL or infer safety.

External lookup deliberately accepts public root URLs only. Paths, query strings,
fragments and credentials stay local, even when they appear harmless. The local
registry is an operator-managed list of verified, expiring SHA-256 URL entries,
not an evaluation dataset or an unmoderated community report feed.
"""

import hashlib
import json
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.modules.phishing.rules import _PSL, URLValidationError, validate_url

_ENDPOINT = "https://safebrowsing.googleapis.com/v5/urls:search"
_TYPES = {"MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"}
_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_PRIVACY_NOTE = (
    "Tra cứu ngoài chỉ nhận URL gốc của domain công khai hoặc www; "
    "không subdomain khác, path/query/fragment/userinfo."
)


def _result(
    status: str, provider: str, note: str, types: list[str] | None = None
) -> dict[str, Any]:
    return {
        "status": status,
        "provider": provider,
        "checked_at": datetime.now(UTC).isoformat(),
        "threat_types": types or [],
        "limitations_vi": [note],
    }


def _local_match(raw: str, path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    try:
        if path.stat().st_size > 1_048_576:
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        digest = hashlib.sha256(raw.encode()).hexdigest()
        for item in payload.get("entries", []):
            if not isinstance(item, dict) or item.get("verified") is not True:
                continue
            if item.get("url_sha256") != digest or not item.get("source"):
                continue
            expires = datetime.fromisoformat(item["expires_at"].replace("Z", "+00:00"))
            if expires.tzinfo is None or expires <= datetime.now(UTC):
                continue
            types = sorted(set(item.get("threat_types", [])) & _TYPES)
            if types:
                return _result(
                    "MATCH", "local_verified_registry", "Bản ghi đã xác minh, còn hạn.", types
                )
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
    return None


def _external_root(raw: str) -> str | None:
    parsed = validate_url(raw)
    parts = urlsplit(raw)
    if parsed.has_userinfo or parts.path not in {"", "/"} or parts.query or parts.fragment:
        return None
    if "?" in raw or "#" in raw or parsed.port is not None:
        return None
    if parsed.is_ip:
        # IP-only URLs often name private infrastructure; keep every IP local.
        return None
    host = parsed.hostname
    domain = _PSL(host)
    if not domain.suffix or domain.subdomain not in {"", "www"}:
        return None
    if "." not in host or host.endswith(
        (".local", ".localhost", ".internal", ".invalid", ".example", ".test")
    ):
        return None
    if any(len(label) > 32 or re.search(r"\d{6,}", label) for label in host.split(".")):
        return None
    return f"{parsed.scheme}://{host}/"


async def lookup_url(
    raw: str,
    *,
    api_key: str | None = None,
    local_db_path: Path | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Return MATCH/NO_MATCH/UNAVAILABLE/SKIPPED_SENSITIVE/NOT_CONFIGURED.

    NO_MATCH means only that the enabled source has no current matching record.
    API responses are cached for Google's cacheDuration, including negative hits.
    No caller-controlled endpoint, redirect, response text or key is reflected.
    """
    try:
        validate_url(raw)
    except URLValidationError:
        return _result("UNAVAILABLE", "none", "URL không hợp lệ; không thực hiện tra cứu.")
    path_value = os.getenv("PHISHING_THREAT_DB_PATH")
    path = local_db_path or (Path(path_value) if path_value else None)
    local = _local_match(raw, path)
    if local is not None:
        return local
    key = api_key if api_key is not None else os.getenv("SAFE_BROWSING_API_KEY", "")
    if not key.strip():
        return _result(
            "NOT_CONFIGURED", "google_safe_browsing_v5", "Chưa cấu hình Safe Browsing API key."
        )
    target = _external_root(raw)
    if target is None:
        return _result("SKIPPED_SENSITIVE", "google_safe_browsing_v5", _PRIVACY_NOTE)
    cache_key = (
        hashlib.sha256(key.encode()).hexdigest(),
        hashlib.sha256(target.encode()).hexdigest(),
    )
    cached = _CACHE.get(cache_key)
    if cached is not None and cached[0] > time.monotonic():
        return {
            **cached[1],
            "threat_types": list(cached[1]["threat_types"]),
            "limitations_vi": list(cached[1]["limitations_vi"]),
        }
    now = time.monotonic()
    for old_key in [k for k, value in _CACHE.items() if value[0] <= now]:
        _CACHE.pop(old_key, None)
    if len(_CACHE) >= 512:
        return _result(
            "UNAVAILABLE", "google_safe_browsing_v5", "Bộ nhớ tra cứu đang đầy; thử lại sau."
        )
    owned = client is None
    http = client or httpx.AsyncClient(timeout=3.0, follow_redirects=False, trust_env=False)
    try:
        response = await http.get(
            _ENDPOINT,
            params={"urls": target},
            headers={"X-Goog-Api-Key": key},
            timeout=3.0,
            follow_redirects=False,
        )
        if response.status_code != 200 or len(response.content) > 262_144:
            raise ValueError("Unavailable upstream")
        payload = response.json()
        duration = payload.get("cacheDuration", "")
        if not isinstance(duration, str) or not re.fullmatch(r"\d+(?:\.\d{1,9})?s", duration):
            raise ValueError("Invalid cache duration")
        ttl = float(duration[:-1])
        if not 0 < ttl <= 2_592_000:
            raise ValueError("Invalid cache duration")
        threats = payload.get("threats", [])
        if not isinstance(threats, list):
            raise ValueError("Invalid response")
        types: set[str] = set()
        for item in threats:
            if not isinstance(item, dict) or not isinstance(item.get("url"), str):
                raise ValueError("Unexpected threat URL")
            # Google's result may contain a host-suffix expression of our root.
            matched = urlsplit(item["url"])
            requested = urlsplit(target)
            if (
                matched.scheme != requested.scheme
                or not matched.hostname
                or "." not in matched.hostname
                or matched.path not in {"", "/"}
                or matched.query
                or matched.fragment
                or matched.username
                or matched.port
                or not (
                    requested.hostname == matched.hostname
                    or (requested.hostname or "").endswith("." + matched.hostname)
                )
            ):
                raise ValueError("Unexpected threat expression")
            found = item.get("threatTypes", [])
            if not isinstance(found, list) or not all(isinstance(x, str) for x in found):
                raise ValueError("Invalid threat types")
            types.update(set(found) & _TYPES)
        result = _result(
            "MATCH" if types else "NO_MATCH",
            "google_safe_browsing_v5",
            "Không khớp danh sách không chứng minh URL an toàn. " + _PRIVACY_NOTE,
            sorted(types),
        )
        _CACHE[cache_key] = (time.monotonic() + ttl, result)
        return result
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        return _result(
            "UNAVAILABLE",
            "google_safe_browsing_v5",
            "Dịch vụ danh tiếng không khả dụng; kết quả local vẫn được giữ.",
        )
    finally:
        if owned:
            await http.aclose()
