"""Tone-aware guard (textnorm) and market salary comparison (wage._with_market). TK 12/12/2026.

All postings are synthetic.
"""

import unicodedata

import pytest

from app.modules.job_scam.textnorm import is_toned, neutral_spans, neutralise
from app.modules.job_scam.wage import analyze_wage, market, market_category

# ---------------------------------------------------------------- textnorm


def test_is_toned_detects_vietnamese_marks() -> None:
    assert is_toned("Tuyển nhân viên kinh doanh, lương 8 triệu.")
    assert not is_toned("Tuyen nhan vien kinh doanh, luong 8 trieu.")
    assert not is_toned("")
    assert not is_toned("12345 !!!")


@pytest.mark.parametrize(
    ("text", "gone", "kept"),
    [
        ("Cơ hội thăng tiến rõ ràng.", "tiến", None),
        ("Ưu tiên ứng viên có kinh nghiệm.", "tiên", None),
        ("Môi trường chuyên nghiệp, đi công tác.", "chuyên", None),
        ("Kiểm tra hồ sơ khách hàng mỗi ngày.", "tra", None),
        ("Lương dao động 7.500.000đ.", "động", None),
        ("Ký hợp đồng lao động đầy đủ.", "đồng", None),
        ("Đóng tiền phí giữ chỗ trước.", None, "Đóng tiền phí giữ chỗ"),
        ("Chuyển khoản trả trước 200.000 đồng.", None, "Chuyển khoản trả trước 200.000 đồng"),
        ("Gửi mã OTP và mật khẩu cho chúng tôi.", None, "mật khẩu"),
    ],
)
def test_toned_text_neutralises_only_lookalikes(
    text: str, gone: str | None, kept: str | None
) -> None:
    out = neutralise(text)
    assert len(out) == len(unicodedata.normalize("NFC", text))  # offsets stay valid
    if gone is not None:
        assert gone not in out
    if kept is not None:
        assert kept in out


def test_toneless_text_is_left_alone_except_hop_dong() -> None:
    text = "Co hoi thang tien, dong tien truoc 200k"
    assert neutralise(text) == text  # AI review handles toneless lookalikes
    assert list(neutral_spans(text)) == []


def test_toned_flag_from_whole_post_applies_to_short_clause() -> None:
    clause = "thăng tiến"  # too short to count as toned on its own
    assert not is_toned(clause)
    assert neutralise(clause) == clause
    assert neutralise(clause, toned=True) == "thăng qqqq"


def test_nfd_input_is_normalised_first() -> None:
    nfd = unicodedata.normalize("NFD", "Cơ hội thăng tiến, đóng tiền trước khi nhận việc.")
    out = neutralise(nfd)
    assert "qqqq" in out
    assert "đóng tiền" in out


# ---------------------------------------------------------------- market salary


def test_market_file_has_source_and_sane_numbers() -> None:
    data = market()
    assert "VietJobs" in data["source"] and "MIT" in data["source"]
    assert len(data["categories"]) >= 10
    for stats in data["categories"].values():
        assert stats["n"] > 0
        assert 0 < stats["median_million"] <= stats["p90_million"] < 200


@pytest.mark.parametrize(
    ("head", "label"),
    [
        ("tuyen nhan vien kinh doanh", "Kinh doanh"),
        ("tuyen lap trinh vien python", "Công nghệ thông tin"),
        ("tuyen ke toan ban hang", "kế toán"),  # earliest keyword wins
        ("tuyen nhan vien kho", "lao động phổ thông"),
    ],
)
def test_market_category_by_title(head: str, label: str) -> None:
    key = market_category(head)
    assert key is not None
    assert label.casefold() in market()["categories"][key]["label_vi"].casefold()


def test_market_category_unknown_returns_none() -> None:
    assert market_category("tuyen nguoi mau anh") is None


def test_within_market_range_removes_points() -> None:
    item = analyze_wage(
        "Tuyển nhân viên kinh doanh, làm tại nhà, không cần kinh nghiệm, lương 25 triệu/tháng."
    )
    assert item is not None
    assert item.market_p90_million == 27.5
    assert item.points == 0
    assert "trong khoảng thường gặp" in item.explanation_vi


def test_same_wage_without_category_keeps_points() -> None:
    item = analyze_wage(
        "Tuyển người mẫu ảnh, làm tại nhà, không cần kinh nghiệm, lương 25 triệu/tháng."
    )
    assert item is not None
    assert item.market_label_vi is None
    assert item.points > 0


def test_above_p90_with_easy_job_keeps_points_and_says_so() -> None:
    item = analyze_wage(
        "Tuyển CTV bán hàng online tại nhà, không cần kinh nghiệm, lương 60 triệu/tháng."
    )
    assert item is not None
    assert item.points > 0
    assert item.market_median_million == 15.0
    assert "cao hơn 90% tin cùng nghề" in item.explanation_vi


def test_daily_wage_is_converted_to_monthly_for_market() -> None:
    item = analyze_wage("Tuyển nhân viên kho, lương 500.000đ/ngày.")
    assert item is not None
    assert item.market_label_vi is not None
    assert "≈ 13,0 triệu/tháng" in item.explanation_vi  # 500k x 26 days


def test_per_task_pay_is_not_compared_with_market() -> None:
    item = analyze_wage("Tuyển nhân viên kinh doanh, làm nhiệm vụ nhận 300k/đơn.")
    assert item is not None
    assert item.unit == "task"
    assert item.market_label_vi is None
