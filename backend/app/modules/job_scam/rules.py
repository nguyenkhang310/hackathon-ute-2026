"""Deterministic Vietnamese recruitment signals; no network, scoring or entity extraction."""

import re
import unicodedata
from dataclasses import dataclass
from types import MappingProxyType

from app.modules.job_scam.textnorm import is_toned, neutralise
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
        # Detected by the AI reader or the scorecard; never by detect_rules().
        "JOB_DOCUMENT_HOLD": RuleDefinition(
            "medium", "Có yêu cầu giữ/thế chấp bản chính giấy tờ tùy thân hoặc văn bằng."
        ),
        "JOB_SECRECY_PRESSURE": RuleDefinition(
            "medium", "Có yêu cầu giấu người thân hoặc xóa tin nhắn."
        ),
        "JOB_MINOR_TARGETING": RuleDefinition(
            "medium", "Tin nhắm tới người dưới 15 tuổi hoặc bỏ qua giấy tờ tùy thân."
        ),
        "JOB_ABROAD_LURE": RuleDefinition(
            "medium", "Có lời mời đi làm nước ngoài kiểu việc nhẹ lương cao, bỏ qua thủ tục."
        ),
    }
)


@dataclass(frozen=True)
class RuleFinding:
    code: str
    evidence: str  # Private RAM only; detector must mask before returning or persisting.
    quoted_for_review: bool = False
    requires_review: bool = False  # Adjacent clauses need semantic review before hard.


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
_MONEY = re.compile(
    r"\b(?:tien|so du|phi|dong|vnd|trieu|nghin|ngan(?!\s+hang)|[0-9]+[.,]?[0-9]*k)\b"
)
_JOB_CONDITION = re.compile(
    r"\b(?:nhan viec|nhan ho so|ung tuyen|tuyen dung|kich hoat|giu cho|phong van|"
    r"bat dau (?:cong viec|lam viec)|truoc khi (?:lam|nhan)|ho so)\b"
)
_TASK = re.compile(r"\b(?:nhiem vu|hoa hong|don hang|tai khoan lam viec|rut tien)\b")
# Require the payment and the release of job earnings in the same clause.
_WITHDRAWAL_PAYMENT = re.compile(
    r"\b(?:bu\s+(?:so du am|tien|\d[\d.,]*\s*(?:k|trieu|nghin|vnd|dong|d)\b)|"
    r"(?:thanh toan|dong|nop)\s+(?:tien\s+)?(?:thue|phi))"
    r"[^.!?;\n]{0,45}?\b(?:de|moi duoc|truoc khi)\s+"
    r"(?:he thong\s+)?(?:rut|giai ngan|mo khoa)\s+(?:tien|hoa hong|thu nhap)\b"
)
_SHARE = re.compile(r"\b(?:gui|cung cap|doc|giao|chuyen|chia se)\b")
_SECRET = re.compile(r"\b(?:otp|mat khau|ma xac thuc|thong tin dang nhap)\b")
_NEGATED = re.compile(r"\b(?:khong|chua|chang|dung|cam)(?:\s+\w+){0,7}\s*$")
_ADVISORY = re.compile(
    r"\b(?:canh bao|canh giac|phong tranh|de phong|dau hieu lua dao|la lua dao|"
    r"khong bao gio|tuyet doi khong)\b"
)
_PRETEXT = re.compile(r"^(?:de|nham)\s+(?:phong tranh|de phong)\s+(?:lua dao|mao danh|rui ro)\b")
_DIRECT_REQUEST = re.compile(
    r"\b(?:can|phai|yeu cau|bat buoc|vui long|hay)\s+"
    r"(?:(?:truc tiep|lap tuc|ngay)\s+)?"
)
_WARNING_JUDGMENT = re.compile(r"\b(?:la dau hieu lua dao|la lua dao)\b")
_NEXT_TASK = re.compile(
    r"^(?:sau do|khi do|nap xong)\s+(?:(?:ban|ung vien)\s+)?moi\s+"
    r"(?:(?:duoc|co the)\s+)?(?:nhan|mo|kich hoat|lam|thuc hien)\b"
)
_SELF_PAID = re.compile(r"\btu\s+(?:thanh toan|chi tra|tra phi)\b")
_PAPERWORK_FEE = re.compile(r"\bphi\s+(?:cong chung|chung thuc|sao y)\b")
_PUBLIC_OFFICE = re.compile(
    r"\btai\s+(?:co quan nha nuoc|uy ban|ubnd|van phong cong chung|phong cong chung)\b"
)
_RECRUITER_RECIPIENT = re.compile(
    r"\b(?:cho|vao|ve)\s+(?:nha tuyen dung|nguoi tuyen|cong ty|chung toi|"
    r"tai khoan|phong nhan su|nhan su|hr)\b"
)
_EMPLOYER_PAYS = re.compile(
    r"\b(?:cong ty|doanh nghiep|nha tuyen dung|chung toi)\s+"
    r"(?:(?:se|truc tiep|chu d[oq]ng)\s+)?(?:chi tra|thanh toan|hoan tra|hoan lai|dong|nap|tra)\b"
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


# Unambiguous demands that an AI review may NOT clear (anti prompt-injection safety net).
_STRONG_DEMAND = re.compile(
    r"\b(?:de (?:duoc )?(?:nhan|lam|giu cho|kich hoat|mo khoa|rut)|giu cho|giu suat|kich hoat|"
    r"phi (?:ho so|dang ky|dao tao|giu cho)|dat coc|ky quy|truoc khi (?:di lam|nhan viec|lam)|"
    r"nap (?:them|tien)|ma otp|mat khau)\b"
)


def strong_demand(text: str) -> bool:
    view = normalize(neutralise(text))
    return bool(_STRONG_DEMAND.search(view) or _positive_actions(_WITHDRAWAL_PAYMENT, view))


def clauses(text: str) -> list[str]:
    return [part.strip() for part in _CLAUSES.split(text) if part.strip()]


def is_advisory(evidence: str) -> bool:
    clause = normalize(evidence)
    if not _ADVISORY.search(clause):
        return False
    if _PRETEXT.search(clause) and not _WARNING_JUDGMENT.search(clause):
        for demand in _DIRECT_REQUEST.finditer(clause):
            if any(pattern.match(clause, demand.end()) for pattern in (_PAY, _TOPUP, _SHARE)):
                if not _NEGATED.search(clause[: demand.start()]):
                    return False  # A demand disguised as prevention is still a demand.
    return True


def _self_paid_paperwork(clause: str) -> bool:
    """Do not label a stated personal document cost as payment to the recruiter.

    This is text context, not verification that the office or fee is genuine.
    """
    return bool(
        _SELF_PAID.search(clause)
        and _PAPERWORK_FEE.search(clause)
        and _PUBLIC_OFFICE.search(clause)
        and not _RECRUITER_RECIPIENT.search(clause)
    )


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
    toned = is_toned(text)

    def view(part: str) -> str:
        # Tone-aware: "thăng tiến", "chuyên nghiệp", "kiểm tra", "dao động" are not money words.
        return normalize(neutralise(part, toned))

    parts = clauses(text)
    cursor = 0
    for index, original in enumerate(parts):
        start = text.index(original, cursor)
        cursor = start + len(original)
        clause = view(original)
        if is_advisory(original):
            continue
        pays = _positive_actions(_PAY, clause)
        topups = _positive_actions(_TOPUP, clause)
        shares = _positive_actions(_SHARE, clause)
        employer_pays = bool(_EMPLOYER_PAYS.search(clause))
        paperwork_cost = _self_paid_paperwork(clause)
        fee = bool(_FEE.search(clause))
        money = bool(_MONEY.search(clause))
        task = bool(_TASK.search(clause))
        job_condition = bool(_JOB_CONDITION.search(clause))
        demanded = bool(_DEMAND.search(clause)) or bool(pays and pays[0].start() < 3)
        linked_evidence: str | None = None
        if topups and money and demanded and not task and index + 1 < len(parts):
            following = parts[index + 1]
            next_start = text.index(following, cursor)
            separator = text[cursor:next_start]
            if original.endswith((".", "!", "?")):
                separator = original[-1] + separator
            # Only an explicit condition in the immediately adjacent clause;
            # never link unrelated paragraphs or scan the entire document.
            if (
                re.fullmatch(r"[,.!?][ \t]*", separator)
                and _NEXT_TASK.search(view(following))
                and _TASK.search(view(following))
                and not is_advisory(following)
                and next_start + len(following) - start <= 320
            ):
                task = True
                linked_evidence = text[start : next_start + len(following)]
        codes: list[str] = []
        if pays and fee and job_condition and demanded and not employer_pays and not paperwork_cost:
            codes.append("JOB_UPFRONT_FEE")
        if not employer_pays and (
            (topups and money and task) or _positive_actions(_WITHDRAWAL_PAYMENT, clause)
        ):
            codes.append("JOB_TASK_TOPUP")
        if _requests_secret(shares, clause) and not employer_pays:
            codes.append("JOB_CREDENTIAL_REQUEST")
        if (
            (pays or topups)
            and (fee or money)
            and _URGENCY.search(clause)
            and not employer_pays
            and not paperwork_cost
        ):
            codes.append("JOB_PAYMENT_URGENCY")
        channel = _CHANNEL.search(clause)
        if channel and not _NEGATED.search(clause[: channel.start()]):
            codes.append("JOB_CHANNEL_PRESSURE")
        hype = _HYPE.search(clause)
        if hype and not _NEGATED.search(clause[: hype.start()]):
            codes.append("JOB_INCOME_PROMISE")
        for code in codes:
            evidence = linked_evidence if code == "JOB_TASK_TOPUP" and linked_evidence else original
            findings.setdefault(
                code,
                RuleFinding(
                    code,
                    evidence,
                    quoted_for_review(text, evidence),
                    requires_review=evidence != original,
                ),
            )
    return list(findings.values())
