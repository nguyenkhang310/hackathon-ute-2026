"""TK: pay normalisation (VND/hour) against published Vietnamese benchmarks. Synthetic text only."""

import random
import time
from datetime import date

import pytest

from app.modules.job_scam.wage import analyze_wage, average_hourly, catalog, fold, minimum_hourly

DAY = date(2026, 12, 12)


@pytest.mark.parametrize(
    ("text", "unit", "low", "high"),
    [
        ("THU NHẬP 500K-1TR/NGÀY", "day", 500_000, 1_000_000),
        ("Lương 15 - 20 triệu/tháng", "month", 15_000_000, 20_000_000),
        ("Trả 50k/giờ", "hour", 50_000, 50_000),
        ("Lương 1,8 triệu đồng/ngày", "day", 1_800_000, 1_800_000),
        ("Lương 8.000.000 VNĐ/tháng", "month", 8_000_000, 8_000_000),
        ("Lương: 10 triệu", "month", 10_000_000, 10_000_000),  # salary word, no period
        ("thu nhap 300-500k moi ngay", "day", 300_000, 500_000),  # no tone marks
        ("Trả 30 nghìn/giờ", "hour", 30_000, 30_000),
        ("Lương ２０k/giờ", "hour", 20_000, 20_000),  # full-width digits
        ("Hoa hồng 300k/đơn", "task", 300_000, 300_000),
        ("Kiếm 2tr mỗi tuần", "week", 2_000_000, 2_000_000),
    ],
)
def test_pay_amounts_and_units_are_parsed(text: str, unit: str, low: int, high: int) -> None:
    wage = analyze_wage(text, DAY)
    assert wage is not None
    assert (wage.unit, wage.min_vnd, wage.max_vnd) == (unit, low, high)


@pytest.mark.parametrize(
    "text",
    [
        "Liên hệ 0912345678 để phỏng vấn",  # phone number, not pay
        "Giờ làm 8h-17h, nghỉ trưa 1 tiếng",
        "Tuyển nam nữ 18-35 tuổi",
        "Yêu cầu 5 năm kinh nghiệm",
        "Đóng 200k phí giữ chỗ trước khi làm",  # a fee amount is not the promised pay
        "Đặt cọc 1.500.000đ cho thiết bị",
        "Tuyển 10 người, 2 ca/ngày",
        "",
    ],
)
def test_non_pay_numbers_are_ignored(text: str) -> None:
    assert analyze_wage(text, DAY) is None


def test_hours_per_day_in_the_post_replace_the_8_hour_assumption() -> None:
    wage = analyze_wage("Thu nhập 500k-1tr/ngày, chỉ 1-2 tiếng mỗi ngày", DAY)
    assert wage is not None and not wage.hours_assumed
    # The cheapest promised hour: 500k over 2h; the dearest: 1tr over 1h.
    assert (wage.hourly_min, wage.hourly_max) == (250_000, 1_000_000)
    assert "1–2 giờ/ngày theo tin" in wage.explanation_vi


def test_minutes_per_day_are_converted() -> None:
    wage = analyze_wage("Nhận 200k/ngày, chỉ làm 30 phút/ngày", DAY)
    assert wage is not None and wage.hourly_min == 400_000


def test_scam_wage_with_easy_work_is_abnormal_and_scores_full_points() -> None:
    text = "Việc nhẹ tại nhà, không cần kinh nghiệm. Thu nhập 500k-1tr/ngày, 1-2 tiếng mỗi ngày."
    wage = analyze_wage(text, DAY)
    assert wage is not None
    assert wage.band == "VERY_HIGH" and wage.easy_work and not wage.skilled
    assert wage.points == catalog()["wage"]["points_with_easy_work"]["VERY_HIGH"]
    assert "gấp" in wage.explanation_vi and "/giờ" in wage.explanation_vi


def test_ordinary_salary_is_normal_and_scores_nothing() -> None:
    wage = analyze_wage("Kế toán, lương 9-12 triệu/tháng, phỏng vấn tại văn phòng.", DAY)
    assert wage is not None and wage.band == "NORMAL" and wage.points == 0


def test_skilled_high_salary_is_not_penalised() -> None:
    text = "Tuyển Senior Engineer, yêu cầu 5 năm kinh nghiệm, lương 90 triệu/tháng."
    wage = analyze_wage(text, DAY)
    assert wage is not None and wage.band == "ABNORMAL" and wage.skilled and wage.points == 0
    assert "không cộng điểm" in wage.explanation_vi


