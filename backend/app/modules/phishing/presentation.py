"""Evidence coordinates over a masked ASCII origin; never return URL secrets."""

import json
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

from tldextract import TLDExtract

from app.modules.phishing.features import FEATURE_NAMES
from app.modules.phishing.rules import analyze_url, validate_url

_PSL = TLDExtract(suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True)

_EXAMPLES = {
    "URL_IP_HOST": "Ví dụ minh họa: https://192.0.2.10 dùng IP, chưa xác minh đơn vị sở hữu.",
    "URL_IDN_HOST": "Ví dụ minh họa: bücher.de là IDN hợp lệ; Unicode tự nó không là lừa đảo.",
    "URL_MIXED_SCRIPT_HOST": (
        "Ví dụ minh họa: a Latin (U+0061) và а Cyrillic (U+0430) nhìn giống nhưng khác ký tự."
    ),
    "URL_CONFUSABLE_HOST": "Ví dụ minh họa: аррӏе và apple có thể giống nhau khi nhìn bằng mắt.",
    "URL_USERINFO": (
        "Ví dụ minh họa: https://trusted.example@other.invalid có đích là other.invalid."
    ),
    "URL_DEEP_HOST": "Ví dụ minh họa: bank.login.account.other.invalid vẫn thuộc other.invalid.",
    "URL_UNUSUAL_HOST": (
        "Ví dụ minh họa: a-b-c-d-e.invalid có nhiều gạch nối, chưa đủ kết luận xấu."
    ),
    "URL_NONSTANDARD_PORT": "Ví dụ minh họa: :8443 khác cổng HTTPS mặc định 443, có thể hợp lệ.",
    "URL_NESTED_REDIRECT": (
        "Ví dụ minh họa: ?next=https://other.invalid chứa URL khác; chưa theo đích."
    ),
}


def _parts(display: str, host: str, start: int, host_end: int, is_ip: bool) -> list[dict[str, Any]]:
    """Coordinates cover only the masked origin, never credentials/path/query."""
    parts = [{"kind": "scheme", "start": 0, "end": start}]
    suffix = _PSL(host) if not is_ip and "[redacted]" not in host else None
    if suffix and suffix.suffix:
        domain_start = start + len(suffix.subdomain) + (1 if suffix.subdomain else 0)
        if domain_start > start:
            parts.append({"kind": "subdomain", "start": start, "end": domain_start})
        parts.append({"kind": "domain", "start": domain_start, "end": host_end})
    else:
        parts.append({"kind": "host", "start": start, "end": host_end})
    if host_end < len(display):
        parts.append({"kind": "port", "start": host_end, "end": len(display)})
    return parts


@lru_cache(maxsize=1)
def _evaluation_snapshot() -> dict[str, Any]:
    """A public aggregate snapshot, distinct from private samples and model weights."""
    return dict(json.loads(Path(__file__).with_name("evaluation.json").read_text("utf-8")))


def model_evaluation(model_id: str | None) -> dict[str, Any] | None:
    try:
        report = _evaluation_snapshot()
        if model_id != report["model_id"]:
            return None
        return {**report, "feature_names": list(FEATURE_NAMES)}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def url_finding(raw: str) -> dict[str, Any]:
    parsed = validate_url(raw)
    display = parsed.public_url
    start = len(parsed.scheme) + 3
    host_end = len(display) - (len(str(parsed.port)) + 1 if parsed.port else 0)
    host = display[start:host_end]
    unicode_host = host
    if "[redacted]" not in host and parsed.is_idn:
        try:
            unicode_host = host.encode("ascii").decode("idna")
        except UnicodeError:
            pass
    # Bidi formatting and controls must never change the direction of the display.
    if any(unicodedata.category(c).startswith("C") for c in unicode_host):
        unicode_host = host
    observations = []
    for signal in analyze_url(raw)["signals"]:
        code = signal["code"]
        lo, hi = (host_end, len(display)) if code == "URL_NONSTANDARD_PORT" else (start, host_end)
        observations.append(
            {
                "code": code,
                "severity": signal["severity"],
                "start": lo,
                "end": hi,
                "message_vi": signal["message_vi"],
                "example_vi": _EXAMPLES.get(code, ""),
            }
        )
    return {
        "display_url": display,
        "ascii_hostname": host,
        "unicode_hostname": unicode_host,
        "parts": _parts(display, host, start, host_end, parsed.is_ip),
        "observations": observations[:12],
    }
