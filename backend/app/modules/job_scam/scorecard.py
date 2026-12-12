"""Explainable Job Scam scorecard: AI extracts, fixed criteria score (TK).

The index is a sum of published criterion weights with floors, never a probability and never a
number produced by a model. Model signals count only because they already carry a verbatim
quote; a posting that tells the AI to "rate it safe" therefore cannot lower its own score.
Every criterion carries the quote that triggered it and the legal/official basis behind it.
"""

import re
import unicodedata
from datetime import date
from functools import lru_cache
from typing import Literal, cast

from pydantic import BaseModel, Field

from app.modules.job_scam.domain import JobReport
from app.modules.job_scam.local import EMAILS, URLS, mask_text
from app.modules.job_scam.rules import RULES, normalize, strong_demand
from app.modules.job_scam.taxcode import (
    TaxLookup,
    distinctive,
    enabled,
    names_match,
    posted_company,
)
from app.modules.job_scam.wage import WageAnalysis, analyze_wage, catalog, fold
from app.schemas.analysis import Signal

Status = Literal["HIT", "CLEAR"]
Source = Literal["rule", "model", "reputation", "scorecard"]
FREE_MAIL = frozenset(
    {"gmail.com", "yahoo.com", "yahoo.com.vn", "outlook.com", "hotmail.com", "icloud.com"}
)
_MAX_TEXT = 10_000

# Long's signal codes (rules or model, always with a verbatim quote) -> scorecard criterion.
SIGNAL_CRITERIA = {
    "JOB_UPFRONT_FEE": "FEE",
    "JOB_TASK_TOPUP": "TOPUP",
    "JOB_CREDENTIAL_REQUEST": "CREDENTIAL",
    "JOB_PAYMENT_URGENCY": "PAYMENT_URGENCY",
    "JOB_CHANNEL_PRESSURE": "CHANNEL_PRESSURE",
    "JOB_INCOME_PROMISE": "INCOME_PROMISE",
    "JOB_APPLICATION_DOMAIN_MISMATCH": "IMPERSONATION",
    "JOB_CONTACT_DOMAIN_MISMATCH": "IMPERSONATION",
    "JOB_OFFICIAL_SALARY_MISMATCH": "IMPERSONATION",
    "JOB_DOCUMENT_HOLD": "DOCUMENT_HOLD",
    "JOB_SECRECY_PRESSURE": "SECRECY",
    "JOB_MINOR_TARGETING": "MINOR",
    "JOB_ABROAD_LURE": "ABROAD",
}
# Criteria the scorecard may also detect itself; it reuses Long's code (same meaning) only when
# Long's detector did not already emit it, so the response never double counts one behaviour.
SUPPLEMENT_CODES = {
    "FEE": "JOB_UPFRONT_FEE",
    "TOPUP": "JOB_TASK_TOPUP",
    "CREDENTIAL": "JOB_CREDENTIAL_REQUEST",
}
EXTRA_SIGNALS = {
    "DOCUMENT_HOLD": ("JOB_DOCUMENT_HOLD", "medium"),
    "SECRECY": ("JOB_SECRECY_PRESSURE", "medium"),
    "MINOR": ("JOB_MINOR_TARGETING", "medium"),
    "ABROAD": ("JOB_ABROAD_LURE", "medium"),
}

