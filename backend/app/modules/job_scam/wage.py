"""Deterministic pay normalisation: VND per hour compared with Vietnamese benchmarks (TK).

No AI and no network: the same posting always yields the same numbers. Benchmarks and their
sources live in criteria_vi.json so a judge can audit every constant.
"""

import json
import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.modules.job_scam.local import mask_text
from app.modules.job_scam.textnorm import neutral_spans

Unit = Literal["hour", "day", "week", "month", "task"]
Band = Literal["BELOW_MINIMUM", "NORMAL", "HIGH", "VERY_HIGH", "ABNORMAL", "PER_TASK"]
_MAX_TEXT = 10_000


@cache
def market() -> dict[str, Any]:
    """Salary distribution per job category from real VietJobs postings (MIT, 7/2025)."""
    path = Path(__file__).with_name("wage_market.json")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


# Category guessed from the title/first lines (folded, toneless). First match wins.
_CATEGORY = [
    (
        "công_nghệ_thông_tin_kỹ_thuật_số",
        r"lap trinh|developer|\bit\b|phan mem|tester|\bdata\b|devops",
    ),
    ("y_tế_dược_chăm_sóc_sức_khỏe_công_nghệ_sinh_học", r"dieu duong|duoc si|y ta|bac si|\by te\b"),
    ("giáo_dục_đào_tạo_nghiên_cứu", r"giao vien|giang vien|gia su|tro giang"),
    (
        "tài_chính_kế_toán_ngân_hàng_bảo_hiểm",
        r"ke toan|tai chinh|kiem toan|thu ngan|giao dich vien",
    ),
    (
        "marketing_truyền_thông_quảng_cáo_nội_dung",
        r"marketing|content|truyen thong|quang cao|\bseo\b",
    ),
    ("thiết_kế_nghệ_thuật_giải_trí_truyền_hình_báo_chí", r"thiet ke|designer|do hoa|edit video"),
    ("xây_dựng_kiến_trúc_bất_động_sản", r"xay dung|kien truc|bat dong san|\bbds\b|can ho"),
    (
        "logistics_vận_tải_chuỗi_cung_ứng",
        r"logistics|van tai|giao hang|shipper|tai xe|xuat nhap khau",
    ),
    (
        "du_lịch_nhà_hàng_khách_sạn_dịch_vụ",
        r"nha hang|khach san|phuc vu|pha che|\bbep\b|du lich|\bspa\b",
    ),
    (
        "sản_xuất_lao_động_phổ_thông_cơ_khí",
        r"cong nhan|san xuat|lao dong pho thong|co khi|dong goi|\bkho\b",
    ),
    ("kỹ_thuật_điện_điện_tử_viễn_thông", r"ky thuat dien|dien tu|vien thong|dien lanh"),
    ("nhân_sự_hành_chính_pháp_chế_tư_vấn", r"nhan su|hanh chinh|phap che|le tan"),
    (
        "kinh_doanh_bán_hàng_chăm_sóc_khách_hàng",
        r"kinh doanh|ban hang|\bsales?\b|telesale|cham soc khach hang|\bcskh\b|tu van",
    ),
]
_MONTHLY = {"month": 1.0, "day": 26.0, "week": 4.33, "hour": 208.0}


def market_category(folded: str) -> str | None:
    head = folded[:400]
    found = [
        (m.start(), key)
        for key, pattern in _CATEGORY
        if (m := re.search(pattern, head)) and key in market()["categories"]
    ]
    return min(found)[1] if found else None


@cache
def catalog() -> dict[str, Any]:
    path = Path(__file__).with_name("criteria_vi.json")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def fold(text: str) -> str:
    """Lower-case, drop Vietnamese tone marks, đ→d, while keeping one char per input char.

    Keeping the length lets a match on the folded text quote the original text exactly.
    """
    out: list[str] = []
    for char in text:
        if unicodedata.category(char) in {"Cf", "Cc"} and char != "\n":
            out.append(" ")
            continue
        base = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", char))[:1] or " "
        base = base.lower()[:1] or " "
        out.append("d" if base == "đ" else base)
    # Tone-aware guard shared with rules.py: "thăng tiến", "kiểm tra" are not money words.
    for start, end in neutral_spans(text):
        out[start:end] = "q" * (end - start)
    return "".join(out)


