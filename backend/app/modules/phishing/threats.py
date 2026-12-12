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


def _wire_fields(data: bytes) -> list[tuple[int, int, int | bytes]]:
    """Bounded protobuf wire reader; no code generation or downloaded code.

    urls.search currently returns application/x-protobuf even when JSON is
    requested. Only the documented SearchUrlsResponse/ThreatUrl/Duration fields
    are interpreted. Unknown wire fields are skipped, not used as evidence.
    """
    offset = 0

    def varint() -> int:
        nonlocal offset
        value = 0
        for shift in range(0, 70, 7):
            if offset >= len(data):
                raise ValueError("Truncated protobuf")
            byte = data[offset]
            offset += 1
            value |= (byte & 127) << shift
            if byte < 128:
                if value > 2**64 - 1:
                    raise ValueError("Oversized integer")
                return value
        raise ValueError("Invalid protobuf")

    fields: list[tuple[int, int, int | bytes]] = []
    while offset < len(data):
        if len(fields) >= 4096:
            raise ValueError("Too many fields")
        key = varint()
        number, wire = key >> 3, key & 7
        if number == 0:
            raise ValueError("Invalid field")
        if wire == 0:
            fields.append((number, wire, varint()))
            continue
        size = varint() if wire == 2 else {1: 8, 5: 4}.get(wire)
        if size is None or size > len(data) - offset:
            raise ValueError("Invalid wire size")
        fields.append((number, wire, data[offset : offset + size]))
        offset += size
    return fields


def _protobuf_payload(data: bytes) -> dict[str, Any]:
    # Google API definitions: developers.google.com/safe-browsing/reference/rest/v5/urls/search
    names = {
        1: "MALWARE",
        2: "SOCIAL_ENGINEERING",
        3: "UNWANTED_SOFTWARE",
        4: "POTENTIALLY_HARMFUL_APPLICATION",
    }
    threats: list[dict[str, Any]] = []
    duration = None
    for field, wire, value in _wire_fields(data):
        if field not in {1, 2}:
            continue
        if wire != 2 or not isinstance(value, bytes):
            raise ValueError("Unexpected field type")
        if field == 2:
            if duration is not None:
                raise ValueError("Duplicate duration")
            parts = _wire_fields(value)
            if any(n not in {1, 2} or w != 0 for n, w, _ in parts):
                raise ValueError("Invalid duration")
            if len({n for n, _, _ in parts}) != len(parts):
                raise ValueError("Duplicate duration component")
            values = {n: v for n, _, v in parts}
            seconds, nanos = values.get(1, 0), values.get(2, 0)
            if not isinstance(seconds, int) or not isinstance(nanos, int) or nanos >= 10**9:
                raise ValueError("Invalid duration")
            duration = f"{seconds + nanos / 10**9:.9f}s"
        else:
            urls, enums = [], []
            for n, w, v in _wire_fields(value):
                if n == 1 and w == 2 and isinstance(v, bytes):
                    urls.append(v.decode("utf-8", errors="strict"))
                elif n == 2 and w == 0 and isinstance(v, int):
                    enums.append(v)
                elif n == 2 and w == 2 and isinstance(v, bytes):
                    # ThreatType is a packed enum (values 0..4 fit one byte).
                    if any(e > 127 for e in v):
                        raise ValueError("Unknown threat enum")
                    enums.extend(v)
                elif n in {1, 2}:
                    raise ValueError("Invalid threat field")
            if len(urls) != 1 or not enums or any(e not in names for e in enums):
                raise ValueError("Unknown threat result")
            threats.append({"url": urls[0], "threatTypes": [names[e] for e in enums]})
    if duration is None:
        raise ValueError("Missing duration")
    return {"threats": threats, "cacheDuration": duration}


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
        content_type = response.headers.get("content-type", "").split(";")[0].strip()
        payload = (
            _protobuf_payload(response.content)
            if content_type == "application/x-protobuf"
            else response.json()
        )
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
            requested = urlsplit(target)
            expression = item["url"]
            # Live v5 protobuf returns canonical host/path expressions without a scheme.
            matched = urlsplit(
                expression if "://" in expression else f"{requested.scheme}://{expression}"
            )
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