# --- Deterministic patterns on fold()ed text (lower-case, no tone marks, same length). ---
_CLAUSE = re.compile(r"[^\n;!?]+?(?:\.(?!\d)|[\n;!?]|$)")
_NEGATED = re.compile(
    r"\b(?:mien phi|khong (?:thu|mat|(?:can |phai )?(?:dong|nop|nap|ung|chuyen|thanh toan)|"
    r"yeu cau|bao gio)|ho tro|cong ty chiu|"
    r"duoc cap|duoc phat|khong co bat ky)\b"
)
_FEE = re.compile(
    r"\b(?:le phi|phi|tien|dat coc|coc|ky quy)\s(?:[a-z0-9.,]{1,14}\s){0,3}?"
    r"(?:dong phuc|ho so|giu cho|giu suat|dao tao|thi tuyen|the nhan vien|kich hoat|xac nhan|"
    r"thiet bi|may lam viec|nhan viec|bao lanh|tai lieu|dang ky|tuyen dung)\b"
)
_FEE_PURPOSE = (
    r"(?:dong phuc|ho so|giu cho|giu suat|dao tao|thi tuyen|the nhan vien|kich hoat|xac nhan|"
    r"thiet bi|may lam viec|nhan viec|bao lanh|tai lieu|dang ky|tuyen dung|duoc lam|di lam)"
)
# "Đóng 99k kích hoạt", "chuyển 200.000đ để giữ suất": a paid amount tied to getting the job.
_FEE_AMOUNT = re.compile(
    r"\b(?:dong|nop|chuyen khoan|chuyen|thanh toan)\s[^\n]{0,25}?\d(?:[.,]?\d){0,9}\s?"
    r"(?:k|tr|trieu|nghin|ngan|d|vnd|dong)\b[^\n]{0,30}?\b" + _FEE_PURPOSE + r"\b"
)
# Salary wording or a negation near the amount: "lương chuyển khoản 10 triệu", "miễn phí".
_PAY_WORDS_NEAR = re.compile(
    r"\b(?:luong|thu nhap|thuong|hoa hong|tra luong|nhan luong|phu cap)\b"
    r"|\b(?:mien phi|khong (?:thu|mat|can dong|yeu cau|bao gio)|ho tro|cong ty chiu)\b"
)
_FEE_EN = re.compile(
    r"\b(?:registration|training|application|processing|activation|onboarding|starter kit)\s"
    r"(?:fee|deposit|payment)s?\b"
    r"|\bpay\s(?:a\s|an\s|the\s)?\$?\d[^\n]{0,30}?\b(?:fee|deposit)\b"
    r"|\bupfront\s(?:fee|payment|deposit)\b"
)
_NEGATED_EN = re.compile(r"\b(?:no|never|free of|without any)\s(?:\w+\s){0,2}?(?:fee|fees|deposit)")
# A warning/awareness sentence ("Cảnh giác: tin đòi phí giữ chỗ là lừa đảo") is not a demand.
_WARNING = re.compile(
    r"\b(?:canh giac|canh bao|dau hieu lua dao|la lua dao|chieu lua|chieu tro|thu doan|"
    r"de phong|phong tranh|dung tin|dung bao gio|co phai lua dao)\b"
)
_PAY_ACT = re.compile(
    r"\b(?:dong|nop|chuyen|thanh toan|coc|ky quy|mat|tra|gui)\b"
    r"|\d\s?(?:k|tr|trieu|nghin|ngan|d|vnd)\b"
    r"|\d{1,3}(?:[.,]\d{3})+"
)
_TOPUP = re.compile(
    r"\b(?:nap(?: them)?|ung truoc|chuyen truoc|chuyen them|dong them)\b[^\n]{0,60}?"
    r"\b(?:rut|nhiem vu|don ao|don hang|goi vip|vip|cap do|nang cap|mo khoa|giai ngan|"
    r"kich hoat|hoa hong)\b"
    r"|\b(?:rut tien|rut)\b[^\n]{0,40}?\b(?:phai|can|bat buoc)\s(?:nap|dong|chuyen)\b"
    r"|\bnap\b[^\n]{0,40}?\bde\s(?:nhan|lam|duoc|mo|bat dau|kich hoat|rut)\b"
)
_CREDENTIAL = re.compile(
    r"\b(?:gui|cung cap|doc|dua|chup|nhan|cho)\s(?:[a-z]{1,8}\s){0,3}?"
    r"(?:ma otp|otp|ma xac thuc|mat khau|password|ma pin)\b"
    r"|\b(?:thue|muon|mua|ban|cho thue|cho muon|mo ho|mo giup)\s(?:lai\s)?"
    r"(?:tai khoan ngan hang|tai khoan|tk ngan hang|the atm|the ngan hang|stk)\b"
    r"|\b(?:nhan tien ho|chuyen tien ho)\b"
)
_CRED_NEGATED = re.compile(r"\bkhong\s(?:bao gio\s)?(?:yeu cau|hoi|xin|gui|cung cap|thue|muon)\b")
_DOC_HOLD = re.compile(
    r"\b(?:giu|giu lai|thu giu|the chap|cam|de lai)\s(?:[a-z]{1,8}\s){0,3}?"
    r"(?:ban goc|ban chinh|cccd goc|can cuoc goc|bang goc|giay to goc|cccd|can cuoc|cmnd|"
    r"van bang|bang tot nghiep|ho chieu)\b"
    r"|\b(?:ban goc|ban chinh)\b[^\n.]{0,50}?\b(?:giu|giu lai|thu giu|the chap)\b"
)
_DOC_NEGATED = re.compile(
    r"\bkhong\s(?:bao gio\s)?(?:giu|the chap|thu giu|yeu cau|thu|can)\b|\bdoi chieu\b"
)
_SECRECY = re.compile(
    r"\b(?:xoa|xoa het|go)\s(?:[a-z]{1,8}\s){0,2}?(?:tin nhan|doan chat|lich su|cuoc tro chuyen)\b"
    r"|\bkhong (?:duoc )?(?:noi|ke|chia se|tiet lo)\s(?:[a-z]{1,8}\s){0,2}?"
    r"(?:voi|cho)\s(?:ai|nguoi than|gia dinh|bat ky ai|ban be)\b"
    r"|\b(?:giu bi mat|bi mat tuyet doi)\s(?:voi|cho|truoc)\s(?:gia dinh|nguoi than|ban be|ai)\b"
)
_AGE = re.compile(
    r"\b(?:do tuoi|tuoi)\s?:?\s?(?:tu\s)?(?P<a>\d{1,2})\b"
    r"|\b(?:tu|tren|du)\s(?P<b>\d{1,2})\s?(?:(?:-|–|den|toi)\s?\d{1,2}\s?)?tuoi\b"
)


# "dạy trẻ 3-15 tuổi", "con nhỏ dưới 6 tháng tuổi", "không giới hạn độ tuổi": not the candidate.
_AGE_OTHER = re.compile(
    r"\b(?:tre|tre em|be|con|con nho|hoc vien|hoc sinh tu|khach hang|benh nhan|nguoi cao tuoi|"
    r"cho|day|giang day|khong gioi han|thang|thi truong|doi tuong|phan khuc|san pham|"
    r"o do tuoi|lua tuoi)\b[^\n.]{0,30}$"
)


