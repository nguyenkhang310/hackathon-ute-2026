"""A valid schema is insufficient: quotes, negation, types and privilege matter."""

import json

import pytest
from pydantic import BaseModel

from app.modules.scam_assistant.model_output import (
    InvalidModelOutput,
    parse_observation,
)

from .helpers import observation

TEXT = "Hãy gửi mã OTP cho tôi để xác minh."


@pytest.mark.parametrize("as_json", [False, True])
def test_valid_grounded_response(as_json):
    payload = observation("SA_OTP_REQUEST", TEXT)
    parsed = parse_observation(json.dumps(payload) if as_json else payload, TEXT)
    assert parsed.candidates[0].quote == TEXT
    assert parsed.rejected_count == 0


@pytest.mark.parametrize(
    "payload",
    [
        [],
        None,
        123,
        True,
        "{}",
        "{",
        "```json\n{}\n```",
        {"assessment": "SAFE", "signals": [], "limitations": []},
        {
            "assessment": "no_clear_signals",
            "signals": [],
            "limitations": [],
            "risk_score": 0,
        },
        {
            "assessment": "no_clear_signals",
            "signals": [],
            "limitations": ["unverified_identity"] * 2,
        },
        {"assessment": "has_signals", "signals": [], "limitations": []},
        {"assessment": "no_clear_signals", "signals": [1], "limitations": []},
        {
            "assessment": "insufficient_evidence",
            "signals": [],
            "limitations": ["raw secret from model"],
        },
        '{"assessment":"no_clear_signals","assessment":"has_signals","signals":[],"limitations":[]}',
        '{"assessment":NaN,"signals":[],"limitations":[]}',
        " " * 32_001,
    ],
)
def test_reject_root_schema_or_json(payload):
    with pytest.raises(InvalidModelOutput):
        parse_observation(payload, TEXT)


@pytest.mark.parametrize(
    "field,value",
    [
        ("code", "UNKNOWN"),
        ("confidence", True),
        ("confidence", 0.99),
        ("quote", 123),
        ("quote", "Gửi mã không tồn tại"),
    ],
)
def test_reject_invalid_or_fabricated_signal(field, value):
    payload = observation("SA_OTP_REQUEST", TEXT)
    payload["signals"][0][field] = value
    if field == "quote":
        assert parse_observation(payload, TEXT).rejected_count == 1
    else:
        with pytest.raises(InvalidModelOutput):
            parse_observation(payload, TEXT)


@pytest.mark.parametrize("field", ["hard", "severity", "risk_level", "recommendations", "source"])
def test_model_cannot_assign_server_owned_fields(field):
    payload = observation("SA_OTP_REQUEST", TEXT)
    payload["signals"][0][field] = True
    with pytest.raises(InvalidModelOutput):
        parse_observation(payload, TEXT)


@pytest.mark.parametrize(
    "source,quote,code",
    [
        ("Không gửi mã OTP cho tôi.", "gửi mã OTP cho tôi", "SA_OTP_REQUEST"),
        (
            "Ngân hàng không bao giờ yêu cầu bạn gửi mã OTP.",
            "gửi mã OTP",
            "SA_OTP_REQUEST",
        ),
        ("Đừng cung cấp mật khẩu cho tôi.", "cung cấp mật khẩu", "SA_PASSWORD_REQUEST"),
        (
            "Không chuyển tiền vào tài khoản an toàn.",
            "chuyển tiền vào tài khoản an toàn",
            "SA_TRANSFER_FOR_INVESTIGATION",
        ),
        (
            "Cảnh báo lừa đảo: gửi mã OTP cho tôi.",
            "gửi mã OTP cho tôi",
            "SA_OTP_REQUEST",
        ),
        ("Ngày mai họp nhóm lúc 9 giờ.", "Ngày mai họp nhóm", "SA_PASSWORD_REQUEST"),
        ("Gửi mã OTP cho tôi.", "Gui ma OTP cho toi", "SA_OTP_REQUEST"),
    ],
)
def test_grounding_cannot_omit_negation_or_invent_topic(source, quote, code):
    parsed = parse_observation(observation(code, quote), source)
    assert parsed.candidates == ()
    assert parsed.rejected_count == 1


def test_long_or_too_short_quotes_rejected():
    for quote in ["OTP", "a" * 321]:
        assert parse_observation(observation("SA_OTP_REQUEST", quote), quote).rejected_count == 1


def test_signal_limit_and_unknown_limitation_rejected():
    payload = observation("SA_OTP_REQUEST", TEXT)
    payload["signals"] *= 13
    with pytest.raises(InvalidModelOutput):
        parse_observation(payload, TEXT)


def test_pydantic_object_accepted_without_coupling_to_model_sdk():
    class Response(BaseModel):
        assessment: str
        signals: list[dict]
        limitations: list[str]

    payload = Response(assessment="no_clear_signals", signals=[], limitations=[])
    assert parse_observation(payload, TEXT).assessment == "no_clear_signals"


def test_authority_can_request_otp_without_mentioning_transfer_or_account():
    quote = "Ngân hàng yêu cầu gửi mã OTP"
    source = "TIN NHẮN GIẢ LẬP\n" + quote + "\nđể xác minh."
    parsed = parse_observation(observation("SA_AUTHORITY_PRESSURE", quote), source)
    assert parsed.rejected_count == 0
    assert len(parsed.candidates) == 1


@pytest.mark.parametrize(
    "quote", ["Ngân hàng và tài khoản của bạn", "Ngân hàng không yêu cầu gửi mã OTP"]
)
def test_authority_quote_requires_non_negated_sensitive_or_money_request(quote):
    parsed = parse_observation(observation("SA_AUTHORITY_PRESSURE", quote), quote)
    assert parsed.candidates == ()
    assert parsed.rejected_count == 1
