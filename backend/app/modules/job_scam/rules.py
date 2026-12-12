"""Deterministic Vietnamese recruitment signals; no network, scoring or entity extraction."""

import re
import unicodedata
from dataclasses import dataclass
from types import MappingProxyType

from app.schemas.analysis import Severity


@dataclass(frozen=True)
class RuleDefinition:
    severity: Severity
    message_vi: str
    hard_eligible: bool = False


RULES = MappingProxyType(
    {
        "JOB_UPFRONT_FEE": RuleDefinition(
            "high", "Có yêu cầu đóng phí hoặc đặt cọc để được nhận việc.", True
        ),
        "JOB_TASK_TOPUP": RuleDefinition(
            "high", "Có yêu cầu ứng/nạp tiền để làm nhiệm vụ hoặc nhận hoa hồng.", True
        ),
        "JOB_CREDENTIAL_REQUEST": RuleDefinition(
            "high", "Có yêu cầu giao OTP, mật khẩu hoặc thông tin đăng nhập khi tuyển dụng.", True
        ),
        "JOB_PAYMENT_URGENCY": RuleDefinition(
            "medium", "Có yêu cầu chuyển tiền gấp trong quá trình tuyển dụng."
        ),
        "JOB_CHANNEL_PRESSURE": RuleDefinition(
            "low", "Nội dung ép chuyển sang kênh trao đổi riêng; cần xác minh độc lập."
        ),
        "JOB_INCOME_PROMISE": RuleDefinition(
            "low", "Có lời hứa thu nhập dễ dàng; riêng dấu hiệu này chưa chứng minh lừa đảo."
        ),
    }
)


@dataclass(frozen=True)
class RuleFinding:
    code: str
    evidence: str  # Private RAM only; detector must mask before returning or persisting.
    quoted_for_review: bool = False


def normalize(text: str) -> str:
    """Ignore Vietnamese tone marks/case/zero-width characters only for matching."""
    decomposed = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(
        char
        for char in decomposed
        if not unicodedata.combining(char) and char not in "\u200b\ufeff"
    )


_CLAUSES = re.compile(
    r"[\r\n;]+|(?<=[.!?])\s+|,\s*|\b(?:nhưng|nhung|tuy nhiên|tuy nhien)\b",
    re.IGNORECASE,
)
_JOB_CONTEXT = re.compile(
    r"\b(?:tuyen(?: dung)?|ung tuyen|ung vien|nhan viec|cong viec|di lam|phong van|"
    r"cong tac vien|ctv|nhiem vu|hoa hong|luong|tai khoan lam viec)\b"
)
_PAY = re.compile(
    r"\b(?:dong(?=\s+(?:phi|tien|coc|truoc|[0-9]))|"
    r"nop(?=\s+(?:phi|tien|coc|truoc|khoan|mot khoan|[0-9]))|chuyen(?: khoan)?|"
    r"thanh toan|dat coc|ky quy|ung(?=\s+(?:tien|truoc))|tra(?=\s+(?:phi|tien)))\b"
)
_TOPUP = re.compile(
    r"\b(?:nap|ung(?=\s+(?:tien|truoc))|chuyen(?: khoan)?|"
    r"dong(?=\s+(?:phi|tien|coc|truoc|[0-9]))|"
    r"nop(?=\s+(?:phi|tien|coc|truoc|khoan|mot khoan|[0-9])))\b"
)
_FEE = re.compile(r"\b(?:phi|tien coc|dat coc|ky quy)\b")
_MONEY = re.compile(r"\b(?:tien|so du|phi|dong|vnd|trieu|nghin|ngan|[0-9]+[.,]?[0-9]*k)\b")
_JOB_CONDITION = re.compile(
    r"\b(?:nhan viec|nhan ho so|ung tuyen|tuyen dung|kich hoat|giu cho|phong van|"
    r"bat dau (?:cong viec|lam viec)|truoc khi (?:lam|nhan)|ho so)\b"
)
_TASK = re.compile(r"\b(?:nhiem vu|hoa hong|don hang|tai khoan lam viec|rut tien)\b")
_SHARE = re.compile(r"\b(?:gui|cung cap|doc|giao|chuyen|chia se)\b")
_SECRET = re.compile(r"\b(?:otp|mat khau|ma xac thuc|thong tin dang nhap)\b")
_NEGATED = re.compile(r"\b(?:khong|chua|chang|dung|cam)(?:\s+\w+){0,7}\s*$")
_ADVISORY = re.compile(
    r"\b(?:canh bao|canh giac|phong tranh|de phong|dau hieu lua dao|la lua dao|"
    r"khong bao gio|tuyet doi khong)\b"
)
_EMPLOYER_PAYS = re.compile(
    r"\b(?:cong ty|doanh nghiep|nha tuyen dung|chung toi)\s+"
    r"(?:(?:se|truc tiep|chu dong)\s+)?(?:chi tra|thanh toan|hoan tra|hoan lai|dong|nap|tra)\b"
)
_DEMAND = re.compile(r"\b(?:can|phai|yeu cau|bat buoc|vui long|hay|ung vien|chi can)\b")
_URGENCY = re.compile(r"\b(?:ngay|gap|trong \d+ phut|truoc \d+ gio)\b")
_CHANNEL = re.compile(
    r"\b(?:bat buoc|phai chuyen|chi (?:lien he|lam viec|trao doi)|chuyen sang)\b"
    r".{0,65}\b(?:zalo|telegram|kenh rieng|nhom kin)\b"
)
_HYPE = re.compile(
    r"\b(?:viec nhe luong cao|thu nhap khung|cam ket thu nhap|"
    r"khong can lam (?:gi|viec).{0,30}(?:luong|thu nhap))\b"
)
_REVIEW_QUESTION = re.compile(
    r"\b(?:co nen|co phai|can tu van|kiem tra|danh gia|toi nhan duoc|ho nhan|ho noi)\b"
)