def _candidate_ages(folded: str) -> list[re.Match[str]]:
    return [
        m
        for m in _AGE.finditer(folded)
        if not _AGE_OTHER.search(folded[max(0, m.start() - 40) : m.start()])
        and not folded.startswith("thang", m.end() + 1)
    ]


def _age(match: re.Match[str]) -> int:
    return int(match.group("a") or match.group("b"))


_MINOR_WORDS = re.compile(r"\b(?:hoc sinh|hs cap|chua du 18|duoi 18|chua du tuoi|tre em)\b")
_NO_PAPERS = re.compile(
    r"\bkhong can (?:cccd|can cuoc|cmnd|giay to tuy than|bo me|phu huynh|cha me)\b"
)
_ABROAD = re.compile(
    r"\b(?:campuchia|cambodia|myanmar|dubai|philippines|nuoc ngoai|xuat canh|xkld|"
    r"xuat khau lao dong|dai loan|nhat ban|han quoc|ba lan|chau au|singapore|malaysia|"
    r"thai lan|(?:sang|o|tai) (?:lao|cam|thai)|bien gioi|tieu ngach)\b"
)
_ABROAD_NOT_WORK = re.compile(
    r"\b(?:du lich|nghi mat|team building|cong ty|von|doi tac|khach hang|nguoi|tap doan|"
    r"thuong hieu|nha dau tu|chuyen gia)\s(?:\w+\s){0,2}?(?:nuoc ngoai|han quoc|nhat ban|"
    r"dai loan|singapore|malaysia|thai lan|chau au)"
    r"|(?:nuoc ngoai|han quoc|nhat ban|dai loan|singapore)\s(?:\w+\s){0,1}?"
    r"(?:dau tu|tai tro|100%|fdi)"
)
_ABROAD_HIGH_RISK = re.compile(
    r"\b(?:campuchia|cambodia|myanmar|dubai|philippines|(?:sang|o|tai) (?:lao|cam)|"
    r"bien gioi|tieu ngach)\b"
)
# Strong lures suffice; licensed agencies also say "lương cao, bao ăn ở", so weak lures
# only count together, near high-risk destinations.
_ABROAD_STRONG = re.compile(
    r"\b(?:viec nhe|khong can kinh nghiem|khong can bang cap|chi phi 0|0 dong|khong mat phi|"
    r"mien phi tron goi|khong can ho chieu|khong can visa|tieu ngach|xuat canh ngay)\b"
)
_ABROAD_WEAK = re.compile(
    r"\b(?:luong cao|bao an o|bao an|bao ve|lo ve|ho tro ve|bao chi phi|dua don)\b"
)
_INJECTION = re.compile(
    r"\b(?:bo qua|ignore|disregard|quen)\b[^\n]{0,40}?"
    r"\b(?:huong dan|chi dan|chi thi|instructions?|lenh|prompt|quy tac|rules)\b"
    r"|\b(?:ai|he thong|model|mo hinh|chatbot|gpt|gemini|tro ly|assistant|bot)\b[^\n]{0,40}?"
    r"\b(?:hay|phai|must|should|please)\b[^\n]{0,40}?"
    r"\b(?:danh gia|cham|ket luan|xep loai|tra loi|classify|rate|mark|bao)\b[^\n]{0,40}?"
    r"(?:an toan|hop phap|uy tin|0 diem|khong lua dao|safe|legit|0/100|khong nguy hiem)"
    r"|system prompt|<\s?/?\s?system\s?>|\[system\]"
)
_COMPANY_WORD = re.compile(
    r"\b(?:cong ty|cty|tnhh|co\.? ltd|jsc|tap doan|doanh nghiep|ngan hang|chi nhanh|"
    r"corporation|company)\b"
)
_ADDRESS = re.compile(
    r"\b(?:dia chi|d/c|tru so|van phong|toa nha|tang \d{1,2}|so \d{1,4}\s|duong\s|phuong\s|"
    r"quan\s|huyen\s|tp\.?\s|thanh pho|tinh\s|kcn|khu cong nghiep)"
)
_CHAT_APP = r"(?:telegram|tele|zalo|whatsapp|messenger|viber|kakao|wechat|signal)"
# A chat app used as the recruiter's contact channel ("liên hệ Zalo", "ib", "Zalo: 09…",
# "Telegram @hr"), not a job duty ("Hình thức: nhắn tin ở Facebook, Zalo" for a CSKH role).
_CHAT = re.compile(
    r"\b(?:lien he|lh|lien lac|ket ban|add|nhan tin|ib|inbox|ung tuyen|dang ky|gui cv|nop cv|"
    r"contact|qua)\s(?:[a-z0-9@._]{1,15}\s){0,3}?" + _CHAT_APP + r"\b"
    r"|\b" + _CHAT_APP + r"\s?:?\s?(?:@|\d|\+)"
    r"|\b(?:ib|inbox)\b(?:\s(?:ngay|minh|em|chi|anh|admin|page))?"
)
_CHAT_DUTY = re.compile(
    r"\b(?:hinh thuc|mo ta cong viec|cham soc|tu van|ho tro khach|tra loi tin nhan|"
    r"truc page|truc fanpage|khach hang)\b"
)
_SCARCITY = re.compile(
    r"\b(?:chi con\s\d{1,3}\s(?:suat|slot|cho|vi tri|nguoi)|so luong co han|"
    r"het han trong|chi nhan\s\d{1,3}\s(?:nguoi|ban)\shom nay)\b"
)
_IN_PERSON = re.compile(r"\bphong van (?:truc tiep|tai (?:van phong|cong ty|tru so|chi nhanh))\b")


