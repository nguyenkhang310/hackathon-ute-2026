"""TK-01 / SEC-01, SEC-02, SEC-08: upload validation, private storage and cleanup."""

from __future__ import annotations

import asyncio
import io
import os
import struct
import time
import wave
import zlib
from pathlib import Path

import pytest

from app.services.preprocessing.files import (
    FileLimits,
    FileValidationError,
    ValidatedFile,
    cleanup_stale_files,
    prepare_file,
)


class FakeUpload:
    """Minimal stand-in for FastAPI UploadFile; counts how many bytes were read."""

    def __init__(self, data: bytes, filename: str | None, content_type: str | None) -> None:
        self._stream = io.BytesIO(data)
        self.filename = filename
        self.content_type = content_type
        self.bytes_read = 0

    async def read(self, size: int = -1) -> bytes:
        chunk = self._stream.read(size)
        self.bytes_read += len(chunk)
        return chunk


def make_wav(seconds: float, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


def make_png(width: int, height: int) -> bytes:
    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload))
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\x00" * width for _ in range(min(height, 2)))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def make_jpeg_header(width: int, height: int) -> bytes:
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof0 = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof0 + b"\xff\xd9"


def make_mp3(seconds: float) -> bytes:
    """CBR MPEG-1 Layer III, 128 kbps, 44.1 kHz frames with silent payload."""
    header = bytes(
        [0xFF, 0xFB, 0x90, 0x44]
    )  # bitrate idx 9 (128k), 44100, no padding, joint stereo
    frame_len = 144 * 128_000 // 44_100
    frames = int(seconds * 44_100 / 1152)
    return (header + b"\x00" * (frame_len - 4)) * frames


def run(coro):
    return asyncio.run(coro)


async def _prepare(
    upload: FakeUpload, input_type: str, tmp: Path, limits: FileLimits | None = None
) -> ValidatedFile:
    async with prepare_file(upload, input_type, limits, temp_dir=tmp) as validated:
        assert validated.path.exists()
        assert validated.path.parent == tmp
        return validated


# ------------------------------------------------------------------ happy paths


def test_valid_wav_is_accepted_with_duration_and_deleted_after(tmp_path: Path) -> None:
    result = run(_prepare(FakeUpload(make_wav(2.5), "goi.wav", "audio/wav"), "audio", tmp_path))
    assert result.media_type == "audio/wav"
    assert result.duration_seconds == pytest.approx(2.5, abs=0.01)
    assert not result.path.exists()
    assert list(tmp_path.iterdir()) == []


def test_valid_mp3_duration_is_estimated(tmp_path: Path) -> None:
    result = run(_prepare(FakeUpload(make_mp3(10), "goi.mp3", "audio/mpeg"), "audio", tmp_path))
    assert result.media_type == "audio/mpeg"
    assert result.duration_seconds == pytest.approx(10, abs=0.2)


def test_valid_png_and_jpeg_report_dimensions(tmp_path: Path) -> None:
    png = run(_prepare(FakeUpload(make_png(40, 30), "a.png", "image/png"), "image", tmp_path))
    assert (png.width, png.height) == (40, 30)
    jpg = run(
        _prepare(FakeUpload(make_jpeg_header(800, 600), "b.jpeg", "image/jpeg"), "qr", tmp_path)
    )
    assert (jpg.width, jpg.height) == (800, 600)


def test_generic_client_mime_falls_back_to_bytes(tmp_path: Path) -> None:
    result = run(
        _prepare(FakeUpload(make_wav(1), "a.wav", "application/octet-stream"), "audio", tmp_path)
    )
    assert result.media_type == "audio/wav"


# ------------------------------------------------------------------ SEC-01 limits


def test_oversized_upload_stops_reading_early(tmp_path: Path) -> None:
    limits = FileLimits(max_bytes=100_000)
    upload = FakeUpload(make_wav(30), "big.wav", "audio/wav")  # ~480 KB
    with pytest.raises(FileValidationError) as err:
        run(_prepare(upload, "audio", tmp_path, limits))
    assert (err.value.code, err.value.http_status) == ("FILE_TOO_LARGE", 413)
    assert upload.bytes_read < 200_000  # streaming limit, not read-everything-then-check
    assert list(tmp_path.iterdir()) == []


