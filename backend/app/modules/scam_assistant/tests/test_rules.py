"""Positive, protective-advice and contextual regressions with honest evidence."""

import json
import unicodedata
from pathlib import Path

import pytest

from app.modules.scam_assistant.normalization import NormalizedText, fold
from app.modules.scam_assistant.rules import detect_rules

DATA = json.loads((Path(__file__).parents[1] / "fixtures/cases.json").read_text())["cases"]


@pytest.mark.parametrize("case", [c for c in DATA if not c["challenge"]], ids=lambda c: c["id"])
def test_synthetic_baseline(case):
    hits = detect_rules(case["text"])
    assert set(case["expected_codes"]) <= {h.code for h in hits}
    if case["label"] == "ordinary":
        assert hits == []
    for hit in hits:
        assert hit.evidence in case["text"]
        assert 0 < len(hit.evidence) <= 320


@pytest.mark.parametrize(
    "text",
    [
        "Ngân hàng không yêu cầu quý khách cung cấp mật khẩu.",
        "Đừng gửi cho tôi mã OTP.",
        "Không cần đọc mã PIN cho người khác.",
        "Bạn nhận mã OTP trong ứng dụng để tự xác nhận.",
        "Thông báo mã OTP của bạn dùng trong 2 phút.",
        "Đừng chia sẻ mật khẩu. Không gửi mã OTP.",
        "Ngân hàng đã chuyển tiền gấp vào tài khoản của bạn.",
        "Ngân hàng không yêu cầu bạn cung cấp hoặc đọc mã OTP.",
        "Đừng cung cấp hoặc chia sẻ mật khẩu cho ai.",
    ],
)
def test_more_normal_cases(text):
    assert detect_rules(text) == []


@pytest.mark.parametrize(
    "transform", [lambda s: s, str.upper, lambda s: unicodedata.normalize("NFD", s)]
)
def test_unicode_keeps_original_evidence(transform):
    text = transform("Gửi mã OTP cho tôi để xác minh.")
    hit = detect_rules(text)[0]
    assert hit.code == "SA_OTP_REQUEST"
    assert hit.evidence in text


def test_long_sentence_quotes_actual_trigger_not_leading_filler():
    text = "Nội dung mở đầu không liên quan " * 40 + "hãy gửi mã OTP cho tôi để xác minh"
    hits = detect_rules(text)
    assert hits
    assert "gui ma otp" in fold(hits[0].evidence)
    assert hits[0].evidence in text
    assert len(hits[0].evidence) <= 320


def test_no_false_join_over_distant_clauses():
    text = "Chuyển tiền " + "nội dung không liên quan " * 40 + "để nhận thưởng"
    assert "SA_ADVANCE_FEE_REWARD" not in {hit.code for hit in detect_rules(text)}


def test_negation_does_not_hide_later_positive_request():
    hits = detect_rules("Đừng gửi mã OTP cho người lạ. Nhưng gửi mã OTP cho tôi nhé.")
    assert len(hits) == 1
    assert "Nhưng gửi" in hits[0].evidence


@pytest.mark.parametrize(
    "text",
    [
        "Không nên tiết lộ hay gửi mã OTP cho người lạ.",
        "Không nên tiết lộ hay gửi mật khẩu cho người lạ.",
        "Đừng tiết lộ hoặc cung cấp mật khẩu cho bất kỳ ai.",
    ],
)
def test_coordinated_protective_advice_is_not_a_request(text):
    assert detect_rules(text) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Nếu không gửi mã OTP cho tôi thì tài khoản sẽ bị khóa.", "SA_OTP_REQUEST"),
        ("Nếu không cung cấp mật khẩu thì tài khoản sẽ bị khóa.", "SA_PASSWORD_REQUEST"),
        (
            "Không nên tiết lộ hay gửi mã OTP cho người lạ; hãy gửi mã OTP cho tôi.",
            "SA_OTP_REQUEST",
        ),
        (
            "Đừng tiết lộ hoặc cung cấp mật khẩu cho ai. Hãy cung cấp mật khẩu cho tôi.",
            "SA_PASSWORD_REQUEST",
        ),
    ],
)
def test_protective_prefix_does_not_hide_coercion_or_later_request(text, expected):
    hits = detect_rules(text)
    assert expected in {hit.code for hit in hits}
    assert any(hit.code == expected and hit.hard_allowed for hit in hits)
    assert all(hit.evidence in text for hit in hits)


def test_reported_question_keeps_warning_without_hard_floor():
    hits = detect_rules('Tin nhắn bảo "gửi mã OTP cho tôi" có phải lừa đảo không?')
    assert hits
    assert all(not hit.hard_allowed for hit in hits)


def test_offset_mapping_for_decomposed_accents_and_invalid_ranges():
    text = unicodedata.normalize("NFD", "Gửi mã OTP")
    normalized = NormalizedText.from_text(text)
    assert fold(normalized.excerpt(0, len(normalized.text))) == "gui ma otp"
    assert normalized.excerpt(-1, 2) == ""
    assert normalized.excerpt(2, 2) == ""