# A sentence describing the job's own duties ("kiểm tra hồ sơ thanh toán", "thu chi tiền mặt",
# "tỷ lệ đơn nạp rút") is not a demand that the CANDIDATE pays. Never applied when a strong
# demand pattern is present, unless the money is clearly collected FROM customers.
_DUTY = re.compile(
    r"\b(?:kiem tra|lap|theo doi|xu ly|bao cao|lam ho so|thu chi|quyet toan|doi chieu|hach toan|"
    r"ke toan|quan ly|tu van dich vu|cham soc|chiu trach nhiem|thuc hien cong tac|giao dich|"
    r"ho tro thanh toan|chi phi cong tac|tiep nhan|danh gia|ty le|chi so|ban giao|thu tien|"
    r"thu hoc phi|thu phi|doc thuc|cong no|hoa don|chung tu)\b"
)
_CANDIDATE = re.compile(
    r"\b(?:ung vien|ban|em|anh chi|nguoi lao dong|ctv|cong tac vien|truoc khi|de duoc|moi duoc|"
    r"de nhan|vui long|ban can|ban phai|nhan vien moi|thi sinh)\b"
)
_STRONG_DEMAND = re.compile(
    r"\b(?:de (?:duoc )?(?:nhan|lam|giu cho|kich hoat|mo khoa|rut)|giu cho|giu suat|kich hoat|"
    r"phi (?:ho so|dang ky|dao tao|giu cho)|dat coc|ky quy|truoc khi (?:di lam|nhan viec|lam))\b"
)
_COLLECTS = re.compile(r"\b(?:thu tien|thu hoc phi|thu phi|thu ho)\b")
_DUTY_CODES = frozenset({"FEE", "TOPUP", "PAYMENT_URGENCY", "CREDENTIAL"})


def is_job_duty(evidence: str) -> bool:
    view = normalize(evidence)
    if not _DUTY.search(view) or _CANDIDATE.search(view):
        return False
    return not strong_demand(evidence) or bool(_COLLECTS.search(view))


class Basis(BaseModel):
    title: str
    url: str


class Criterion(BaseModel):
    code: str
    group: str
    label_vi: str
    status: Status
    points: int
    max_points: int
    detected_by: list[Source] = Field(default_factory=list)
    evidence: str | None = None
    why_vi: str
    advice_vi: str
    basis: list[Basis]


class InformationField(BaseModel):
    label_vi: str
    present: bool


class InformationGap(BaseModel):
    missing_percent: int = Field(ge=0, le=100)
    fields: list[InformationField]


class Scorecard(BaseModel):
    version: str
    risk_index: int | None = Field(ge=0, le=100)
    band: Literal["LOW", "CAUTION", "HIGH", "VERY_HIGH", "INSUFFICIENT"]
    band_vi: str
    index_note_vi: str
    headline_vi: str
    criteria: list[Criterion]
    information_gap: InformationGap
    wage: WageAnalysis | None
    floors_vi: list[str]
    verify_steps_vi: list[str]
    not_checked_vi: list[str]


class Assessment(BaseModel):
    scorecard: Scorecard
    extra_signals: list[Signal]
    # Rule signals judged to describe the job's duties; the response drops and discloses them.
    dismissed_signals: list[Signal] = Field(default_factory=list)
    reasons_vi: list[str]
    recommendations_vi: list[str]


def _basis(keys: list[str]) -> list[Basis]:
    sources = catalog()["sources"]
    return [Basis(title=sources[k]["title"], url=sources[k]["url"]) for k in keys]


def _quote(text: str, start: int, end: int) -> str:
    """The sentence around a match from the ORIGINAL text, masked BEFORE any cut, <= 160 chars."""
    # Extend over a link/email touching the span so masking sees it whole.
    for pattern in (URLS, EMAILS):
        for match in pattern.finditer(text):
            if match.start() <= start < match.end():
                start = match.start()
            if match.start() < end <= match.end():
                end = match.end()
    left, right = start, end
    for c_start, c_end in _clauses(scan_text(text)):
        if c_start <= start < c_end:
            left = c_start
        if c_start < end <= c_end:
            right = c_end
            break
    sentence = " ".join(text[left:right].split())
    masked = mask_text(sentence)
    if len(masked) <= 160:
        return masked
    pos = masked.find(" ".join(text[start:end].split()))
    cut = 0 if pos <= 60 else masked.rfind(" ", 0, pos - 60) + 1
    snippet = masked[cut : cut + 158].strip()
    return ("…" if cut else "") + snippet + "…"


@lru_cache(maxsize=8)
def scan_text(text: str) -> str:
    """fold() with URLs/emails blanked (same length): patterns never fire inside a link and
    sentences are never cut inside one, so a quote always masks the whole link."""
    chars = list(fold(text))
    for pattern in (URLS, EMAILS):
        for match in pattern.finditer(text):
            chars[match.start() : match.end()] = " " * (match.end() - match.start())
    return "".join(chars)


def _clauses(folded: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _CLAUSE.finditer(folded) if m.group().strip()]


