"""Predeclared file-level score; never a calibrated probability or authenticity verdict."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

AGGREGATION = "duration_weighted_margin_v1"
WINDOW_SECONDS = 64600 / 16000


class ScoredSegment(Protocol):
    @property
    def start_seconds(self) -> float: ...
    @property
    def end_seconds(self) -> float: ...
    @property
    def spoof_logit(self) -> float: ...
    @property
    def bonafide_logit(self) -> float: ...


@dataclass(frozen=True)
class AcousticSummary:
    aggregation: str
    spoof_margin: float
    min_segment_margin: float
    max_segment_margin: float
    analyzed_seconds: float
    padded_tail_seconds: float
    conflicting_segments: bool


def summarize(segments: Sequence[ScoredSegment]) -> AcousticSummary | None:
    if not segments:
        return None
    margins = [s.spoof_logit - s.bonafide_logit for s in segments]
    lengths = [s.end_seconds - s.start_seconds for s in segments]
    if any(length <= 0 for length in lengths):
        raise ValueError("Invalid segment duration")
    duration = sum(lengths)
    return AcousticSummary(
        aggregation=AGGREGATION,
        spoof_margin=sum(m * d for m, d in zip(margins, lengths, strict=True)) / duration,
        min_segment_margin=min(margins),
        max_segment_margin=max(margins),
        analyzed_seconds=round(duration, 4),
        padded_tail_seconds=round(max(0.0, WINDOW_SECONDS - lengths[-1]), 4),
        conflicting_segments=any(m > 0 for m in margins) and any(m <= 0 for m in margins),
    )
