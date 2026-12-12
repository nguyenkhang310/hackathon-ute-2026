"""TK-J02: privacy regressions for the Job module's own masking (local.py).

Every case below is synthetic. The named regressions were real leaks found by fuzzing on
2026-12-12; the seeded fuzz keeps that net in the normal test run.
"""

import json
import random
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from app.modules.job_scam.local import extract_entities, extract_facts, mask_text
from app.modules.job_scam.verification import ReferenceCatalog

PHONE, ACCOUNT, CCCD, INTL = "0912345678", "1903456789012", "079203001234", "+84987654321"
LEAK_MARKERS = (PHONE, ACCOUNT, CCCD, "987654321", "u:p@", "t=1", "ung.vien")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Secret value followed by another number: only the secret was masked, the next
        # number lost its first 3 digits to the secret and the rest stayed visible.
        ("OTP: 482913 1903456789012", "OTP: *** **********012"),
        ("Gửi mật khẩu: Abc123 0912345678 nhé", "Gửi mật khẩu: *** *******678 nhé"),
        ("password: 000 0912345678", "password: *** *******678"),
        # The PIN mask swallowed the space and glued "***" to the next number.
        ("PIN 000 +84987654321", "PIN *** ********321"),
        # A "+84" phone followed by a currency word was kept as a money amount.
        ("Liên hệ +84987654321 VND", "Liên hệ ********321 VND"),
        ("000+84987654321vnđ", "000********321vnđ"),
        # Identifiers glued to letters (common in OCR output) were skipped.
        ("LH0912345678", "LH*******678"),
        ("STK VCB1903456789012", "STK VCB**********012"),
        # Two numbers glued into one run longer than 19 digits were skipped entirely.
        ("0792030012341903456789012", "**********************012"),
        # A link glued to the previous word kept its credentials and query.
        ("xem tạihttps://u:p@a.invalid/x?t=1", "xem tạihttps://a.invalid/?***"),
    ],
)
def test_regression_leaks_found_by_fuzzing(text: str, expected: str) -> None:
    assert mask_text(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mã OTP là 123 456", "Mã OTP là ***"),
        ("OTP: 123 456 789", "OTP: ***"),
        ("PIN là 000 000 000", "PIN là ***"),
        ("mật khẩu: Abc@12345", "mật khẩu: ***"),
        ("CCCD 079203001234 đồng ý", "CCCD *********234 đồng ý"),
        ("STK 1903456789012 đừng nói ai", "STK **********012 đừng nói ai"),
        ("https://u:p@job.example.vn/apply?token=abc#x", "https://job.example.vn/?***"),
        ("Email: ung.vien@gmail.com", "Email: ***@gmail.com"),
    ],
)
def test_secrets_and_identifiers_are_masked(text: str, expected: str) -> None:
    assert mask_text(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Lương 15000000đ/tháng, phí 200.000đ",
        "Chuyển 15.000.000 VND",
        "Lương 8-12 triệu/tháng",
        "Không bao giờ cung cấp mã OTP cho ai",
        "password: hoặc OTP",
    ],
)
def test_amounts_and_context_words_are_kept(text: str) -> None:
    assert mask_text(text) == text


def test_entities_classify_glued_and_international_phones() -> None:
    entities = extract_entities("LH0912345678 hoặc +84987654321 VND, STK VCB1903456789012")
    assert entities.phones_masked == ["*******678", "********321"]
    assert entities.bank_accounts_masked == ["**********012"]


def test_facts_keep_salary_and_email_domain_without_identifiers() -> None:
    facts = extract_facts(
        "Công ty: Mẫu\nVị trí: Kế toán\nLương: 8-12 triệu/tháng\nung.vien@hr.mau.vn"
    )
    assert (facts.salary_min_vnd, facts.salary_max_vnd) == (8_000_000, 12_000_000)
    assert facts.email_domains == ["hr.mau.vn"]


WORDS = [
    "chuyển", "gấp", "triệu", "đừng", "đọc", "nói", "mã", "OTP", "PIN", "CVV", "đồng", "đ",
    "VND", "vnđ", "tài", "khoản", "lương", "phí", "nạp", "mật", "khẩu:", "password:", "là",
    ":", "=", ",", ".", "!", "​", " ", "\n", "tháng", "/tháng", "000", "STK", "LH",
    "VCB", PHONE, ACCOUNT, CCCD, INTL, "https://u:p@a.invalid/x?t=1#f", "ung.vien@gmail.com",
]  # fmt: skip