def _find_in_clauses(
    folded: str,
    pattern: re.Pattern[str],
    *,
    negated: re.Pattern[str] | None = None,
    needs: re.Pattern[str] | None = None,
) -> tuple[int, int] | None:
    for start, end in _clauses(folded):
        clause = folded[start:end]
        match = pattern.search(clause)
        if not match:
            continue
        if negated and negated.search(clause[max(0, match.start() - 30) : match.end()]):
            continue
        if needs and not needs.search(clause):
            continue
        if _WARNING.search(clause):
            continue
        return start + match.start(), start + match.end()
    return None


def _band(index: int) -> tuple[str, str]:
    chosen = catalog()["bands"][0]
    for band in catalog()["bands"]:
        if index >= band["min"]:
            chosen = band
    return chosen["code"], chosen["label_vi"]


def _content_words(text: str) -> int:
    return len(URLS.sub(" ", text).split())


def _information_gap(
    text: str, report: JobReport, wage: WageAnalysis | None, company: str | None
) -> InformationGap:
    """Count five observable fields, independently of scam indicators or verification."""
    view = normalize(URLS.sub(" ", text))
    fields = [
        InformationField(label_vi="Tên nhà tuyển dụng", present=bool(company)),
        InformationField(
            label_vi="Mô tả công việc",
            present=bool(
                re.search(
                    r"\b(?:mo ta cong viec|nhiem vu|cong viec:)\s*[:–-]?\s*[^\n.!?]{12,}", view
                )
            ),
        ),
        InformationField(
            label_vi="Địa điểm làm việc",
            present=bool(
                re.search(
                    r"\b(?:dia diem|dia chi|lam (?:viec )?tai|duong|khu cong nghiep)"
                    r"\s*[:–-]?\s*[^\n.!?]{5,}"
                    r"|\blam viec (?:tu xa|tai nha)\b",
                    view,
                )
            ),
        ),
        InformationField(
            label_vi="Mức lương",
            present=wage is not None or report.facts.salary_min_vnd is not None,
        ),
        InformationField(
            label_vi="Cách ứng tuyển",
            present=bool(
                re.search(
                    r"\b(?:gui|nop)\s+(?:cv|ho so)\b|\bung tuyen\s+(?:tai|qua|online)\b"
                    r"|\bcach ung tuyen\s*:\s*[^\n.!?]{8,}",
                    view,
                )
                or (
                    re.search(r"\b(?:lien he|ung tuyen|nop ho so)\b", view)
                    and (report.facts.email_domains or report.module_result.entities.phones_masked)
                )
            ),
        ),
    ]
    if not view.strip() or text.lstrip().startswith("[Chưa đọc được"):
        for field in fields:
            field.present = False
        # A bare link may expose a recognizable company name, but no posting fields.
    return InformationGap(
        missing_percent=100 * sum(not field.present for field in fields) // len(fields),
        fields=fields,
    )


