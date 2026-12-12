"""Standalone text privacy/entities/facts. No dependency on another member's helpers.

Text redaction is conservative and does not claim to remove every form of PII.
Image contents remain unredacted until OCR; external image processing needs opt-in.
"""

import re
import unicodedata
from decimal import Decimal
from urllib.parse import urlsplit, urlunsplit

from app.modules.job_scam.domain import JobFacts
from app.schemas.analysis import ExtractedEntities

# No \b before the scheme: OCR often glues a link to the previous word ("xemtạihttps://").
URLS = re.compile(r"(?i)(?:https?://|\bwww\.)[^\s<>\"'`]+")
# Keep the left boundary: without it the scan restarts at every character of a long word run
# (quadratic, ReDoS). Limitation: a local part glued to the previous word is not masked.
EMAILS = re.compile(r"(?i)(?<![\w.+-])[\w.+-]+@([a-z0-9-]+(?:\.[a-z0-9-]+)+)")
_SECRET_LABEL = r"\b(otp|pin|cvv|mật\s*khẩu|mat\s*khau|password|mã\s*xác\s*thực)"
# A split code ("123 456 789") is masked whole, but never the head of a longer number:
# "OTP: 482913 1903456789012" must not mask "190" and leave the account digits visible.
_SECRETS = re.compile(
    r"(?i)"
    + _SECRET_LABEL
    + r"(\s*(?::|=|\blà\b|\bla\b)\s*)([0-9]{3}(?:\s[0-9]{3})+(?![0-9])|[^\s,;]+)"
)
# Ends on a digit: swallowing the trailing space would glue "***" to the next number.
_SECRET_DIGITS = re.compile(r"(?i)" + _SECRET_LABEL + r"(\s+)([0-9](?:[ -]?[0-9]){2,15}(?![0-9]))")
# Digit-only boundaries ("LH0912345678", "VCB1903456789012" are identifiers too) and no upper
# bound, so two glued numbers are masked as one run instead of being skipped entirely.
_NUMBERS = re.compile(r"(?:\+|(?<![0-9+]))[0-9](?:[ .-]?[0-9]){7,}(?![0-9])")
_MONEY = re.compile(r"(?i)^\s*(?:đ|đồng|dong|vnd|vnđ|₫)(?!\w)")
_COMPANY = re.compile(r"(?im)^\s*(?:công ty|doanh nghiệp|company)\s*:\s*([^\r\n.;]{2,160})")
_TITLE = re.compile(r"(?im)^\s*(?:vị trí|chức danh|job title)\s*:\s*([^\r\n.;]{2,160})")
_APPLICATION = re.compile(r"(?i)(?:ứng tuyển|nộp hồ sơ|đăng ký|apply)\s*(?:tại|qua|ở|:)?\s*$")
_WEBSITE = re.compile(r"(?i)(?:website(?: công ty)?|trang chủ)\s*:\s*$")
_SALARY = re.compile(
    r"(?i)\blương\s*:?\s*(\d{1,6}(?:[.,]\d{1,2})?)\s*"
    r"(?:[-–]\s*(\d{1,6}(?:[.,]\d{1,2})?)\s*)?"
    r"triệu(?:\s*(?:đồng|vnd))?\s*(?:/\s*tháng|mỗi tháng|một tháng)"
)


def _is_amount(raw: str, digits: str, after: str) -> bool:
    """A money amount: currency unit after it, no leading 0 or "+" (phones/CCCD), <= 12 digits."""
    return (
        not raw.startswith("+")
        and not digits.startswith("0")
        and len(digits) <= 12
        and bool(_MONEY.match(after))
    )


def redact_url(value: str) -> str:
    try:
        parts = urlsplit(value if "://" in value else "https://" + value)
        host = parts.hostname
        if parts.scheme not in {"http", "https"} or not host:
            return "[URL đã che]"
        if ":" in host:
            host = "[" + host + "]"
        # Only retain the origin; paths can also contain tokens/identifiers.
        return urlunsplit((parts.scheme, host, "/", "***" if parts.query else "", ""))
    except ValueError:
        return "[URL đã che]"


