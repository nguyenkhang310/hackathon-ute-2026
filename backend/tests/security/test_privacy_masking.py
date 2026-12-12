"""TK-01 / SEC-06: mask_text keeps context but never leaks identifiers or secrets."""

from app.services.preprocessing.privacy import mask_account, mask_phone, mask_text


def test_phone_formats_are_masked() -> None:
    for raw in ["0912345678", "0912 345 678", "0912.345.678", "+84912345678", "84912345678"]:
        masked = mask_text(f"Gọi lại số {raw} nhé")
        assert "345" not in masked, raw
        assert masked.startswith("Gọi lại số ")
    assert mask_phone("0912345678") == "091*****78"


def test_bank_account_and_cccd_keep_only_last_three_digits() -> None:
    masked = mask_text("Chuyển vào tài khoản 1903456789012 ngân hàng ABC")
    assert masked == "Chuyển vào tài khoản **********012 ngân hàng ABC"
    assert mask_text("Số CCCD 079203001234") == "Số CCCD *********234"
    assert mask_account("1234 5678 9012") == "*********012"


def test_money_amounts_are_not_mistaken_for_accounts() -> None:
    text = "Chuyển gấp 15.000.000 đồng, hoặc 20000000đ, hoặc 15 triệu"
    assert mask_text(text) == text


def test_otp_and_pin_values_are_masked_but_keywords_stay() -> None:
    assert mask_text("Mã OTP là 123456") == "Mã OTP là ******"
    assert mask_text("đọc giúp em OTP: 4821 nhé") == "đọc giúp em OTP: **** nhé"
    assert mask_text("mã xác thực 123 456") == "mã xác thực ******"
    assert mask_text("mã PIN 1234") == "mã PIN ****"


def test_password_value_is_masked() -> None:
    assert mask_text("mật khẩu: Abc@12345") == "mật khẩu: ***"
    assert mask_text("password = hunter2 nhé") == "password = *** nhé"


def test_email_local_part_is_masked() -> None:
    assert mask_text("gửi về nguyenvana@example.com") == "gửi về n***@example.com"


def test_url_credentials_query_and_fragment_are_removed() -> None:
    masked = mask_text(
        "Vào https://user:secret@bank-login.invalid:8443/verify?token=abc&id=9#otp=1 ngay"
    )
    assert "user" not in masked and "secret" not in masked
    assert "abc" not in masked and "otp=1" not in masked
    assert "bank-login.invalid:8443/verify?token=***&id=***#***" in masked
    assert masked.endswith(" ngay")


def test_url_trailing_punctuation_and_bare_www() -> None:
    assert mask_text("xem www.example.invalid/a?x=1.") == "xem www.example.invalid/a?x=***."


def test_ip_host_and_dates_stay_readable() -> None:
    text = "Trang http://192.168.1.10/login gửi ngày 12/12/2026 lúc 9 giờ"
    assert mask_text(text) == text


def test_negation_and_context_words_are_preserved() -> None:
    text = "Ngân hàng không bao giờ yêu cầu cung cấp mã OTP qua điện thoại."
    assert mask_text(text) == text


def test_unicode_and_empty_input() -> None:
    assert mask_text("") == ""
    assert mask_text("Bà ơi, cháu đây!") == "Bà ơi, cháu đây!"


def test_masking_is_idempotent() -> None:
    once = mask_text("SĐT 0912345678, TK 1903456789012, OTP 123456, https://a.invalid/?k=v")
    assert mask_text(once) == once


def test_regression_words_starting_with_d_are_not_currency() -> None:
    # Found by fuzzing: "đừng"/"đọc" were read as the unit "đ" and the account leaked.
    for text in [
        "Chuyển vào 1903456789012 đừng nói ai",
        "số 1903456789012 đọc lại giúp bà",
        "tài khoản 1903456789012 đây",
    ]:
        assert "1903456789012" not in mask_text(text), text


def test_regression_long_number_before_multiplier_is_masked() -> None:
    assert "1903456789012" not in mask_text("chuyển 1903456789012 triệu")
    assert "1234567890123" not in mask_text("1234567890123 đồng")  # 13 digits is not an amount


def test_real_amounts_with_base_unit_still_readable() -> None:
    for text in ["20000000 đồng", "20000000đ.", "chuyển 50000000 VND nhé", "999999999999₫"]:
        assert mask_text(text) == text, text


def test_regression_masked_phone_after_otp_keyword_is_stable() -> None:
    # Found by fuzzing: "OTP +84987654321" -> "+8498*****21", then the OTP rule ate "8498".
    once = mask_text("đọc OTP +84987654321 nhé")
    assert "987654321" not in once and mask_text(once) == once


def test_regression_cccd_before_currency_word_is_masked() -> None:
    # Found by fuzzing: a 12-digit CCCD followed by "đồng" was kept as an amount.
    assert "079203001234" not in mask_text("số 079203001234 đồng")
    assert "079203001234" not in mask_text("079203001234 đ")