def test_audio_longer_than_limit_is_refused(tmp_path: Path) -> None:
    with pytest.raises(FileValidationError) as err:
        run(_prepare(FakeUpload(make_wav(61), "long.wav", "audio/wav"), "audio", tmp_path))
    assert (err.value.code, err.value.http_status) == ("AUDIO_TOO_LONG", 413)
    assert list(tmp_path.iterdir()) == []


def test_pixel_bomb_header_is_refused_before_decoding(tmp_path: Path) -> None:
    with pytest.raises(FileValidationError) as err:
        run(
            _prepare(
                FakeUpload(make_png(50_000, 50_000), "bomb.png", "image/png"), "image", tmp_path
            )
        )
    assert (err.value.code, err.value.http_status) == ("IMAGE_TOO_MANY_PIXELS", 413)


def test_empty_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(FileValidationError) as err:
        run(_prepare(FakeUpload(b"", "a.wav", "audio/wav"), "audio", tmp_path))
    assert err.value.code == "EMPTY_FILE"


# ------------------------------------------------------------------ SEC-02 type confusion


@pytest.mark.parametrize(
    ("data", "filename", "mime", "input_type", "code"),
    [
        # Harmless stand-in for a web shell: a real one is quarantined by antivirus on dev machines.
        (b"<?php echo 'shell'; ?>", "shell.mp3", "audio/mpeg", "audio", "UNSUPPORTED_FILE_TYPE"),
        (
            b"<html><script>alert(1)</script></html>",
            "x.png",
            "image/png",
            "image",
            "UNSUPPORTED_FILE_TYPE",
        ),
        (
            b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64,
            "clip.mp4",
            "video/mp4",
            "audio",
            "UNSUPPORTED_FILE_TYPE",
        ),
        (
            b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 64,
            "voice.m4a",
            "audio/mp4",
            "audio",
            "UNSUPPORTED_FILE_TYPE",
        ),
        (b"OggS" + b"\x00" * 64, "voice.ogg", "audio/ogg", "audio", "UNSUPPORTED_FILE_TYPE"),
        (
            b"%PDF-1.7" + b"\x00" * 64,
            "doc.pdf",
            "application/pdf",
            "image",
            "UNSUPPORTED_FILE_TYPE",
        ),
        (
            b"PK\x03\x04" + b"\x00" * 64,
            "a.zip",
            "application/zip",
            "image",
            "UNSUPPORTED_FILE_TYPE",
        ),
    ],
)
def test_unsupported_or_disguised_content_is_refused(
    tmp_path: Path, data: bytes, filename: str, mime: str, input_type: str, code: str
) -> None:
    with pytest.raises(FileValidationError) as err:
        run(_prepare(FakeUpload(data, filename, mime), input_type, tmp_path))
    assert (err.value.code, err.value.http_status) == (code, 415)
    assert list(tmp_path.iterdir()) == []


def test_extension_or_mime_disagreeing_with_bytes_is_refused(tmp_path: Path) -> None:
    for filename, mime in [
        ("goi.mp3", "audio/wav"),
        ("goi.png", "audio/wav"),
        ("goi.wav", "image/png"),
    ]:
        with pytest.raises(FileValidationError) as err:
            run(_prepare(FakeUpload(make_wav(1), filename, mime), "audio", tmp_path))
        assert err.value.code == "FILE_TYPE_MISMATCH", (filename, mime)


def test_image_sent_as_audio_input_is_refused(tmp_path: Path) -> None:
    with pytest.raises(FileValidationError) as err:
        run(_prepare(FakeUpload(make_png(10, 10), "a.png", "image/png"), "audio", tmp_path))
    assert err.value.code == "UNSUPPORTED_FILE_TYPE"


def test_text_input_type_does_not_accept_files(tmp_path: Path) -> None:
    with pytest.raises(FileValidationError) as err:
        run(_prepare(FakeUpload(make_wav(1), "a.wav", "audio/wav"), "text", tmp_path))
    assert (err.value.code, err.value.http_status) == ("INPUT_TYPE_NOT_FILE", 422)


