"""Vietnamese matching with offsets into the original text for honest evidence."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

_INVISIBLE = frozenset("\u200b\u200c\u200d\u2060\ufeff\u00ad")


def fold_char(char: str) -> str:
    if char in _INVISIBLE:
        return ""
    char = char.replace("đ", "d").replace("Đ", "d")
    return "".join(
        c for c in unicodedata.normalize("NFKD", char.casefold()) if not unicodedata.combining(c)
    )


def fold(text: str) -> str:
    return re.sub(r"\s+", " ", "".join(fold_char(c) for c in text)).strip()


@dataclass(frozen=True)
class NormalizedText:
    source: str = field(repr=False)
    text: str = field(repr=False)
    offsets: tuple[int, ...]

    @classmethod
    def from_text(cls, source: str) -> NormalizedText:
        chars: list[str] = []
        offsets: list[int] = []
        for index, char in enumerate(source):
            for normalized in fold_char(char):
                if normalized.isspace():
                    if chars and chars[-1] == " ":
                        continue
                    normalized = " "
                chars.append(normalized)
                offsets.append(index)
        return cls(source, "".join(chars), tuple(offsets))

    def excerpt(self, start: int, end: int, *, limit: int = 320) -> str:
        if start < 0 or end <= start or end > len(self.offsets):
            return ""
        first, last = self.offsets[start], self.offsets[end - 1] + 1
        # Include trailing combining accents when the original is decomposed.
        while last < len(self.source) and unicodedata.combining(self.source[last]):
            last += 1
        return self.source[first:last][:limit]


def quote_key(text: str) -> str:
    """Whitespace/case normalization only: accents are NOT discarded for quotes."""
    cleaned = "".join(c for c in text if c not in _INVISIBLE)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", cleaned).casefold()).strip()
