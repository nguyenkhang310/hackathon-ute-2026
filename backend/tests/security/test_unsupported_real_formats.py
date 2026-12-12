"""SEC-02 / VS-04: real files in formats P0 does not support are refused, even when renamed."""

from __future__ import annotations

import asyncio
import io
from pathlib import Path

import pytest

from app.services.preprocessing.files import FileValidationError, prepare_file

UNSUPPORTED = Path(__file__).resolve().parent / "fixtures" / "unsupported"
FILES = sorted(p for p in UNSUPPORTED.iterdir() if p.suffix != ".md")
NATIVE_MIME = {
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".webm": "audio/webm",
    ".flac": "audio/flac",
    ".amr": "audio/amr",
    ".mp4": "video/mp4",
    ".3gp": "video/3gpp",
}
REFUSAL_CODES = {"UNSUPPORTED_FILE_TYPE", "FILE_TYPE_MISMATCH", "FILE_CORRUPTED"}


class Upload:
    def __init__(self, data: bytes, filename: str, content_type: str) -> None:
        self._s = io.BytesIO(data)
        self.filename = filename
        self.content_type = content_type

    async def read(self, size: int = -1) -> bytes:
        return self._s.read(size)


async def _attempt(data: bytes, filename: str, mime: str, input_type: str, tmp: Path) -> None:
    async with prepare_file(Upload(data, filename, mime), input_type, temp_dir=tmp):
        pass


def test_all_expected_formats_are_present() -> None:
    assert {p.suffix for p in FILES} == set(NATIVE_MIME)


@pytest.mark.parametrize("path", FILES, ids=[p.name for p in FILES])
@pytest.mark.parametrize(
    "disguise",
    ["native", "as_wav", "as_mp3", "as_png", "no_hints"],
)
def test_unsupported_real_file_is_refused(path: Path, disguise: str, tmp_path: Path) -> None:
    filename, mime, input_type = {
        "native": (path.name, NATIVE_MIME[path.suffix], "audio"),
        "as_wav": ("ghi_am.wav", "audio/wav", "audio"),
        "as_mp3": ("ghi_am.mp3", "audio/mpeg", "audio"),
        "as_png": ("anh.png", "image/png", "image"),
        "no_hints": ("", "application/octet-stream", "audio"),
    }[disguise]
    with pytest.raises(FileValidationError) as err:
        asyncio.run(_attempt(path.read_bytes(), filename, mime, input_type, tmp_path))
    assert err.value.code in REFUSAL_CODES
    assert err.value.http_status == 415
    assert list(tmp_path.iterdir()) == []
