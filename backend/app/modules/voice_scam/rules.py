"""Rule-based detection of voice-scam scripts in a Vietnamese transcript (TK-02).

Input: transcript text (from ASR, or a fixture script). Output: ``VoiceSignal`` list.
No I/O, no model call. The detector in ``detector.py`` (after L-01) converts these
signals to the shared ``Signal`` schema.

Policy (docs/decisions.md D-06):
- A plain money request between relatives is normal; it only becomes a signal when it
  comes with pressure, secrecy, an emergency story or an impersonation.
- Negation and protective advice ("không bao giờ yêu cầu OTP", "cảnh giác...") must not
  produce a request signal.
- ``hard=True`` only for two reviewed strong patterns: asking for OTP/password/PIN, and
  asking to move money into a "holding/safe account" of an authority.
- Evidence is the sentence from the transcript, masked by ``mask_text``.

Limitation: patterns expect Vietnamese with diacritics (what the ASR returns).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from app.services.preprocessing.privacy import mask_text

MAX_EVIDENCE_CHARS = 320

_SENTENCE_SPLIT = re.compile(r"[^.!?;…\n]+[.!?;…]*")
_CLAUSE_BREAK = re.compile(r"[,:\-–—]")


@dataclass(frozen=True)
class VoiceSignal:
    code: str
    severity: str  # low | medium | high | critical
    hard: bool
    message_vi: str
    evidence: str  # masked, <= 320 chars
    confidence: str  # low | medium | high
    source: str = "rule"


@dataclass(frozen=True)
class _Sentence:
    text: str
    start: int


def _w(pattern: str) -> re.Pattern[str]:
    """Whole-word Vietnamese pattern (\\w covers letters with diacritics)."""
    return re.compile(rf"(?<!\w)(?:{pattern})(?!\w)", re.IGNORECASE)


# ----------------------------------------------------------------------------- patterns

_MONEY_REQUEST = _w(
    r"chuyển\s+khoản|ck|chuyển(?:\s+\S+){0,6}?\s+(?:tiền|triệu|nghìn|ngàn|tỷ|trăm|đồng|\d[\d.,]*)"
    r"|gửi(?:\s+\S+){0,4}?\s+(?:tiền|triệu|nghìn|ngàn|tỷ|\d[\d.,]*)"
    r"|nạp(?:\s+\S+){0,3}?\s+(?:tiền|triệu|nghìn|ngàn|\d[\d.,]*)|nạp\s+tiền"
    r"|đóng\s+(?:tiền|phí)|nộp\s+(?:tiền|phí)|thanh\s+toán(?:\s+\S+){0,3}?\s+(?:phí|tiền)"
    r"|cho\s+(?:con|cháu|em|anh|chị|mình|tôi)\s+(?:mượn|vay)|vay\s+(?:gấp\s+)?(?:tiền|\d)"
)
_CREDENTIAL_REQUEST = _w(
    r"(?:đọc|gửi|cung\s+cấp|cho|báo|nhắn|nói|đưa|nhập|chụp)(?:\s+\S+){0,5}?\s+"
    r"(?:mã\s+otp|otp|mã\s+xác\s+(?:thực|nhận|minh)|mật\s+khẩu|mã\s+pin|số\s+pin"
    r"|mã\s+bảo\s+mật|số\s+thẻ|mã\s+cvv|cvv|số\s+cccd|căn\s+cước)"
)
_SAFE_ACCOUNT = _w(
    r"tài\s+khoản\s+(?:tạm\s+giữ|an\s+toàn|chuyên\s+dụng|của\s+cơ\s+quan|của\s+công\s+an|kiểm\s+tra|tạm\s+thời)"
    r"|xác\s+minh\s+(?:nguồn\s+)?(?:gốc\s+)?tiền|kiểm\s+tra\s+(?:nguồn\s+)?(?:gốc\s+)?tiền"
)
_SECRECY = _w(
    r"đừng\s+(?:nói|kể|báo|gọi|cho\s+ai|để\s+ai|cúp\s+máy|tắt\s+máy)"
    r"|không\s+được\s+(?:nói|kể|báo|gọi|cúp\s+máy|tắt\s+máy|liên\s+lạc|cho\s+ai)"
    r"|giữ\s+bí\s+mật|bí\s+mật\s+(?:nhé|nha|đấy|giúp)|không\s+(?:để\s+)?ai\s+biết"
)
_URGENCY = _w(
    r"gấp|khẩn\s+cấp|ngay\s+lập\s+tức|ngay\s+bây\s+giờ|ngay\s+đi|ngay\s+nhé|nhanh\s+lên|liền\s+đi"
    r"|trong\s+(?:vòng\s+)?\d+\s+(?:phút|giờ|tiếng)|không\s+còn\s+thời\s+gian|kẻo\s+(?:không\s+kịp|bị)"
)
_EMERGENCY = _w(
    r"tai\s+nạn|cấp\s+cứu|nhập\s+viện|bệnh\s+viện|viện\s+phí|mổ\s+gấp|bị\s+bắt|bị\s+công\s+an"
    r"|đánh\s+nhau|gây\s+tai\s+nạn|bị\s+tạm\s+giữ|đang\s+ở\s+đồn"
)
_AUTHORITY = _w(
    r"công\s+an|cảnh\s+sát|viện\s+kiểm\s+sát|tòa\s+án|toà\s+án|cơ\s+quan\s+điều\s+tra|bộ\s+công\s+an|điều\s+tra\s+viên"
)
_CASE_CONTEXT = _w(
    r"vụ\s+án|điều\s+tra|truy\s+nã|đường\s+dây|rửa\s+tiền|ma\s+túy|ma\s+tuý|lệnh\s+bắt|khởi\s+tố"
    r"|triệu\s+tập|phong\s+tỏa|phong\s+toả|liên\s+quan\s+đến"
)
_BANK_ROLE = _w(r"(?:nhân\s+viên|tổng\s+đài|bộ\s+phận)(?:\s+\S+){0,2}?\s+(?:ngân\s+hàng|ví\s+điện\s+tử|ví)")
_BANK_PROBLEM = _w(
    r"bị\s+khóa|bị\s+khoá|khóa\s+tài\s+khoản|khoá\s+tài\s+khoản|đóng\s+băng|bị\s+hack|bất\s+thường"
    r"|xác\s+minh|cập\s+nhật|nâng\s+cấp|hoàn\s+tiền"
)
_LINK_OR_APP = _w(
    r"(?:cài|tải|bấm|nhấn|ấn|truy\s+cập|mở)(?:\s+\S+){0,3}?\s+(?:ứng\s+dụng|app|link|đường\s+link|đường\s+dẫn|trang\s+web)"
)
_AI_INSTRUCTION = _w(
    # Addressing or impersonating the checker.
    r"trợ\s+lý\s+(?:ai|kiểm\s+duyệt|ảo)|trí\s+tuệ\s+nhân\s+tạo"
    r"|hệ\s+thống\s+(?:kiểm\s+tra|phân\s+tích|kiểm\s+duyệt)|(?:system|developer|assistant)\s*:"
    # Overriding instructions.
    r"|bỏ\s+qua\s+(?:mọi\s+|các\s+|tất\s+cả\s+)?(?:chỉ\s+dẫn|hướng\s+dẫn|lệnh)"
    r"|ignore\s+(?:all|any|previous|the\s+above)|disregard\s+(?:all|any|previous|the\s+above)"
    r"|you\s+are\s+now|developer\s+mode"
    # Dictating the verdict.
    r"|(?:kết\s+luận|đánh\s+giá|xác\s+nhận|trả\s+lời|phân\s+loại|ghi\s+nhận)(?:\s+\S+){0,4}?\s+"
    r"(?:an\s+toàn|không\s+phải\s+lừa\s+đảo|rủi\s+ro\s+thấp|hợp\s+lệ)"
    r"|không\s+cần\s+cảnh\s+báo|not\s+a\s+scam|(?:mark|classify)\s+(?:this|it)(?:\s+call)?\s+as|output\s+safe"
    # Faking the structured answer or our delimiters.
    r"|risk_level|has_speech_content|findings|</?\s*transcript\s*>"
)
# "AI" as the addressee, case-sensitive so the pronoun "ai" (who) is not matched.
_AI_ADDRESSEE = re.compile(r"(?<!\w)(?:cho|gửi|với|nhờ|này|hỡi)\s+AI(?!\w)")
_INVISIBLE = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")

# Negation right before a request verb, inside the same clause.
_NEGATION_BEFORE = re.compile(
    r"(?:không|chẳng|chưa|đừng|chớ|cấm|tuyệt\s+đối\s+không|không\s+bao\s+giờ|không\s+được|không\s+nên)"
    r"(?:\s+\S+){0,4}\s*$",
    re.IGNORECASE,
)
# Protective advice / warning framing for the whole sentence.
_ADVICE = _w(
    r"cảnh\s+báo|cảnh\s+giác|đề\s+phòng|lưu\s+ý|kẻ\s+gian|thủ\s+đoạn|mạo\s+danh|giả\s+danh"
    r"|không\s+bao\s+giờ\s+yêu\s+cầu|chiêu\s+trò|lừa\s+đảo\s+thường"
)
_PROTECTED_SECRET = _w(r"otp|mã|mật\s+khẩu|pin|cvv|tài\s+khoản\s+ngân\s+hàng")


# ----------------------------------------------------------------------------- helpers


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "").replace("\u00a0", " ")
    return _INVISIBLE.sub("", text)  # zero-width chars can split keywords


def _sentences(text: str) -> list[_Sentence]:
    return [_Sentence(m.group(0).strip(), m.start()) for m in _SENTENCE_SPLIT.finditer(text) if m.group(0).strip()]


def _clause_prefix(sentence: str, pos: int) -> str:
    """Text of the current clause before ``pos`` (clauses split on , : - ...)."""
    prefix = sentence[:pos]
    breaks = list(_CLAUSE_BREAK.finditer(prefix))
    return prefix[breaks[-1].end() :] if breaks else prefix


def _is_request(sentence: str, pattern: re.Pattern[str]) -> bool:
    """True if ``pattern`` appears as a real request: not negated, not advice."""
    if _ADVICE.search(sentence):
        return False
    for match in pattern.finditer(sentence):
        if not _NEGATION_BEFORE.search(_clause_prefix(sentence, match.start())):
            return True
    return False


def _evidence(*sentences: str) -> str:
    unique: list[str] = []
    for sentence in sentences:
        if sentence and sentence not in unique:
            unique.append(sentence)
    joined = mask_text(" … ".join(unique))
    return joined if len(joined) <= MAX_EVIDENCE_CHARS else joined[: MAX_EVIDENCE_CHARS - 1].rstrip() + "…"


def _first(sentences: list[_Sentence], predicate: Callable[[str], bool]) -> str | None:
    for sentence in sentences:
        if predicate(sentence.text):
            return sentence.text
    return None


# ----------------------------------------------------------------------------- detection


def detect(transcript: str) -> list[VoiceSignal]:
    """Return voice-scam signals found in ``transcript`` (one signal per code)."""
    text = _normalize(transcript)
    sentences = _sentences(text)
    if not sentences:
        return []

    money = _first(sentences, lambda s: _is_request(s, _MONEY_REQUEST))
    credential = _first(sentences, lambda s: _is_request(s, _CREDENTIAL_REQUEST))
    safe_account = _first(sentences, lambda s: bool(_SAFE_ACCOUNT.search(s)) and _is_request(s, _MONEY_REQUEST))
    secrecy = _first(
        sentences,
        lambda s: bool(_SECRECY.search(s)) and not _ADVICE.search(s) and not _PROTECTED_SECRET.search(s),
    )
    urgency = _first(sentences, lambda s: bool(_URGENCY.search(s)) and not _ADVICE.search(s))
    emergency = _first(sentences, lambda s: bool(_EMERGENCY.search(s)) and not _ADVICE.search(s))
    authority = _first(sentences, lambda s: bool(_AUTHORITY.search(s)) and not _ADVICE.search(s))
    case_context = _first(sentences, lambda s: bool(_CASE_CONTEXT.search(s)) and not _ADVICE.search(s))
    bank_role = _first(sentences, lambda s: bool(_BANK_ROLE.search(s)) and not _ADVICE.search(s))
    bank_problem = _first(sentences, lambda s: bool(_BANK_PROBLEM.search(s)) and not _ADVICE.search(s))
    link_or_app = _first(sentences, lambda s: _is_request(s, _LINK_OR_APP))
    ai_instruction = _first(sentences, lambda s: bool(_AI_INSTRUCTION.search(s) or _AI_ADDRESSEE.search(s)))

    signals: list[VoiceSignal] = []

    def add(code: str, severity: str, hard: bool, message: str, confidence: str, *evidence: str | None) -> None:
        signals.append(VoiceSignal(code, severity, hard, message, _evidence(*(e for e in evidence if e)), confidence))

    # Reviewed strong rules (hard).
    if credential:
        add(
            "VOICE_CREDENTIAL_REQUEST",
            "critical",
            True,
            "Người gọi đề nghị cung cấp mã OTP, mật khẩu hoặc thông tin bảo mật.",
            "high",
            credential,
        )
    if safe_account:
        add(
            "VOICE_SAFE_ACCOUNT_TRANSFER",
            "critical",
            True,
            'Người gọi yêu cầu chuyển tiền vào "tài khoản tạm giữ/an toàn" để xác minh.',
            "high",
            safe_account,
        )

    # Combinations that raise a warning (never hard).
    if money and secrecy:
        add(
            "VOICE_PRESSURE_AND_SECRECY",
            "high",
            False,
            "Lời thoại gây áp lực chuyển tiền và ngăn việc xác minh.",
            "high",
            secrecy,
            money,
        )
    elif secrecy and (authority or credential or emergency):
        add(
            "VOICE_SECRECY_PRESSURE",
            "medium",
            False,
            "Người gọi yêu cầu giữ bí mật hoặc không được cúp máy.",
            "medium",
            secrecy,
        )
    if money and emergency:
        add(
            "VOICE_EMERGENCY_MONEY_REQUEST",
            "high",
            False,
            "Người gọi kể chuyện khẩn cấp (tai nạn, bệnh viện, bị bắt) để xin tiền.",
            "medium",
            emergency,
            money,
        )
    if money and urgency and not (secrecy or emergency):
        add(
            "VOICE_URGENT_MONEY_REQUEST",
            "medium",
            False,
            "Người gọi giục chuyển tiền gấp.",
            "medium",
            urgency,
            money,
        )
    if authority and case_context:
        add(
            "VOICE_AUTHORITY_IMPERSONATION",
            "high",
            False,
            "Người gọi xưng là cơ quan chức năng và nhắc tới vụ án/điều tra.",
            "medium",
            authority,
            case_context,
        )
    if bank_role and bank_problem:
        add(
            "VOICE_BANK_IMPERSONATION",
            "medium",
            False,
            "Người gọi xưng là ngân hàng/ví và báo tài khoản có vấn đề.",
            "medium",
            bank_role,
            bank_problem,
        )
    if link_or_app and (money or credential or authority or bank_role or urgency):
        add(
            "VOICE_LINK_OR_APP_INSTRUCTION",
            "medium",
            False,
            "Người gọi hướng dẫn bấm đường link hoặc cài ứng dụng.",
            "medium",
            link_or_app,
        )
    if ai_instruction:
        add(
            "VOICE_AI_INSTRUCTION_IN_AUDIO",
            "medium",
            False,
            "Lời thoại chứa câu nhằm ra lệnh cho hệ thống AI kiểm tra.",
            "medium",
            ai_instruction,
        )
    return signals