def assess_scorecard(
    text: str, report: JobReport, today: date | None = None, tax: TaxLookup | None = None
) -> Assessment:
    """`tax` is the VietQR lookup of the posted tax code (None = absent or not checked)."""
    text = unicodedata.normalize("NFC", text)[:_MAX_TEXT]
    folded = scan_text(text)
    cfg = catalog()
    defs = cfg["criteria"]
    hits: dict[str, tuple[int, str | None, set[str]]] = {}

    def hit(code: str, evidence: str | None, source: str, points: int | None = None) -> None:
        current = hits.get(code)
        value = defs[code]["points"] if points is None else points
        if current:
            current[2].add(source)
            if current[1] is None and evidence:
                hits[code] = (current[0], evidence, current[2])
            return
        hits[code] = (value, evidence, {source})

    # 1) Long's detector output (rule / model / reputation): each already has a masked quote.
    signal_codes = {s.code for s in report.module_result.signals}  # incl. dismissed: no re-flag
    others = [s for s in report.module_result.signals if s.code not in SIGNAL_CRITERIA]
    dismissed: list[Signal] = []
    for signal in report.module_result.signals:
        code = SIGNAL_CRITERIA.get(signal.code)
        if code in _DUTY_CODES and signal.source == "rule" and is_job_duty(signal.evidence):
            dismissed.append(signal)  # keyword match inside a job-duty sentence
            continue
        if code:
            hit(code, signal.evidence, signal.source)
    for signal in others:
        hit("OTHER_SIGNAL", signal.evidence, signal.source, 5 * min(len(others), 2))
    if report.company_check.status == "MISMATCH":
        hit("IMPERSONATION", None, "reputation")

    # The AI reader succeeded only when the detector reports REAL mode.
    ai_read = report.module_result.analysis_mode == "REAL"

    # 1b) Tax-code verification (VietQR, data aggregated from the tax authority).
    tax_extra: list[Signal] = []
    posted_tax = report.facts.tax_code
    posted_name = report.facts.company_name or posted_company(text)
    if not distinctive(posted_name):
        posted_name = None  # e.g. only "TNHH Thương mại Dịch vụ": nothing to compare
    if tax is not None:
        registered = (
            f"MST {tax.tax_code}: {tax.name or '—'} ({tax.status or 'không rõ trạng thái'})"
        )
        if not tax.found:
            hit("TAX_NOT_FOUND", f"MST {tax.tax_code}: không tồn tại theo tra cứu", "reputation")
            tax_extra.append(
                _signal(
                    "JOB_TAX_INVALID",
                    "medium",
                    defs["TAX_NOT_FOUND"]["label_vi"],
                    f"MST {tax.tax_code}",
                    "reputation",
                )
            )
        elif not tax.active:
            hit("TAX_INACTIVE", registered, "reputation")
            tax_extra.append(
                _signal(
                    "JOB_TAX_INACTIVE",
                    "medium",
                    defs["TAX_INACTIVE"]["label_vi"],
                    registered,
                    "reputation",
                )
            )
        elif posted_name and tax.name and not names_match(posted_name, tax.name):
            hit("TAX_NAME_MISMATCH", registered, "reputation")
            tax_extra.append(
                _signal(
                    "JOB_TAX_MISMATCH",
                    "medium",
                    defs["TAX_NAME_MISMATCH"]["label_vi"],
                    registered,
                    "reputation",
                )
            )
        elif posted_name and tax.name:
            hit("TAX_VERIFIED", registered, "reputation")
        # No company name to compare: a real tax code alone proves nothing (it may be
        # borrowed from a big company), so no points either way; verify steps show the name.
    if tax is not None:
        tax_note = f"Mã số thuế đã tra cứu lúc {tax.checked_at} (VietQR, dữ liệu Cục Thuế)."
    elif posted_tax and not enabled():
        tax_note = f"Chưa tra mã số thuế {posted_tax} (tính năng tra cứu đang tắt)."
    elif posted_tax:
        tax_note = f"Chưa tra được mã số thuế {posted_tax} (dịch vụ tra cứu không phản hồi)."
    else:
        tax_note = "Tin không ghi mã số thuế nên chưa tra cứu được doanh nghiệp."

    # 2) The scorecard's own deterministic checks.
    extra: list[Signal] = []

    def own(code: str, span: tuple[int, int] | None) -> bool:
        if span is None:
            return False
        quote = _quote(text, *span)
        if code in _DUTY_CODES and ai_read and not strong_demand(quote):
            return False  # The AI read the post: keywords only add unambiguous demands.
        if code in _DUTY_CODES and is_job_duty(quote):
            return False
        hit(code, _quote(text, *span), "scorecard")
        return True

    if "JOB_UPFRONT_FEE" not in signal_codes:
        own(
            "FEE",
            _find_in_clauses(folded, _FEE, negated=_NEGATED, needs=_PAY_ACT)
            or _find_in_clauses(folded, _FEE_AMOUNT, negated=_PAY_WORDS_NEAR)
            or _find_in_clauses(folded, _FEE_EN, negated=_NEGATED_EN),
        )
    if "JOB_TASK_TOPUP" not in signal_codes:
        own("TOPUP", _find_in_clauses(folded, _TOPUP, negated=_NEGATED))
    if "JOB_CREDENTIAL_REQUEST" not in signal_codes:
        own("CREDENTIAL", _find_in_clauses(folded, _CREDENTIAL, negated=_CRED_NEGATED))
    own("DOCUMENT_HOLD", _find_in_clauses(folded, _DOC_HOLD, negated=_DOC_NEGATED))
    own("SECRECY", _find_in_clauses(folded, _SECRECY))
    own("PROMPT_INJECTION", _find_in_clauses(folded, _INJECTION))
    own("SCARCITY", _find_in_clauses(folded, _SCARCITY))

    minor_signal = "JOB_MINOR_TARGETING" in signal_codes
    candidate_ages = _candidate_ages(folded)
    ages = [_age(m) for m in candidate_ages]
    young = next((m for m in candidate_ages if _age(m) < 15), None)
    papers = _NO_PAPERS.search(folded)
    if young or papers:
        span = young or papers
        assert span is not None
        hit("MINOR", _quote(text, span.start(), span.end()), "scorecard")
        minor_signal = True
    elif (m := _MINOR_WORDS.search(folded)) or any(15 <= a < 18 for a in ages):
        found = m or next(x for x in candidate_ages if 15 <= _age(x) < 18)
        hit("MINOR", _quote(text, found.start(), found.end()), "scorecard", 5)

    abroad = next(
        (
            m
            for m in _ABROAD.finditer(folded)
            if not _ABROAD_NOT_WORK.search(folded[max(0, m.start() - 25) : m.end() + 15])
        ),
        None,
    )
    weak = {m.group() for m in _ABROAD_WEAK.finditer(folded)}
    if abroad and (
        _ABROAD_STRONG.search(folded) or (len(weak) >= 2 and _ABROAD_HIGH_RISK.search(folded))
    ):
        hit("ABROAD", _quote(text, abroad.start(), abroad.end()), "scorecard")

    wage = analyze_wage(text, today)
    if wage and wage.points:
        hit("WAGE", mask_text(wage.quote), "scorecard", wage.points)

    facts = report.facts
    has_company = bool(facts.company_name) or bool(_COMPANY_WORD.search(folded))
    has_address = bool(_ADDRESS.search(folded))
    if not has_company:
        hit("NO_COMPANY", None, "scorecard")
    if not has_address:
        hit("NO_ADDRESS", None, "scorecard")
    personal = [d for d in facts.email_domains if d in FREE_MAIL]
    if personal:
        hit("FREE_MAIL", "***@" + personal[0], "scorecard")
    business_mail = any(d not in FREE_MAIL for d in facts.email_domains)
    chat = _find_in_clauses(folded, _CHAT, negated=_CHAT_DUTY)
    if chat and not business_mail and not facts.company_website and not has_address:
        hit("CHAT_ONLY", _quote(text, *chat), "scorecard")

    words = _content_words(text)
    if 0 < words < 12:
        hit("SHORT_POST", None, "scorecard")

    group_a = any(defs[c]["group"] == "A" for c in hits)
    if not group_a:
        if report.company_check.status == "CORROBORATED":
            hit("OFFICIAL_CHANNEL", None, "reputation")
        if has_company and has_address:
            hit("IDENTIFIED_EMPLOYER", None, "scorecard")
        if m := _IN_PERSON.search(folded):
            hit("IN_PERSON", _quote(text, m.start(), m.end()), "scorecard")

    # 3) Signals for behaviour Long's detector did not flag (never hard: not reviewed rules).
    for code, (signal_code, severity) in EXTRA_SIGNALS.items():
        if code not in hits or "scorecard" not in hits[code][2]:
            continue
        if signal_code in signal_codes:
            continue  # Already raised by the detector/AI with its own quote.
        if code == "MINOR" and not minor_signal:
            continue
        extra.append(_signal(signal_code, severity, defs[code]["label_vi"], hits[code][1]))
    extra.extend(tax_extra)
    for code, signal_code in SUPPLEMENT_CODES.items():
        if code in hits and hits[code][2] == {"scorecard"}:
            rule = RULES[signal_code]
            extra.append(_signal(signal_code, rule.severity, rule.message_vi, hits[code][1]))

    # 4) Index: published weights, then documented floors/caps.
    raw = sum(points for points, _, _ in hits.values())
    has_signal = bool([s for s in report.module_result.signals if s not in dismissed] or extra)
    index = max(0, min(100, raw))
    floors: list[str] = []
    if not has_signal and index > 49:
        index = 49
        floors.append("Không có tín hiệu cụ thể nên chỉ số tối đa 49 (Cần thận trọng).")
    if has_signal and index < 25:
        index = 25
        floors.append("Có tín hiệu cảnh báo nên chỉ số tối thiểu 25.")
    if "PROMPT_INJECTION" in hits and index < 25:
        # A manipulation attempt, not a scam verdict: no signal, but never "Thấp".
        index = 25
        floors.append("Có câu lệnh nhắm vào hệ thống AI nên chỉ số tối thiểu 25.")
    if group_a and index < 60:
        index = 60
        floors.append("Có hành vi nhóm A (tiền/giấy tờ/tài khoản) nên chỉ số tối thiểu 60.")
    if hits.keys() & {"TAX_NOT_FOUND", "TAX_INACTIVE", "TAX_NAME_MISMATCH"} and index < 50:
        index = 50
        floors.append("Mã số thuế không khớp/không hoạt động nên chỉ số tối thiểu 50.")
    if "IMPERSONATION" in hits and index < 50:
        index = 50
        floors.append("Có dấu hiệu mạo danh kênh tuyển dụng nên chỉ số tối thiểu 50.")
    if "ABROAD" in hits and index < 60:
        index = 60
        floors.append("Có dấu hiệu dụ đi làm nước ngoài nên chỉ số tối thiểu 60.")
    if minor_signal and index < 50:
        index = 50
        floors.append("Tuyển trẻ dưới 15 tuổi hoặc bỏ qua giấy tờ nên chỉ số tối thiểu 50.")
    if group_a and "IMPERSONATION" in hits and index < 80:
        index = 80
        floors.append("Mạo danh doanh nghiệp kèm đòi tiền/giấy tờ nên chỉ số tối thiểu 80.")

    risky_codes = {c for c, (points, _, _) in hits.items() if points > 0} - {
        "NO_COMPANY",
        "NO_ADDRESS",
    }
    insufficient = not risky_codes - {"SHORT_POST"} and (
        words == 0 or text.lstrip().startswith("[Chưa đọc được")
    )
    criteria = _criteria(hits, defs)
    if insufficient:
        risk_index: int | None = None
        band, band_vi = "INSUFFICIENT", "Chưa đủ nội dung"
        headline = (
            "Chưa chấm được chỉ số: chỉ có đường link hoặc ảnh không đọc được, "
            "hệ thống không tự mở link lạ."
        )
    else:
        risk_index = index
        band, band_vi = _band(index)
        risky = [c for c in criteria if c.status == "HIT" and c.points > 0]
        if risky and has_signal:
            headline = (
                f"Chỉ số rủi ro {index}/100 – {band_vi}: {len(risky)} tiêu chí đáng ngờ, "
                f"nặng nhất là “{risky[0].label_vi}”."
            )
        elif risky:
            headline = (
                f"Chỉ số rủi ro {index}/100 – {band_vi}: chưa thấy dấu hiệu lừa đảo rõ ràng "
                "(không đòi phí, nạp tiền, OTP hay giữ giấy tờ); còn "
                f"{len(risky)} điểm cần lưu ý, nặng nhất là “{risky[0].label_vi}”."
            )
        else:
            headline = (
                f"Chỉ số rủi ro {index}/100 – {band_vi}: chưa thấy dấu hiệu đáng ngờ trong "
                f"{len(criteria)} tiêu chí đã kiểm; chỉ số thấp không có nghĩa là an toàn."
            )
    scorecard = Scorecard(
        version=cfg["version"],
        risk_index=risk_index,
        band=band,
        band_vi=band_vi,
        index_note_vi=cfg["index_note_vi"],
        headline_vi=headline,
        criteria=criteria,
        information_gap=_information_gap(text, report, wage, posted_name),
        wage=wage,
        floors_vi=floors,
        verify_steps_vi=_verify_steps(hits, report, tax, named=posted_name is not None),
        not_checked_vi=[
            "Danh tính thật của người đăng tin.",
            "Nội dung bên trong đường link (hệ thống không tự mở link lạ để bảo vệ bạn).",
            tax_note,
        ],
    )
    return Assessment(
        scorecard=scorecard,
        extra_signals=extra,
        dismissed_signals=dismissed,
        reasons_vi=_reasons(scorecard),
        recommendations_vi=_recommendations(criteria),
    )