def mask_text(text: str) -> str:
    text = "".join(
        c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf"
    )
    masked = URLS.sub(lambda m: redact_url(m.group(0)), text)
    masked = EMAILS.sub(lambda m: "***@" + m.group(1).casefold(), masked)
    # Preserve command words after OTP/password; only mask an explicit value.
    masked = _SECRET_DIGITS.sub(lambda m: m.group(1) + m.group(2) + "***", masked)
    masked = _SECRETS.sub(
        lambda m: (
            m.group(0)
            if m.group(3).casefold()
            in {
                "cho",
                "hoặc",
                "hay",
                "và",
                "để",
                "for",
                "or",
                "không",
                "khong",
                "của",
            }
            else m.group(1) + m.group(2) + "***"
        ),
        masked,
    )

    def redact_number(match: re.Match[str]) -> str:
        digits = "".join(c for c in match.group(0) if c.isdigit())
        if _is_amount(match.group(0), digits, masked[match.end() :]):
            return match.group(0)
        return "*" * max(1, len(digits) - 3) + digits[-3:]

    return _NUMBERS.sub(redact_number, masked)


def extract_entities(text: str) -> ExtractedEntities:
    candidates = list(dict.fromkeys(m.group(0).rstrip(".,;:!?)]}") for m in URLS.finditer(text)))
    phones: list[str] = []
    accounts: list[str] = []
    for match in _NUMBERS.finditer(text):
        digits = "".join(c for c in match.group(0) if c.isdigit())
        if _is_amount(match.group(0), digits, text[match.end() :]):
            continue
        bucket = (
            phones
            if (
                digits.startswith("0")
                and len(digits) == 10
                or digits.startswith("84")
                and len(digits) == 11
            )
            else accounts
        )
        bucket.append(mask_text(match.group(0)))
    return ExtractedEntities(
        urls=candidates[:100],
        phones_masked=list(dict.fromkeys(phones))[:100],
        bank_accounts_masked=list(dict.fromkeys(accounts))[:100],
    )


_TAX_CODE = re.compile(
    r"(?i)(?:\bmst\b|mã số thuế|ma so thue|mã số doanh nghiệp|ma so doanh nghiep|tax code)"
    r"\s*(?:là|la|:|：|\.)?\s*(\d{10}(?:-\d{3})?)(?![\d-])"
)


def extract_facts(
    text: str, company_name: str | None = None, job_title: str | None = None
) -> JobFacts:
    company_match, title_match, salary = (
        _COMPANY.search(text),
        _TITLE.search(text),
        _SALARY.search(text),
    )
    minimum = int(Decimal(salary.group(1).replace(",", ".")) * 1_000_000) if salary else None
    maximum = (
        int(Decimal(salary.group(2).replace(",", ".")) * 1_000_000)
        if salary and salary.group(2)
        else minimum
    )
    if minimum is not None and maximum is not None and minimum > maximum:
        minimum, maximum = None, None
    application_urls: list[str] = []
    company_website: str | None = None
    for match in URLS.finditer(text):
        prefix = text[max(0, match.start() - 80) : match.start()]
        if _APPLICATION.search(prefix):
            application_urls.append(match.group(0).rstrip(".,;:!?)]}"))
        if _WEBSITE.search(prefix):
            company_website = match.group(0).rstrip(".,;:!?)]}")
    if not application_urls and len(URLS.sub(" ", text).split()) <= 30:
        # A pasted link or a short chat message with a link: that link is where the user would
        # apply, so it must be compared with the official channels instead of being ignored.
        application_urls = [m.group(0).rstrip(".,;:!?)]}") for m in URLS.finditer(text)]
    return JobFacts(
        company_name=company_name or (company_match.group(1).strip() if company_match else None),
        job_title=job_title or (title_match.group(1).strip() if title_match else None),
        email_domains=list(dict.fromkeys(m.group(1).lower() for m in EMAILS.finditer(text)))[:20],
        application_urls=list(dict.fromkeys(application_urls))[:30],
        company_website=company_website,
        salary_min_vnd=minimum,
        salary_max_vnd=maximum,
        tax_code=tax.group(1) if (tax := _TAX_CODE.search(text)) else None,
    )
