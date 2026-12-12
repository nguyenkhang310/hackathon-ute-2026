"""Tone-aware matching guard for Job Scam (TK, 12/12/2026).

Rules match on tone-stripped text, which merges unrelated Vietnamese words: "thăng tiến" and
"ưu tiên" become "tien" (money), "chuyên nghiệp"/"chuyến công tác" become "chuyen" (transfer),
"kiểm tra" becomes "tra" (pay), "ngân hàng" becomes "ngan" (thousand), "dao động"/"hợp đồng"
become "dong" (pay). Measured on 4,700 real VietJobs postings this caused most false alarms.

When a text is written WITH tone marks, a money/payment keyword only counts in its exact
toned spelling; any other spelling of the same toneless form is neutralised. Toneless input
(people often type without marks) keeps the old behaviour, and the AI review handles it.
"""

import re
import unicodedata
from collections.abc import Iterator

# toneless key -> the toned spellings that really carry the money/payment meaning
PAYMENT_WORDS: dict[str, frozenset[str]] = {
    "dong": frozenset({"đóng", "đồng"}),  # pay / currency ("hợp đồng" handled below)
    "nop": frozenset({"nộp"}),
    "chuyen": frozenset({"chuyển"}),
    "tra": frozenset({"trả"}),
    "tien": frozenset({"tiền"}),
    "phi": frozenset({"phí"}),
    "coc": frozenset({"cọc"}),
    "nap": frozenset({"nạp"}),
    "rut": frozenset({"rút"}),
    "giu": frozenset({"giữ"}),
    "mat": frozenset({"mất", "mật"}),  # pay / "mật khẩu"
    "gui": frozenset({"gửi"}),
    "ung": frozenset({"ứng"}),
    "cam": frozenset({"cầm"}),
    "dat": frozenset({"đặt"}),
    "nghin": frozenset({"nghìn"}),
    "don": frozenset({"đơn"}),
    "le": frozenset({"lệ"}),
}
_WORD = re.compile(r"\w+")
_HOP_DONG = re.compile(r"(?i)(?<=hợp )đồng(?!\w)")
_TONED = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]", re.I)


def _toneless(word: str) -> str:
    stripped = unicodedata.normalize("NFD", word.casefold().replace("đ", "d"))
    return "".join(c for c in stripped if not unicodedata.combining(c))


def is_toned(text: str) -> bool:
    """True when the writer uses Vietnamese tone marks (at least 3% of letters)."""
    letters = sum(c.isalpha() for c in text)
    return letters > 0 and len(_TONED.findall(text)) >= max(3, letters * 0.03)


def neutral_spans(text: str, toned: bool | None = None) -> Iterator[tuple[int, int]]:
    """Spans (in NFC `text`) of words that only LOOK like payment words once tones go."""
    toned = is_toned(text) if toned is None else toned
    for match in _HOP_DONG.finditer(text):
        yield match.start(), match.end()
    if not toned:
        return
    for match in _WORD.finditer(text):
        word = match.group()
        key = _toneless(word)
        allowed = PAYMENT_WORDS.get(key)
        if allowed is not None and word.casefold() not in allowed:
            yield match.start(), match.end()


def neutralise(text: str, toned: bool | None = None) -> str:
    """Replace neutral spans with same-length "q" words (e.g. "tiến" -> "qqqq").

    Pass `toned` computed on the WHOLE post when neutralising one clause at a time.
    """
    text = unicodedata.normalize("NFC", text)
    chars = list(text)
    for start, end in neutral_spans(text, toned):
        chars[start:end] = "q" * (end - start)
    return "".join(chars)
