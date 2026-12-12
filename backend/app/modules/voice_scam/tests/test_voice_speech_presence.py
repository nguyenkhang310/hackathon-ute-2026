"""TK-02 / VS-04: silent audio must be stopped before ASR (ASR invents text for silence)."""

from __future__ import annotations

import json
import math
import wave
from dataclasses import dataclass
from pathlib import Path

import pytest

from app.services.preprocessing.audio import SpeechPresence, speech_presence, wav_sound_seconds

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CASES = {c["id"]: c for c in json.loads((FIXTURES / "cases.json").read_text(encoding="utf-8"))["cases"]}


@dataclass
class F:
    media_type: str
    path: Path


def wav_file(tmp: Path, samples: list[int], rate: int = 16000, width: int = 2, channels: int = 1) -> Path:
    path = tmp / "t.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        if width == 2:
            w.writeframes(b"".join(int(s).to_bytes(2, "little", signed=True) for s in samples))
        else:
            w.writeframes(bytes(128 for _ in samples))
    return path


def tone(seconds: float, amplitude: int, rate: int = 16000) -> list[int]:
    return [int(amplitude * math.sin(2 * math.pi * 440 * i / rate)) for i in range(int(seconds * rate))]


@pytest.mark.parametrize("case_id", ["VS01", "VS03", "VS08", "VS13"])
def test_spoken_fixtures_have_sound(case_id: str) -> None:
    case = CASES[case_id]
    assert speech_presence(F("audio/wav", FIXTURES / case["file"])) == SpeechPresence.SOUND


def test_silent_fixture_is_detected_before_asr() -> None:
    assert speech_presence(F("audio/wav", FIXTURES / CASES["VS14"]["file"])) == SpeechPresence.SILENT


def test_mp3_is_unknown_without_a_decoder() -> None:
    assert speech_presence(F("audio/mpeg", FIXTURES / CASES["VS02"]["file"])) == SpeechPresence.UNKNOWN


def test_very_quiet_hiss_counts_as_silent(tmp_path: Path) -> None:
    path = wav_file(tmp_path, tone(3, amplitude=60))
    assert speech_presence(F("audio/wav", path)) == SpeechPresence.SILENT


def test_short_blip_in_silence_counts_as_silent(tmp_path: Path) -> None:
    samples = [0] * 16000 * 3
    samples[16000 : 16000 + 1600] = tone(0.1, amplitude=8000)  # 0.1 s click
    assert speech_presence(F("audio/wav", wav_file(tmp_path, samples))) == SpeechPresence.SILENT


def test_sustained_sound_counts_as_sound(tmp_path: Path) -> None:
    samples = [0] * 16000 + tone(1, amplitude=6000) + [0] * 16000
    assert speech_presence(F("audio/wav", wav_file(tmp_path, samples))) == SpeechPresence.SOUND


def test_non_16_bit_or_broken_wav_is_unknown(tmp_path: Path) -> None:
    eight_bit = wav_file(tmp_path, [0] * 16000, width=1)
    assert speech_presence(F("audio/wav", eight_bit)) == SpeechPresence.UNKNOWN
    broken = tmp_path / "broken.wav"
    broken.write_bytes(b"RIFF\x00\x00\x00\x00WAVEjunk")
    assert speech_presence(F("audio/wav", broken)) == SpeechPresence.UNKNOWN


def test_stereo_wav_is_measured(tmp_path: Path) -> None:
    mono = tone(1, amplitude=6000)
    stereo = [s for pair in zip(mono, mono) for s in pair]
    measured = wav_sound_seconds(wav_file(tmp_path, stereo, channels=2))
    assert measured is not None
    sound, total = measured
    assert total == pytest.approx(1.0, abs=0.01) and sound > 0.9
