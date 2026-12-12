"""Audio helpers for speech-to-text (TK-02). Owner: Trung Khang.

Implemented now (no dependency on other owners):
- ``speech_presence``: local energy check run BEFORE calling ASR.

Why: in a dev check on 2026-12-12, Gemini ASR returned "Cảm ơn bạn đã lắng nghe." for a
3-second silent file (fixture VS14). An invented transcript with no scam keywords would
flow into the rules and could end as SAFE. A file we can prove is silent must end as
NEED_REVIEW without any model call.

Planned (after L-01 schemas + N-01 provider), per docs/api.md:
``transcribe_audio(file, context) -> ExtractionResult``:
  1. ``speech_presence(file)``: SILENT -> ExtractionResult(text=None, complete=False,
     error_code="NO_SPEECH_DETECTED"), no provider call.
  2. Otherwise ``context.provider.transcribe_audio(file, context)``.
  3. Empty/whitespace text, or provider says no speech -> complete=False, never a sample text.
  4. Typed provider failures pass through; mode stays REAL/MOCK as reported by the provider.

Limits: the energy check works on PCM WAV only (16-bit). MP3 returns UNKNOWN because
decoding MP3 needs a dependency that has not been agreed with Long. Noise without
speech still counts as "sound": this check only proves silence, not speech.
"""

from __future__ import annotations

import array
import math
import sys
import wave
from enum import StrEnum
from pathlib import Path
from typing import Protocol

FRAME_MS = 30
# 16-bit RMS above ~ -40 dBFS counts as sound; below is treated as silence/hiss.
SOUND_RMS_THRESHOLD = 330
# At least 3% of frames must carry sound, and at least 0.3 s in total.
MIN_SOUND_RATIO = 0.03
MIN_SOUND_SECONDS = 0.3


class SpeechPresence(StrEnum):
    SOUND = "SOUND"  # enough energy; may be speech (or noise): ASR decides
    SILENT = "SILENT"  # provably silent: skip ASR, report NEED_REVIEW
    UNKNOWN = "UNKNOWN"  # cannot measure locally (MP3, non-16-bit WAV, decode error)


class HasPathAndType(Protocol):
    media_type: str
    path: Path


def _frame_rms(samples: array.array[int], start: int, size: int) -> float:
    chunk = samples[start : start + size]
    if not chunk:
        return 0.0
    return math.sqrt(sum(s * s for s in chunk) / len(chunk))


def wav_sound_seconds(path: Path) -> tuple[float, float] | None:
    """Return (seconds_with_sound, total_seconds) for 16-bit PCM WAV, else None."""
    try:
        with wave.open(str(path), "rb") as w:
            if w.getsampwidth() != 2 or w.getcomptype() != "NONE":
                return None
            channels, rate, frames = w.getnchannels(), w.getframerate(), w.getnframes()
            raw = w.readframes(frames)
    except (wave.Error, EOFError, OSError):
        return None
    if rate <= 0 or channels <= 0:
        return None
    samples = array.array("h")
    samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
    if sys.byteorder == "big":
        samples.byteswap()
    if channels > 1:
        samples = array.array("h", samples[::channels])  # first channel is enough for energy
    total = len(samples) / rate
    frame = max(1, rate * FRAME_MS // 1000)
    loud = sum(
        1
        for i in range(0, len(samples), frame)
        if _frame_rms(samples, i, frame) >= SOUND_RMS_THRESHOLD
    )
    return loud * frame / rate, total


def speech_presence(file: HasPathAndType) -> SpeechPresence:
    """Cheap local check before ASR. Only SILENT is a decision; SOUND/UNKNOWN go to ASR."""
    if file.media_type != "audio/wav":
        return SpeechPresence.UNKNOWN
    measured = wav_sound_seconds(file.path)
    if measured is None:
        return SpeechPresence.UNKNOWN
    sound, total = measured
    if total <= 0:
        return SpeechPresence.SILENT
    if sound < MIN_SOUND_SECONDS or sound / total < MIN_SOUND_RATIO:
        return SpeechPresence.SILENT
    return SpeechPresence.SOUND