_NUM = r"(\d{1,3}(?:[.,]\d{3}){1,3}|\d{1,9}(?:[.,]\d{1,2})?)"
_MULT = r"(trieu|tr|cu|m|k|nghin|ngan|d|vnd|dong|₫)?"
_PERIOD = (
    r"(gio|h|tieng|ngay|tuan|thang|don hang|don|nhiem vu|task|ca|buoi|san pham|sp|lan|"
    r"hour|day|week|month)"
)
_PAY = re.compile(
    _NUM + r"\s?" + _MULT + r"(?![a-z0-9])"
    r"(?:\s?(?:-|–|~|den|toi)\s?" + _NUM + r"\s?" + _MULT + r"(?![a-z0-9]))?"
    r"(?:\s?(?:vnd|dong|d|₫)(?![a-z]))?"
    r"(?:\s?(?:/|\bmoi\b|\bmot\b|\b1\b|\bper\b|\btren\b)\s?" + _PERIOD + r"(?![a-z]))?"
)
_PAY_WORD = re.compile(
    r"\b(?:luong|thu nhap|muc luong|hoa hong|kiem|nhan|thuong|tra|salary|income|"
    r"tien cong|cong|hh)\b"
)
_FEE_WORD = re.compile(r"\b(?:phi|coc|nap|ky quy|dong|chuyen|thanh toan|von)\b")
_HOURS = re.compile(
    r"(\d{1,2}(?:[.,]5)?)\s?(?:(?:-|–|~|den)\s?(\d{1,2}(?:[.,]5)?)\s?)?"
    r"(h|gio|tieng|phut)(?![a-z])\s?(?:/|\bmoi\b|\bmot\b|\b1\b|\btren\b)\s?ngay"
)
EASY = re.compile(
    r"\b(?:khong can kinh nghiem|khong yeu cau kinh nghiem|chua co kinh nghiem|"
    r"khong can bang cap|khong can trinh do|viec nhe|nhe nhang|don gian|tai nha|online|"
    r"qua dien thoai|tren dien thoai|thoi gian tu do|ranh roi|lam them|khong can von|"
    r"khong ap doanh so|ai cung lam duoc)\b"
)
SKILLED = re.compile(
    r"\b(?:\d{1,2}\+?\s?nam kinh nghiem|kinh nghiem (?:tu |toi thieu |it nhat |tren )?\d{1,2}"
    r"\+?\s?nam|tot nghiep (?:dai hoc|cao dang|thac si)|ky su|engineer|senior|truong phong|"
    r"giam doc|manager|team lead|chuyen gia|bac si|luat su)\b"
)
_SKILL_NEGATED = re.compile(r"(?:duoi|khong can|chua can|khong yeu cau|khong bat buoc|chua co)\s$")
_COMMISSION = re.compile(
    r"\b(?:hoa hong|doanh so|thuong nong|thuong doanh so|doanh thu|thu nhap khong gioi han)\b"
)
_BASE = re.compile(r"\b(?:luong co ban|luong cung|luong co dinh|luong cb)\b")
_RANGE_GAP = re.compile(r"\s?(?:-|–|~|den|toi)\s?")


def is_skilled(folded: str) -> bool:
    """A real experience/qualification requirement, not "dưới 1 năm"/"không cần 2 năm"."""
    return any(
        not _SKILL_NEGATED.search(folded[max(0, m.start() - 16) : m.start()])
        for m in SKILLED.finditer(folded)
    )


_UNIT = {
    "gio": "hour",
    "h": "hour",
    "tieng": "hour",
    "hour": "hour",
    "ngay": "day",
    "day": "day",
    "ca": "day",
    "buoi": "day",
    "tuan": "week",
    "week": "week",
    "thang": "month",
    "month": "month",
}
_MULTIPLIER = {
    "trieu": 1_000_000,
    "tr": 1_000_000,
    "cu": 1_000_000,
    "m": 1_000_000,
    "k": 1_000,
    "nghin": 1_000,
    "ngan": 1_000,
    "d": 1,
    "vnd": 1,
    "dong": 1,
    "₫": 1,
}