def test_corrupted_files_are_refused(tmp_path: Path) -> None:
    truncated_png = make_png(10, 10)[:20]
    with pytest.raises(FileValidationError) as err:
        run(_prepare(FakeUpload(truncated_png, "a.png", "image/png"), "image", tmp_path))
    assert err.value.code == "FILE_CORRUPTED"
    wav_without_data = make_wav(1)[:36]
    with pytest.raises(FileValidationError) as err:
        run(_prepare(FakeUpload(wav_without_data, "a.wav", "audio/wav"), "audio", tmp_path))
    assert err.value.code == "FILE_CORRUPTED"


def test_traversal_filename_never_becomes_a_path(tmp_path: Path) -> None:
    store = tmp_path / "store"
    for name in ["../../evil.wav", "..\\..\\evil.wav", "/etc/passwd.wav", "a.wav\x00.png"]:
        upload = FakeUpload(make_wav(1), name, "audio/wav")
        try:
            result = run(_prepare(upload, "audio", store))
        except FileValidationError as err:
            assert err.code == "FILE_TYPE_MISMATCH", name  # the NUL trick gives ext ".png"
            continue
        assert result.path.parent == store
        assert "evil" not in result.path.name and "passwd" not in result.path.name
    assert not (tmp_path / "evil.wav").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["store"]


def test_error_messages_do_not_leak_paths_or_content(tmp_path: Path) -> None:
    with pytest.raises(FileValidationError) as err:
        run(_prepare(FakeUpload(b"secret-0912345678", "x.wav", "audio/wav"), "audio", tmp_path))
    text = f"{err.value} {err.value.message_vi}"
    assert str(tmp_path) not in text and "0912345678" not in text
    assert "path" not in repr(ValidatedFile("id", "audio", "audio/wav", 1, tmp_path / "x"))


def test_file_blocked_by_os_or_antivirus_is_a_controlled_error(tmp_path: Path, monkeypatch) -> None:
    import builtins

    real_open = builtins.open

    def blocked_open(file, mode="r", *args, **kwargs):
        if str(file).endswith(".part") and "r" in mode:
            raise OSError(22, "Invalid argument")
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", blocked_open)
    with pytest.raises(FileValidationError) as err:
        run(_prepare(FakeUpload(make_wav(1), "a.wav", "audio/wav"), "audio", tmp_path))
    assert (err.value.code, err.value.http_status) == ("FILE_CORRUPTED", 415)
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------------ SEC-08 cleanup


def test_temp_file_is_deleted_when_processing_raises(tmp_path: Path) -> None:
    async def boom() -> None:
        async with prepare_file(
            FakeUpload(make_wav(1), "a.wav", "audio/wav"), "audio", temp_dir=tmp_path
        ):
            assert len(await asyncio.to_thread(lambda: list(tmp_path.iterdir()))) == 1
            raise RuntimeError("module crashed")

    with pytest.raises(RuntimeError):
        run(boom())
    assert list(tmp_path.iterdir()) == []


def test_ttl_cleanup_removes_only_stale_own_files(tmp_path: Path) -> None:
    stale = tmp_path / ("a" * 32 + ".wav")
    fresh = tmp_path / ("b" * 32 + ".png")
    leftover = tmp_path / ("c" * 32 + ".part")
    foreign = tmp_path / "notes.txt"
    for path in (stale, fresh, leftover, foreign):
        path.write_bytes(b"x")
    old = time.time() - 3600
    os.utime(stale, (old, old))
    os.utime(leftover, (old, old))
    os.utime(foreign, (old, old))

    removed = cleanup_stale_files(tmp_path, ttl_seconds=300)

    assert removed == 2
    assert not stale.exists() and not leftover.exists()
    assert fresh.exists() and foreign.exists()


def test_ttl_cleanup_skips_files_still_in_use(tmp_path: Path) -> None:
    async def scenario() -> int:
        async with prepare_file(
            FakeUpload(make_wav(1), "a.wav", "audio/wav"), "audio", temp_dir=tmp_path
        ) as f:
            old = time.time() - 3600
            os.utime(f.path, (old, old))
            removed = cleanup_stale_files(tmp_path, ttl_seconds=1)
            assert f.path.exists()
            return removed

    assert run(scenario()) == 0
