"""TK-01 x TK-02: the real fixture audio files pass the upload boundary as expected.

This is the bridge between the file helper and the Voice module: every WAV/MP3 fixture
must be accepted with a plausible duration, and broken/disguised variants must not.
"""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path

import pytest

from app.services.preprocessing.files import FileLimits, FileValidationError, prepare_file

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
CASES = json.loads((FIXTURES / "cases.json").read_text(encoding="utf-8"))["cases"]
MIME = {".wav": "audio/wav", ".mp3": "audio/mpeg"}


class FileUpload:
    def __init__(self, path: Path, filename: str | None = None, content_type: str | None = None) -> None:
        self._stream = io.BytesIO(path.read_bytes())
        self.filename = filename if filename is not None else path.name
        self.content_type = content_type if content_type is not None else MIME[path.suffix]

    async def read(self, size: int = -1) -> bytes:
        return self._stream.read(size)


async def _validate(upload: FileUpload, tmp: Path, limits: FileLimits | None = None) -> tuple[str, float]:
    async with prepare_file(upload, "audio", limits, temp_dir=tmp) as validated:
        return validated.media_type, validated.duration_seconds or 0.0


def test_every_case_has_an_audio_file() -> None:
    for case in CASES:
        assert (FIXTURES / case["file"]).is_file(), case["id"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_fixture_audio_passes_upload_validation(case: dict, tmp_path: Path) -> None:
    path = FIXTURES / case["file"]
    media_type, duration = asyncio.run(_validate(FileUpload(path), tmp_path))
    assert media_type == MIME[path.suffix]
    assert 1.0 <= duration <= 60.0, f"{case['id']} duration {duration}"
    assert list(tmp_path.iterdir()) == []


def test_silence_fixture_duration_matches_generation(tmp_path: Path) -> None:
    silence = next(c for c in CASES if c["id"] == "VS14")
    _, duration = asyncio.run(_validate(FileUpload(FIXTURES / silence["file"]), tmp_path))
    assert duration == pytest.approx(silence["tts"]["silence_seconds"], abs=0.05)


def test_fixture_mp3_with_wrong_extension_is_refused(tmp_path: Path) -> None:
    mp3 = FIXTURES / next(c for c in CASES if c["file"].endswith(".mp3"))["file"]
    with pytest.raises(FileValidationError) as err:
        asyncio.run(_validate(FileUpload(mp3, "goi.wav", "audio/wav"), tmp_path))
    assert err.value.code == "FILE_TYPE_MISMATCH"


def test_fixture_longer_than_a_tight_limit_is_refused(tmp_path: Path) -> None:
    wav = FIXTURES / CASES[0]["file"]
    with pytest.raises(FileValidationError) as err:
        asyncio.run(_validate(FileUpload(wav), tmp_path, FileLimits(max_audio_seconds=2)))
    assert err.value.code == "AUDIO_TOO_LONG"


def test_fixture_wav_truncated_mid_header_is_refused(tmp_path: Path) -> None:
    truncated = tmp_path / "cut.wav"
    truncated.write_bytes((FIXTURES / CASES[0]["file"]).read_bytes()[:30])
    with pytest.raises(FileValidationError) as err:
        asyncio.run(_validate(FileUpload(truncated), tmp_path / "store"))
    assert err.value.code == "FILE_CORRUPTED"