class WageAnalysis(BaseModel):
    model_config = ConfigDict(frozen=True)

    quote: str
    unit: Unit
    min_vnd: int
    max_vnd: int
    hours_per_day: float | None
    hours_assumed: bool
    hourly_min: int | None
    hourly_max: int | None
    average_hourly: int
    minimum_hourly_lowest: int
    ratio_min: float | None
    ratio_max: float | None
    band: Band
    band_vi: str
    easy_work: bool
    skilled: bool
    commission_based: bool = False
    market_label_vi: str | None = None
    market_median_million: float | None = None
    market_p90_million: float | None = None
    points: int
    explanation_vi: str


def _number(raw: str) -> Decimal | None:
    try:
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3}){1,3}", raw):
            return Decimal(re.sub(r"[.,]", "", raw))
        return Decimal(raw.replace(",", "."))
    except InvalidOperation:
        return None


def _money(amount: int) -> str:
    """Hourly figures are estimates: show them to the nearest 100 VND."""
    shown = int(round(amount, -2)) if amount >= 1_000 else amount
    return f"{shown:,}".replace(",", ".") + "đ"


def _ratio(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def minimum_hourly(today: date) -> tuple[dict[str, int], str]:
    rows = sorted(catalog()["wage"]["minimum_hourly"], key=lambda r: str(r["effective_from"]))
    chosen = rows[0]
    for row in rows:
        if date.fromisoformat(row["effective_from"]) <= today:
            chosen = row
    return {k: int(v) for k, v in chosen["regions"].items()}, str(chosen["source"])


def average_hourly() -> int:
    avg = catalog()["wage"]["average"]
    return int(round(int(avg["monthly_vnd"]) / int(avg["hours_per_month"]), -2))


def _hours_per_day(folded: str) -> tuple[float, float] | None:
    match = _HOURS.search(folded)
    if not match:
        return None
    low = float(match.group(1).replace(",", "."))
    high = float((match.group(2) or match.group(1)).replace(",", "."))
    if match.group(3) == "phut":
        low, high = low / 60, high / 60
    if low > high:
        low, high = high, low
    if low < 0.25 or high > 16:
        return None
    return low, high


Candidate = tuple[int, int, int, int, Unit]  # start, end, low VND, high VND, unit


def _candidates(folded: str) -> list[Candidate]:
    found: list[Candidate] = []
    for match in _PAY.finditer(folded):
        a_raw, a_mult, b_raw, b_mult, period = match.groups()
        if not (a_mult or b_mult) and not period:
            continue
        a, b = _number(a_raw), _number(b_raw) if b_raw else None
        if a is None or (b_raw and b is None):
            continue
        right = _MULTIPLIER.get(b_mult or "", 0)
        left = _MULTIPLIER.get(a_mult or "", 0) or right or 1
        low = int(a * left)
        high = int(b * (right or left)) if b is not None else low
        if low > high:
            low, high = high, low
        if low < 1_000 or high > 10**11:
            continue
        before = folded[max(0, match.start() - 40) : match.start()]
        pay_context = bool(_PAY_WORD.search(before))
        if _FEE_WORD.search(before) and not pay_context:
            continue  # A fee or deposit amount, not the promised pay.
        unit: Unit
        if period in _UNIT:
            unit = _UNIT[period]  # type: ignore[assignment]
        elif period:
            unit = "task"
        elif pay_context and high >= 1_000_000:
            unit = "month"  # "Lương 10-15 triệu" with no period is a monthly salary.
        else:
            continue
        previous = found[-1] if found else None
        if (
            previous
            and previous[4] == unit
            and _RANGE_GAP.fullmatch(folded[previous[1] : match.start()])
        ):
            # "Từ 60tr/tháng đến 200 triệu/tháng": one range, not two separate amounts.
            found[-1] = (
                previous[0],
                match.end(),
                min(previous[2], low),
                max(previous[3], high),
                unit,
            )
            continue
        found.append((match.start(), match.end(), low, high, unit))
    return found


def analyze_wage(text: str, today: date | None = None) -> WageAnalysis | None:
    """Return the most anomalous pay mention, or None when no pay amount is stated."""
    text = unicodedata.normalize("NFC", text)[:_MAX_TEXT]
    folded = fold(text)
    candidates = _candidates(folded)
    if not candidates:
        return None
    cfg = catalog()["wage"]
    avg = average_hourly()
    minimum, _ = minimum_hourly(today or date.today())
    lowest_min = min(minimum.values())
    hours = _hours_per_day(folded)
    easy = bool(EASY.search(folded))
    skilled = is_skilled(folded)
    day_hours = int(cfg["default_hours_per_day"])

    best: WageAnalysis | None = None
    base: WageAnalysis | None = None
    for start, end, low, high, unit in candidates:
        quote = mask_text(text[start:end].strip())
        hourly_min = hourly_max = None
        if unit != "task":
            h_low, h_high = hours if hours else (day_hours, day_hours)
            per_unit_low, per_unit_high = {
                "hour": (1.0, 1.0),
                "day": (h_high, h_low),
                "week": (h_high * cfg["work_days_per_week"], h_low * cfg["work_days_per_week"]),
                "month": (h_high * cfg["work_days_per_month"], h_low * cfg["work_days_per_month"]),
            }[unit]
            if unit == "week" and not hours:
                per_unit_low = per_unit_high = cfg["hours_per_week"]
            hourly_min = round(low / per_unit_low)
            hourly_max = round(high / per_unit_high)
        analysis = _grade(
            quote, unit, low, high, hours, hourly_min, hourly_max, avg, lowest_min, easy, skilled
        )
        if base is None and _BASE.search(folded[max(0, start - 40) : start]):
            base = analysis
        if best is None or _rank(analysis) > _rank(best):
            best = analysis
    if (
        best is not None
        and base is not None
        and best is not base
        and best.band in {"VERY_HIGH", "ABNORMAL"}
        and base.band in {"NORMAL", "HIGH", "BELOW_MINIMUM"}
        and _COMMISSION.search(folded)
    ):
        # Sales jobs: the headline figure is mostly commission, not guaranteed pay.
        best = best.model_copy(
            update={
                "commission_based": True,
                "points": min(best.points, 5) if easy else 0,
                "explanation_vi": (
                    best.explanation_vi.rstrip(".")
                    + f". Phần lớn là hoa hồng/thưởng không được đảm bảo; lương cơ bản "
                    f"“{base.quote}” ≈ {_ratio(base.ratio_min or 0)} lần bình quân "
                    f"(mức {base.band_vi})."
                )[:480],
            }
        )
    if best is not None and best.unit in _MONTHLY:
        best = _with_market(best, folded, easy)
    return best


def _with_market(item: WageAnalysis, folded: str, easy: bool) -> WageAnalysis:
    """Compare with real postings of the same job category (VietJobs)."""
    key = market_category(folded)
    if key is None:
        return item
    stats = market()["categories"][key]
    monthly_low = item.min_vnd * _MONTHLY[item.unit] / 1_000_000
    within = monthly_low <= stats["p90_million"]
    note = (
        f" So với tin thật nhóm “{stats['label_vi']}” (VietJobs 7/2025, {stats['n']} tin): "
        f"trung vị {_ratio(stats['median_million'])} triệu/tháng, 90% tin ≤ "
        f"{_ratio(stats['p90_million'])} triệu; mức thấp nhất của tin này ≈ "
        f"{_ratio(round(monthly_low, 1))} triệu/tháng"
        + (" (trong khoảng thường gặp)." if within else " (cao hơn 90% tin cùng nghề).")
    )
    points = item.points
    if within and not item.commission_based:
        points = 0  # Normal for this occupation, whatever the national average says.
    elif not within and easy and item.points:
        points = item.points
    return item.model_copy(
        update={
            "market_label_vi": stats["label_vi"],
            "market_median_million": stats["median_million"],
            "market_p90_million": stats["p90_million"],
            "points": points,
            "explanation_vi": (item.explanation_vi + note)[:600],
        }
    )


_ORDER = {"PER_TASK": 0, "BELOW_MINIMUM": 1, "NORMAL": 0, "HIGH": 2, "VERY_HIGH": 3, "ABNORMAL": 4}


def _rank(item: WageAnalysis) -> tuple[int, float]:
    return _ORDER[item.band], item.ratio_min or 0.0


def _grade(
    quote: str,
    unit: Unit,
    low: int,
    high: int,
    hours: tuple[float, float] | None,
    hourly_min: int | None,
    hourly_max: int | None,
    avg: int,
    lowest_min: int,
    easy: bool,
    skilled: bool,
) -> WageAnalysis:
    cfg = catalog()["wage"]
    bands = cfg["ratio_bands"]
    labels = {b["code"]: b["label_vi"] for b in bands}
    ratio_min = round(hourly_min / avg, 2) if hourly_min is not None else None
    ratio_max = round(hourly_max / avg, 2) if hourly_max is not None else None
    band: Band
    if hourly_min is None or ratio_min is None:
        band, band_vi = "PER_TASK", "trả theo đơn/nhiệm vụ"
    elif hourly_max is not None and hourly_max < lowest_min:
        band, band_vi = "BELOW_MINIMUM", "thấp hơn lương tối thiểu"
    else:
        band = "ABNORMAL"
        for row in bands:
            if row["max_ratio"] is not None and ratio_min <= row["max_ratio"]:
                band = row["code"]
                break
        band_vi = labels[band]
    easy_only = easy and not skilled
    table = cfg["points_with_easy_work"] if easy_only else cfg["points_without_easy_work"]
    points = 0 if skilled else int(table.get(band, 0))
    if hours:
        hours_note = f"{_hours_text(hours)} giờ/ngày theo tin"
    else:
        hours_note = f"giả định {cfg['default_hours_per_day']} giờ/ngày"
    if band == "PER_TASK":
        text = (
            f"Tin trả tiền theo đơn/nhiệm vụ (“{quote}”), không quy đổi được ra lương theo giờ; "
            'kiểu trả thưởng theo nhiệm vụ hay gặp trong lừa đảo "làm nhiệm vụ".'
        )
    elif band == "BELOW_MINIMUM":
        text = (
            f"“{quote}” ≈ {_money(hourly_min or 0)}–{_money(hourly_max or 0)}/giờ, thấp hơn cả "
            f"lương tối thiểu giờ thấp nhất ({_money(lowest_min)}); có thể vi phạm quyền lợi "
            "người lao động (không phải dấu hiệu lừa đảo)."
        )
    else:
        per = "" if unit == "hour" else f" ({hours_note})"
        span = (
            _money(hourly_min or 0)
            if hourly_min == hourly_max
            else f"{_money(hourly_min or 0)}–{_money(hourly_max or 0)}"
        )
        ratio = (
            _ratio(ratio_min or 0)
            if ratio_min == ratio_max
            else f"{_ratio(ratio_min or 0)}–{_ratio(ratio_max or 0)}"
        )
        text = (
            f"“{quote}” ≈ {span}/giờ{per}, gấp {ratio} lần {cfg['average']['label_vi']} "
            f"(≈ {_money(avg)}/giờ): mức {band_vi}"
        )
        if points and easy:
            text += " trong khi tin không yêu cầu kinh nghiệm/việc nhẹ."
        elif skilled:
            text += "; tin có yêu cầu kinh nghiệm/chuyên môn cụ thể nên không cộng điểm."
        else:
            text += "."
    return WageAnalysis(
        quote=quote[:120],
        unit=unit,
        min_vnd=low,
        max_vnd=high,
        hours_per_day=hours[0] if hours else None,
        hours_assumed=hours is None,
        hourly_min=hourly_min,
        hourly_max=hourly_max,
        average_hourly=avg,
        minimum_hourly_lowest=lowest_min,
        ratio_min=ratio_min,
        ratio_max=ratio_max,
        band=band,
        band_vi=band_vi,
        easy_work=easy,
        skilled=skilled,
        points=points,
        explanation_vi=text[:400],
    )


def _hours_text(hours: tuple[float, float]) -> str:
    low, high = (f"{h:g}".replace(".", ",") for h in hours)
    return low if low == high else f"{low}–{high}"