def test_high_salary_without_easy_work_scores_less_than_with_it() -> None:
    plain = analyze_wage("Lương 120 triệu/tháng.", DAY)
    lure = analyze_wage("Việc nhẹ, không cần kinh nghiệm, lương 120 triệu/tháng.", DAY)
    assert plain is not None and lure is not None
    assert 0 < plain.points < lure.points


def test_below_minimum_wage_is_a_rights_warning_not_a_scam_point() -> None:
    wage = analyze_wage("Phụ quán, lương 12k/giờ.", DAY)
    assert wage is not None and wage.band == "BELOW_MINIMUM" and wage.points == 0
    assert "không phải dấu hiệu lừa đảo" in wage.explanation_vi


def test_per_task_pay_is_not_converted_to_hours() -> None:
    wage = analyze_wage("Like video nhận 300k/nhiệm vụ.", DAY)
    assert wage is not None and wage.band == "PER_TASK" and wage.hourly_min is None


def test_the_most_anomalous_of_several_pay_mentions_is_reported() -> None:
    text = "Lương cứng 6 triệu/tháng. Thưởng thêm 2tr/giờ cho việc nhẹ tại nhà."
    wage = analyze_wage(text, DAY)
    assert wage is not None and wage.unit == "hour" and wage.band == "ABNORMAL"


def test_minimum_wage_follows_the_effective_date() -> None:
    assert minimum_hourly(date(2026, 12, 31))[0]["IV"] == 17_800
    assert minimum_hourly(date(2027, 1, 1))[0] == {
        "I": 27_400,
        "II": 24_400,
        "III": 21_400,
        "IV": 19_400,
    }
    assert minimum_hourly(date(2025, 6, 1))[0]["I"] == 25_500  # earliest table as fallback


def test_average_hourly_matches_the_published_source() -> None:
    avg = catalog()["wage"]["average"]
    assert avg["monthly_vnd"] == 10_100_000 and avg["hours_per_month"] == 208
    assert average_hourly() == 48_600  # 10,1 triệu / 208 giờ, rounded to 100 VND


def test_fold_keeps_length_so_quotes_map_back() -> None:
    rng = random.Random(7)
    alphabet = "aăâđêôơưÁẮẦĐẾỔỠỬ İß１２ｋ​‮\t\r\n₫😀"
    for _ in range(2_000):
        sample = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 40)))
        assert len(fold(sample)) == len(sample)
    assert fold("ĐÓNG Tiền") == "dong tien"


@pytest.mark.parametrize(
    "hostile",
    [
        "1." * 5_000,
        "9" * 10_000,
        "500k-" * 2_000,
        ("1 tr / " * 1_400)[:10_000],
        "lương " + "1,2," * 2_400,
    ],
)
def test_hostile_numeric_input_stays_fast(hostile: str) -> None:
    started = time.perf_counter()
    analyze_wage(hostile, DAY)
    assert time.perf_counter() - started < 1.5


@pytest.mark.parametrize(
    "requirement",
    [
        "Dưới 1 năm kinh nghiệm",
        "Không cần 2 năm kinh nghiệm",
        "Chưa có 1 năm kinh nghiệm cũng được",
    ],
)
def test_low_or_waived_experience_is_not_a_skill_requirement(requirement: str) -> None:
    wage = analyze_wage(f"{requirement}. Lương 90 triệu/tháng.", DAY)
    assert wage is not None and not wage.skilled and wage.points > 0


def test_a_range_written_with_two_periods_is_read_as_one_range() -> None:
    wage = analyze_wage("Tổng thu nhập: Từ 60tr/tháng đến 200 triệu/tháng", DAY)
    assert wage is not None and (wage.min_vnd, wage.max_vnd) == (60_000_000, 200_000_000)


def test_commission_heavy_sales_income_is_explained_not_penalised() -> None:
    text = (
        "Tư vấn bán căn hộ. Lương cơ bản: Từ 6 tr đến 15 tr/tháng. Hoa hồng bán hàng: "
        "Từ 60 tr/sản phẩm. Tổng thu nhập: Từ 60tr/tháng đến 200 triệu/tháng."
    )
    wage = analyze_wage(text, DAY)
    assert wage is not None and wage.commission_based and wage.points == 0
    assert "hoa hồng" in wage.explanation_vi and "lương cơ bản" in wage.explanation_vi


def test_commission_does_not_excuse_an_easy_work_lure_completely() -> None:
    text = (
        "Việc nhẹ tại nhà, không cần kinh nghiệm. Lương cứng 6 triệu/tháng + hoa hồng, "
        "thu nhập 80-150 triệu/tháng."
    )
    wage = analyze_wage(text, DAY)
    assert wage is not None and wage.commission_based and 0 < wage.points <= 5
