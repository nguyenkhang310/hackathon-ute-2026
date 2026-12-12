"""Canonical hostname features; never resolve, fetch, or inspect a webpage."""

import math
import re
from collections import Counter
from urllib.parse import urlsplit, urlunsplit

from tldextract import TLDExtract

from .rules import validate_url

FEATURE_VERSION = "canonical-host-lexical-v2"
FEATURE_NAMES = (
    "log_host_length",
    "host_digit_ratio",
    "host_hyphen_count",
    "host_label_count",
    "subdomain_depth",
    "is_ip",
    "is_idn",
    "host_entropy",
    "host_keyword_count",
    "host_longest_digit_run",
    "host_longest_character_run",
    "host_digit_count",
    "host_letter_ratio",
    "host_vowel_ratio",
    "host_max_label_length",
    "host_min_label_length",
    "host_numeric_label_count",
    "host_hyphen_label_count",
    "log_registered_domain_length",
    "registered_label_length",
    "suffix_length",
)
_PSL = TLDExtract(suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True)
_KEYWORDS = (
    "login",
    "signin",
    "verify",
    "secure",
    "account",
    "update",
    "password",
    "wallet",
    "payment",
    "bank",
    "confirm",
    "support",
)


def _entropy(value: str) -> float:
    if not value:
        return 0.0
    return -sum((n / len(value)) * math.log2(n / len(value)) for n in Counter(value).values())


def normalize_and_group(raw: str) -> tuple[str, str]:
    """Dedup parser-normalized URLs; group related hosts by offline registrable domain.

    Path/query case and credentials are retained for identity. Fragments do not
    reach an HTTP server and are removed for deduplication, not for inference.
    Returned strings are private training data and must not be logged.
    """
    parsed = validate_url(raw)
    parts = urlsplit(raw)
    host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    port = parsed.port
    authority = host + (
        f":{port}" if port and port != {"http": 80, "https": 443}[parsed.scheme] else ""
    )
    if parsed.has_userinfo:
        authority = parts.netloc.rsplit("@", 1)[0] + "@" + authority
    normalized = urlunsplit((parsed.scheme, authority, parts.path or "/", parts.query, ""))
    suffix = _PSL(parsed.hostname)
    group = suffix.top_domain_under_public_suffix or parsed.hostname
    return normalized, group


def extract_features(raw: str) -> tuple[float, ...]:
    """Exclude scheme/path/query/www collection artifacts from classification.

    Shared validation still checks the full URL. Rules retain full-URL evidence;
    this classifier cannot detect a malicious page on an otherwise benign host.
    """
    parsed = validate_url(raw)
    host = parsed.hostname
    if host.startswith("www."):
        host = host[4:]
    suffix = _PSL(host)
    labels = host.split(".")
    subdomains = len(suffix.subdomain.split(".")) if suffix.subdomain else 0
    if not suffix.suffix:
        subdomains = max(0, len(labels) - 2)
    digits = sum(c.isdigit() for c in host)
    values = (
        math.log1p(len(host)),
        digits / len(host),
        host.count("-"),
        len(labels),
        subdomains,
        int(parsed.is_ip),
        int(parsed.is_idn),
        _entropy(host),
        sum(host.count(word) for word in _KEYWORDS),
        max((len(match[0]) for match in re.finditer(r"\d+", host)), default=0),
        max((len(match[0]) for match in re.finditer(r"(.)\1*", host)), default=0),
        digits,
        sum(c.isalpha() for c in host) / len(host),
        sum(c in "aeiou" for c in host) / len(host),
        max(len(label) for label in labels),
        min(len(label) for label in labels),
        sum(label.isdigit() for label in labels),
        sum("-" in label for label in labels),
        math.log1p(len(suffix.top_domain_under_public_suffix or host)),
        len(suffix.domain),
        len(suffix.suffix),
    )
    return tuple(float(value) for value in values)
