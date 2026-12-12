"""Offline URL observations. No DNS, HTTP, brand claims or final risk decisions."""

import ipaddress
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit

from tldextract import TLDExtract

MAX_URL_CHARS = 2048
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z")
_INVALID_ESCAPE = re.compile(r"%(?![0-9a-fA-F]{2})")
# Use the packaged PSL snapshot only: no DNS, download, cache or startup fetch.
_PSL = TLDExtract(suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True)


class URLValidationError(ValueError):
    """Safe validation failure; never includes the URL or parser exception."""

    def __init__(self, reason: str = "URL không hợp lệ hoặc không được hỗ trợ."):
        super().__init__(reason)


@dataclass(frozen=True)
class ParsedURL:
    """Private parser result. Sensitive components deliberately excluded from repr."""

    scheme: str
    hostname: str
    port: int | None
    has_userinfo: bool
    is_ip: bool
    is_idn: bool
    query: str = field(repr=False)

    @property
    def public_url(self) -> str:
        host = self.hostname
        # Numeric identifiers can be embedded in DNS labels; avoid reflecting them.
        if not self.is_ip:
            host = re.sub(r"\d{6,}", "[redacted]", host)
        if ":" in host:
            host = f"[{host}]"
        port = f":{self.port}" if self.port is not None else ""
        return f"{self.scheme}://{host}{port}"


def validate_url(raw: str) -> ParsedURL:
    """Validate a bounded HTTP(S) string, without resolving its hostname.

    IDNA uses Python's built-in codec (IDNA 2003), not browser UTS 46. Ambiguous
    numeric IPv4 forms, zone identifiers and encoded host delimiters are rejected.
    """
    if not isinstance(raw, str) or not raw or len(raw) > MAX_URL_CHARS:
        raise URLValidationError()
    if any(c.isspace() or unicodedata.category(c).startswith("C") for c in raw):
        raise URLValidationError()
    if "\\" in raw or _INVALID_ESCAPE.search(raw):
        raise URLValidationError()
    decoded = unquote(raw)
    if "\\" in decoded or any(unicodedata.category(c).startswith("C") for c in decoded):
        raise URLValidationError()
    try:
        parts = urlsplit(raw)
        if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
            raise URLValidationError()
        if parts.netloc.count("@") > 1 or parts.netloc.endswith(":"):
            raise URLValidationError()
        hostport = parts.netloc.rsplit("@", 1)[-1]
        if "[" in hostport or "]" in hostport:
            # urlsplit.hostname can silently ignore text after a closing bracket.
            # Match the whole raw authority so [::1]evil.invalid is not accepted.
            bracketed = re.fullmatch(r"\[([0-9a-fA-F:.]+)\](?::[0-9]+)?", hostport)
            if bracketed is None:
                raise URLValidationError()
            ipaddress.IPv6Address(bracketed.group(1))
        hostname = parts.hostname
        port = parts.port
        if not hostname or "%" in hostname or (port is not None and not 1 <= port <= 65535):
            raise URLValidationError()
        hostname = hostname[:-1] if hostname.endswith(".") else hostname
        if not hostname or hostname.endswith("."):
            raise URLValidationError()
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            address = None
        original_host = hostname
        if address is not None:
            hostname = address.compressed
        else:
            hostname = hostname.encode("idna").decode("ascii").lower()
            labels = hostname.split(".")
            if len(hostname) > 253 or any(not _LABEL.fullmatch(label) for label in labels):
                raise URLValidationError()
            for label in labels:
                if label.startswith("xn--"):
                    if label.encode("ascii").decode("idna").encode("idna").decode("ascii") != label:
                        raise URLValidationError()
            # Browsers may interpret these alternate forms as IPs. Do not guess.
            if all(re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]+)", label) for label in labels):
                raise URLValidationError()
        is_idn = any(ord(c) > 127 for c in original_host) or any(
            label.startswith("xn--") for label in hostname.split(".")
        )
        return ParsedURL(
            scheme=parts.scheme.lower(),
            hostname=hostname,
            port=port,
            has_userinfo="@" in parts.netloc,
            is_ip=address is not None,
            is_idn=is_idn,
            query=parts.query,
        )
    except (ValueError, UnicodeError):
        # Suppress original exceptions: third-party logging must not expose input.
        raise URLValidationError() from None


def _signal(code: str, message: str, evidence: str, severity: str = "low") -> dict[str, Any]:
    return {
        "module": "phishing",
        "code": code,
        "severity": severity,
        "hard": False,
        "message_vi": message,
        "evidence": evidence[:320],
        "source": "rule",
        "confidence": "high",
        "contributors": [],
    }


