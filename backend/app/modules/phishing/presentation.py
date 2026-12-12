"""Evidence coordinates over a masked ASCII origin; never return URL secrets."""

import unicodedata
from typing import Any

from app.modules.phishing.rules import analyze_url, validate_url

_EXAMPLES = {
    "URL_IP_HOST": "Ví dụ minh họa: https://192.0.2.10 dùng IP, chưa xác minh đơn vị sở hữu.",
    "URL_IDN_HOST": "Ví dụ minh họa: bücher.de là IDN hợp lệ; Unicode tự nó không là lừa đảo.",
    "URL_MIXED_SCRIPT_HOST": (
        "Ví dụ minh họa: chữ а Cyrillic trông giống a Latin nhưng là ký tự khác."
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
        "observations": observations[:12],
    }