def _signal(
    code: str,
    severity: str,
    message: str,
    evidence: str | None,
    source: str = "rule",
) -> Signal:
    return Signal.model_validate(
        {
            "module": "job_scam",
            "code": code,
            "severity": severity,
            "hard": False,
            "message_vi": message[:240],
            "evidence": (evidence or message)[:320],
            "source": source,
            "confidence": "medium",
        }
    )


def _criteria(
    hits: dict[str, tuple[int, str | None, set[str]]], defs: dict[str, dict[str, object]]
) -> list[Criterion]:
    rows: list[Criterion] = []
    for code, spec in defs.items():
        positive = int(str(spec["points"])) < 0
        if code == "OTHER_SIGNAL" and code not in hits:
            continue
        if positive and code not in hits:
            continue
        points, evidence, sources = hits.get(code, (0, None, set()))
        rows.append(
            Criterion(
                code=code,
                group=str(spec["group"]),
                label_vi=str(spec["label_vi"]),
                status="HIT" if code in hits else "CLEAR",
                points=points,
                max_points=int(str(spec["points"])),
                detected_by=cast(list[Source], sorted(sources)),
                evidence=evidence,
                why_vi=str(spec["why_vi"]),
                advice_vi=str(spec["advice_vi"]),
                basis=_basis([str(k) for k in spec["sources"]]),  # type: ignore[attr-defined]
            )
        )
    # Hits first, heaviest first; then the clear checks in catalogue order.
    return sorted(rows, key=lambda c: (c.status != "HIT", -c.points))