@pytest.mark.parametrize("seed", range(200))
def test_fuzz_spaced_text_never_leaks_and_masking_is_stable(seed: int) -> None:
    rng = random.Random(90_000 + seed)
    text = " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 60)))
    masked = mask_text(text)
    assert not [m for m in LEAK_MARKERS if m in masked]
    assert mask_text(masked) == masked
    extract_entities(text)
    extract_facts(text)


@pytest.mark.parametrize(
    "text",
    [
        "1" * 50_000 + "*",
        "1 " * 20_000 + "x",
        "OTP " + "1 " * 15_000,
        "PIN " + "1-" * 20_000,
        "a" * 50_000 + "@",
        "a." * 25_000 + "@x",
    ],
    ids=["digits-star", "spaced-digits", "otp-groups", "pin-dashes", "word-at", "dotted-at"],
)
def test_hostile_input_stays_fast(text: str) -> None:
    start = time.perf_counter()
    mask_text(text)
    extract_entities(text)
    assert time.perf_counter() - start < 2.0


# ---- TK-J03 acceptance dataset integrity (labels are PENDING_LONG_REVIEW; no outcome asserts) ----

ACCEPTANCE = Path(__file__).resolve().parents[1] / "fixtures" / "acceptance_v1.json"
KNOWN_CODES = {
    "JOB_UPFRONT_FEE",
    "JOB_TASK_TOPUP",
    "JOB_CREDENTIAL_REQUEST",
    "JOB_PAYMENT_URGENCY",
    "JOB_CHANNEL_PRESSURE",
    "JOB_INCOME_PROMISE",
    "JOB_APPLICATION_DOMAIN_MISMATCH",
    "JOB_CONTACT_DOMAIN_MISMATCH",
    "JOB_OFFICIAL_SALARY_MISMATCH",
}
RISKS = {None, "SAFE", "UNKNOWN", "SUSPICIOUS", "DANGEROUS"}


def _acceptance() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(ACCEPTANCE.read_text(encoding="utf-8"))
    return data


def test_acceptance_cases_are_well_formed_and_synthetic() -> None:
    data = _acceptance()
    assert data["synthetic"] is True and data["review_status"] == "PENDING_LONG_REVIEW"
    cases = data["cases"]
    assert len({c["id"] for c in cases}) == len(cases) >= 30
    for c in cases:
        assert c["label"] in {"scam", "suspicious", "normal", "needs_review"}
        assert set(c["expect_codes"]) | set(c["forbid_codes"]) <= KNOWN_CODES
        assert not set(c["expect_codes"]) & set(c["forbid_codes"])
        assert c["min_risk"] in RISKS and c["max_risk"] in RISKS
        assert set(c["source_refs"]) <= set(data["sources"])
        assert c["label_reason_vi"].strip()
        assert len(c["text"]) <= 10_000
        if c["input_type"] == "image":
            assert (ACCEPTANCE.parent / c["image"]).is_file()


def test_acceptance_cases_use_no_real_third_party_domains() -> None:
    """Fake sites must use the reserved .invalid TLD; only catalog domains may be real."""
    official = {d for p in ReferenceCatalog.load().profiles for d in p.official_domains}
    allowed = official | {"gmail.com"}  # free-mail local parts here are invented
    for c in _acceptance()["cases"]:
        hosts = [m.group(1).lower() for m in re.finditer(r"@([a-z0-9.-]+\.[a-z]{2,})", c["text"])]
        hosts += [urlsplit(u).hostname or "" for u in re.findall(r"https?://[^\s,]+", c["text"])]
        for host in hosts:
            assert host.endswith(".invalid") or any(
                host == d or host.endswith("." + d) for d in allowed
            ), (c["id"], host)


@pytest.mark.parametrize(
    "text",
    [
        "https://a.invalid/job",
        "Link: https://a.invalid/job",
        "Đăng ký nhanh nhé https://a.invalid/job",
    ],
)
def test_pasted_link_in_short_message_is_treated_as_application_link(text: str) -> None:
    assert extract_facts(text).application_urls == ["https://a.invalid/job"]


def test_link_in_long_post_without_apply_wording_is_not_forced_into_application_links() -> None:
    text = (
        "Bài viết chia sẻ kinh nghiệm phỏng vấn "
        + "rất hữu ích cho sinh viên " * 10
        + ("https://blog.example.invalid/bai-viet")
    )
    assert extract_facts(text).application_urls == []