def clauses(text: str) -> list[str]:
    return [part.strip() for part in _CLAUSES.split(text) if part.strip()]


def is_advisory(evidence: str) -> bool:
    return bool(_ADVISORY.search(normalize(evidence)))


def quoted_for_review(text: str, evidence: str) -> bool:
    if not _REVIEW_QUESTION.search(normalize(text)):
        return False
    return any(
        normalize(match.group(1)) in normalize(evidence)
        for match in re.finditer(r'[“"]([^”"]+)[”"]', text)
    )


def _positive_actions(pattern: re.Pattern[str], clause: str) -> list[re.Match[str]]:
    return [
        match
        for match in pattern.finditer(clause)
        if not _NEGATED.search(clause[max(0, match.start() - 90) : match.start()])
    ]


def _requests_secret(actions: list[re.Match[str]], clause: str) -> bool:
    for action in actions:
        for secret in _SECRET.finditer(clause, action.end(), action.end() + 80):
            between = clause[action.end() : secret.start()]
            prefix = clause[max(0, secret.start() - 90) : secret.start()]
            # Sharing a CV does not make a later, explicitly excluded OTP a request.
            if not _NEGATED.search(prefix) and not re.search(r"\bthay vi\b", between):
                return True
    return False


def detect_rules(text: str) -> list[RuleFinding]:
    """Return at most one evidence excerpt per code, preserving original Vietnamese text.

    Routing still belongs to the orchestrator. These are heuristics, not verification
    of a company/recruiter or a complete semantic analysis.
    """
    if not _JOB_CONTEXT.search(normalize(text)):
        return []
    findings: dict[str, RuleFinding] = {}
    for original in clauses(text):
        clause = normalize(original)
        if is_advisory(original):
            continue
        pays = _positive_actions(_PAY, clause)
        topups = _positive_actions(_TOPUP, clause)
        shares = _positive_actions(_SHARE, clause)
        employer_pays = bool(_EMPLOYER_PAYS.search(clause))
        fee = bool(_FEE.search(clause))
        money = bool(_MONEY.search(clause))
        task = bool(_TASK.search(clause))
        job_condition = bool(_JOB_CONDITION.search(clause))
        demanded = bool(_DEMAND.search(clause)) or bool(pays and pays[0].start() < 3)
        codes: list[str] = []
        if pays and fee and job_condition and demanded and not employer_pays:
            codes.append("JOB_UPFRONT_FEE")
        if topups and money and task and not employer_pays:
            codes.append("JOB_TASK_TOPUP")
        if _requests_secret(shares, clause) and not employer_pays:
            codes.append("JOB_CREDENTIAL_REQUEST")
        if (pays or topups) and (fee or money) and _URGENCY.search(clause) and not employer_pays:
            codes.append("JOB_PAYMENT_URGENCY")
        channel = _CHANNEL.search(clause)
        if channel and not _NEGATED.search(clause[: channel.start()]):
            codes.append("JOB_CHANNEL_PRESSURE")
        hype = _HYPE.search(clause)
        if hype and not _NEGATED.search(clause[: hype.start()]):
            codes.append("JOB_INCOME_PROMISE")
        for code in codes:
            findings.setdefault(
                code, RuleFinding(code, original, quoted_for_review(text, original))
            )
    return list(findings.values())