def unicode_warnings(hostname: str) -> tuple[bool, bool]:
    """Small offline heuristic, not a full Unicode UTS #39 implementation.

    Check each label separately: mixed Latin/Cyrillic/Greek scripts, or a label
    made exclusively from a small set of commonly confused Cyrillic/Greek
    letters. IDN alone is not evidence of impersonating a particular brand.
    """
    try:
        unicode_host = hostname.encode("ascii").decode("idna")
    except UnicodeError:
        return False, False
    lookalikes = set("аесорхуіјѕԁԛӏΑΒΕΖΗΙΚΜΝΟΡΤΥΧαεικνορτυχω")
    mixed = confusable = False
    for label in unicode_host.split("."):
        letters = [c for c in label if c.isalpha()]
        scripts = {
            prefix
            for c in letters
            for prefix in ("LATIN", "CYRILLIC", "GREEK")
            if unicodedata.name(c, "").startswith(prefix)
        }
        mixed |= len(scripts) > 1
        confusable |= (
            bool(letters)
            and any(ord(c) > 127 for c in letters)
            and all(c in lookalikes or c.isascii() for c in letters)
        )
    return mixed, confusable


def analyze_url(raw: str) -> dict[str, Any]:
    """Return observable warnings and a URL origin with sensitive parts omitted.

    Warnings do not establish phishing. No trusted brand/shortener registry is
    available, so no brand or reputation verdict is fabricated.
    """
    parsed = validate_url(raw)
    signals = []
    if parsed.is_ip:
        signals.append(
            _signal(
                "URL_IP_HOST",
                "URL dùng địa chỉ IP thay cho tên miền; hãy xác minh nguồn.",
                f"Đích URL là IP: {parsed.public_url}",
                "medium",
            )
        )
    if parsed.is_idn:
        signals.append(
            _signal(
                "URL_IDN_HOST",
                "Tên miền có Unicode/Punycode; cần kiểm tra cách viết.",
                f"Tên miền IDN chuẩn hóa: {parsed.public_url}",
            )
        )
        mixed, confusable = unicode_warnings(parsed.hostname)
        if mixed or confusable:
            signals.append(
                _signal(
                    "URL_MIXED_SCRIPT_HOST" if mixed else "URL_CONFUSABLE_HOST",
                    "Tên miền trộn bảng chữ Latin/Greek/Cyrillic; ký tự có thể gây nhầm thị giác."
                    if mixed
                    else "Tên miền có ký tự Unicode gần giống chữ Latin; cần đối chiếu.",
                    "Heuristic Unicode offline, không xác minh thương hiệu hay toàn bộ UTS #39.",
                    "medium",
                )
            )
    if parsed.has_userinfo:
        signals.append(
            _signal(
                "URL_USERINFO",
                "URL có phần userinfo trước đích thật, có thể gây nhầm lẫn.",
                "Có thành phần userinfo trước dấu @; đã loại bỏ khỏi hiển thị.",
                "medium",
            )
        )
    labels = parsed.hostname.split(".")
    if not parsed.is_ip:
        domain = _PSL(parsed.hostname)
        # Unknown suffixes (.example/.invalid included) are not ownership claims.
        # Keep the existing structural warning for these names.
        subdomain_depth = (
            (len(domain.subdomain.split(".")) if domain.subdomain else 0)
            if domain.suffix
            else max(0, len(labels) - 2)
        )
    else:
        subdomain_depth = 0
    if subdomain_depth >= 3:
        signals.append(
            _signal(
                "URL_DEEP_HOST",
                "Tên miền có nhiều tầng; cần đọc đúng đích cuối.",
                f"Hostname có {len(labels)} nhãn; PSL offline không xác minh thương hiệu.",
            )
        )
    if not parsed.is_ip and (len(labels) == 1 or parsed.hostname.count("-") >= 4):
        signals.append(
            _signal(
                "URL_UNUSUAL_HOST",
                "Cấu trúc tên miền cần được kiểm tra thêm.",
                "Hostname một nhãn hoặc chứa ít nhất bốn dấu gạch nối.",
            )
        )
    if parsed.port is not None and parsed.port != {"http": 80, "https": 443}[parsed.scheme]:
        signals.append(
            _signal(
                "URL_NONSTANDARD_PORT",
                "URL dùng cổng khác mặc định của giao thức.",
                f"Cổng quan sát được: {parsed.port}.",
            )
        )
    # Decode query once only. Observe the string; never follow the nested URL.
    query_values = parse_qsl(parsed.query, keep_blank_values=True, max_num_fields=MAX_URL_CHARS + 1)
    if any(re.match(r"(?i)^https?://", value.strip()) for _, value in query_values):
        signals.append(
            _signal(
                "URL_NESTED_REDIRECT",
                "Query chứa một URL khác; có thể là tham số chuyển hướng.",
                "Có giá trị tham số bắt đầu bằng HTTP(S); chưa truy cập hay xác minh chuyển hướng.",
            )
        )
    return {"url": parsed.public_url, "signals": signals}