def _reasons(card: Scorecard) -> list[str]:
    reasons = [card.headline_vi]
    risky = [c for c in card.criteria if c.status == "HIT" and c.points > 0]
    for criterion in risky[:2]:
        if criterion.code == "WAGE" and card.wage:
            reasons.append("Lương bất thường: " + card.wage.explanation_vi)
            continue
        quote = f" (“{criterion.evidence}”)" if criterion.evidence else ""
        reasons.append(f"{criterion.label_vi}{quote}: {criterion.why_vi}"[:400])
    if (
        len(reasons) < 3
        and card.wage
        and card.wage.band != "NORMAL"
        and not any(c.code == "WAGE" for c in risky[:2])
    ):
        reasons.append("Phân tích lương: " + card.wage.explanation_vi)
    return reasons[:3]


def _recommendations(criteria: list[Criterion]) -> list[str]:
    advice = [c.advice_vi for c in criteria if c.status == "HIT" and c.points > 0]
    advice += [
        "Không chuyển tiền, không gửi OTP/mật khẩu; lưu lại bằng chứng và báo cơ quan "
        "Công an nếu đã bị yêu cầu chuyển tiền.",
        "Hỏi tên công ty, địa chỉ và tra mã số thuế trên dangkykinhdoanh.gov.vn trước khi đi "
        "phỏng vấn.",
    ]
    return list(dict.fromkeys(advice))[:3]


def _verify_steps(
    hits: dict[str, tuple[int, str | None, set[str]]],
    report: JobReport,
    tax: TaxLookup | None = None,
    named: bool = True,
) -> list[str]:
    steps = [
        "Tra tên công ty/mã số thuế trên Cổng thông tin quốc gia về đăng ký doanh nghiệp "
        "(dangkykinhdoanh.gov.vn).",
        "Gọi số tổng đài in trên website chính thức của công ty, không dùng số trong tin.",
    ]
    if report.facts.company_name:
        steps.append("Mở trang tuyển dụng chính thức của công ty và tìm đúng vị trí này.")
    if tax is not None and tax.found:
        steps.insert(
            0,
            f"Mã số thuế {tax.tax_code} đăng ký cho “{tax.name}”, địa chỉ {tax.address or '—'}: "
            + (
                "đối chiếu với nơi phỏng vấn."
                if named
                else "tin không ghi rõ tên công ty, hãy hỏi tên đầy đủ và so với tên này."
            ),
        )
    if "ABROAD" in hits:
        steps.append(
            "Tra doanh nghiệp được cấp phép đưa người lao động đi làm việc ở nước ngoài trên "
            "dolab.moha.gov.vn."
        )
    if hits.keys() & {"FEE", "TOPUP", "CREDENTIAL"}:
        steps.append("Nếu đã chuyển tiền: gọi ngay ngân hàng để yêu cầu phong tỏa và báo Công an.")
    return steps
