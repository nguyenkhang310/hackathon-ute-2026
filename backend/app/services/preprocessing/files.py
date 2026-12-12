"""Upload validation and temp-file lifecycle (TK-01).

Owner: Trung Khang. Contract: ``prepare_file(upload, input_type, limits)`` is an async
context manager yielding a ``ValidatedFile`` and deleting the temp file on every exit
path (docs/api.md section 2, decisions D-04).

What is checked, in order:
1. ``input_type`` is a file type (image, qr, audio). Video/PDF/ZIP/HTML are refused.
2. Size is counted while streaming; reading stops as soon as the limit is passed.
3. The real format is sniffed from the bytes. Filename extension and client MIME are
   only hints: if they disagree with the bytes, the file is refused.
4. Image pixels (from the header, before any decoding) and audio duration are bounded.

The client filename is never used in a path. Files get a random name in a private
directory outside any web root. No subprocess/shell is used.

NOTE for L-01 (Long): ``FileLimits``, ``ValidatedFile`` and ``FileValidationError`` are
defined here because they are this helper's own input/output. Move them to
``app/schemas`` if you prefer; keep the field names and error codes.
"""

from __future__ import annotations

import asyncio
import os
import re
import stat
import struct
import tempfile
import threading
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, Protocol

CHUNK_SIZE = 64 * 1024
DEFAULT_TTL_SECONDS = 5 * 60
TEMP_DIR_NAME = "shipcode_sentinal_uploads"

FILE_INPUT_TYPES = {"image", "qr", "audio"}

# Sniffed kind -> (input types allowed, accepted extensions, accepted MIME aliases, stored ext)
_KINDS: dict[str, tuple[set[str], set[str], set[str], str]] = {
    "png": ({"image", "qr"}, {".png"}, {"image/png"}, ".png"),
    "jpeg": (
        {"image", "qr"},
        {".jpg", ".jpeg"},
        {"image/jpeg", "image/jpg", "image/pjpeg"},
        ".jpg",
    ),
    "wav": (
        {"audio"},
        {".wav"},
        {"audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave"},
        ".wav",
    ),
    "mp3": (
        {"audio"},
        {".mp3"},
        {"audio/mpeg", "audio/mp3", "audio/mpeg3", "audio/x-mpeg-3"},
        ".mp3",
    ),
}
_MEDIA_TYPE = {"png": "image/png", "jpeg": "image/jpeg", "wav": "audio/wav", "mp3": "audio/mpeg"}
_GENERIC_MIME = {"", "application/octet-stream", "binary/octet-stream"}
_STORED_NAME_RE = re.compile(r"^[0-9a-f]{32}\.(?:png|jpg|wav|mp3|part)$")


@dataclass(frozen=True)
class FileLimits:
    """Limits from config (decisions D-04). Long builds this from the root .env."""

    max_bytes: int = 10 * 1024 * 1024  # UPLOAD_MAX_MB=10 (MiB)
    max_image_pixels: int = 20_000_000  # IMAGE_MAX_PIXELS
    max_audio_seconds: float = 60.0  # AUDIO_MAX_SECONDS


@dataclass(frozen=True)
class ValidatedFile:
    """A file that passed validation. ``path`` is private: never log or return it."""

    file_id: str
    input_type: str
    media_type: str
    size_bytes: int
    path: Path = field(repr=False)
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None


class FileValidationError(Exception):
    """Typed, client-safe validation error. Message never contains paths or content."""

    def __init__(self, code: str, http_status: int, message_vi: str) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.message_vi = message_vi


def _error(code: str) -> FileValidationError:
    status, message = {
        "INPUT_TYPE_NOT_FILE": (422, "Loại dữ liệu này không nhận tệp tải lên."),
        "EMPTY_FILE": (422, "Tệp rỗng, không có nội dung để kiểm tra."),
        "FILE_TOO_LARGE": (413, "Tệp vượt quá dung lượng cho phép."),
        "IMAGE_TOO_MANY_PIXELS": (413, "Ảnh có kích thước quá lớn."),
        "AUDIO_TOO_LONG": (413, "Đoạn ghi âm dài hơn thời lượng cho phép."),
        "UNSUPPORTED_FILE_TYPE": (
            415,
            "Định dạng tệp chưa được hỗ trợ (ảnh PNG/JPEG, âm thanh WAV/MP3).",
        ),
        "FILE_TYPE_MISMATCH": (415, "Đuôi tệp hoặc loại tệp không khớp với nội dung thật."),
        "FILE_CORRUPTED": (415, "Tệp bị hỏng hoặc không đọc được."),
    }[code]
    return FileValidationError(code, status, message)


class UploadLike(Protocol):
    """What prepare_file needs from an upload (FastAPI ``UploadFile`` fits)."""

    filename: str | None
    content_type: str | None

    async def read(self, size: int = -1) -> bytes: ...


# --------------------------------------------------------------------------- temp dir

_active_lock = threading.Lock()
_active_paths: set[Path] = set()


def default_temp_dir() -> Path:
    return Path(tempfile.gettempdir()) / TEMP_DIR_NAME


def _private_dir(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise RuntimeError("upload temp dir is not a real directory")
    return path


def cleanup_stale_files(
    temp_dir: Path | None = None,
    ttl_seconds: float = DEFAULT_TTL_SECONDS,
    now: float | None = None,
) -> int:
    """Delete our own temp files older than the TTL (e.g. left by a crash).

    Only touches regular files whose name matches the random pattern this module
    creates; skips symlinks and files that are still being processed.
    """
    directory = temp_dir or default_temp_dir()
    if not directory.exists():
        return 0
    current = time.time() if now is None else now
    removed = 0
    with _active_lock:
        active = set(_active_paths)
    for entry in os.scandir(directory):
        if not _STORED_NAME_RE.match(entry.name):
            continue
        path = Path(entry.path)
        if path in active:
            continue
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode):
            continue
        if current - info.st_mtime >= ttl_seconds:
            try:
                path.unlink()
                removed += 1
            except FileNotFoundError:
                pass
    return removed


# --------------------------------------------------------------------------- sniffing


def _sniff(head: bytes) -> str | None:
    """Return the supported kind, 'unsupported' for known other formats, or None."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
        return "mp3"
    other_prefixes = (
        b"\x1a\x45\xdf\xa3",  # webm/mkv
        b"OggS",
        b"fLaC",
        b"%PDF",
        b"PK\x03\x04",
        b"GIF8",
    )
    markup = (b"<!doctype", b"<html", b"<?xml", b"<svg")
    known_other = (
        head[4:8] == b"ftyp"  # mp4, mov, m4a
        or head.startswith(other_prefixes)
        or (head[:4] == b"RIFF" and head[8:12] in {b"AVI ", b"WEBP"})
        or head.lstrip()[:15].lower().startswith(markup)
    )
    return "unsupported" if known_other else None


def _extension(filename: str | None) -> str:
    """Lower-case extension of the *basename*; the name itself is never used as a path."""
    if not filename:
        return ""
    base = re.split(r"[\\/]", filename)[-1]
    return os.path.splitext(base)[1].lower()


# --------------------------------------------------------------------------- metadata


def _png_size(f: BinaryIO) -> tuple[int, int] | None:
    f.seek(0)
    data = f.read(24)
    if len(data) < 24 or data[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return width, height


_SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def _jpeg_size(f: BinaryIO) -> tuple[int, int] | None:
    f.seek(2)
    for _ in range(10_000):
        byte = f.read(1)
        if not byte:
            return None
        if byte != b"\xff":
            continue
        marker = f.read(1)
        while marker == b"\xff":
            marker = f.read(1)
        if not marker:
            return None
        code = marker[0]
        if code == 0x01 or 0xD0 <= code <= 0xD8:
            continue
        if code == 0xD9:
            return None
        length_bytes = f.read(2)
        if len(length_bytes) < 2:
            return None
        length = struct.unpack(">H", length_bytes)[0]
        if length < 2:
            return None
        if code in _SOF_MARKERS:
            data = f.read(5)
            if len(data) < 5:
                return None
            height, width = struct.unpack(">HH", data[1:5])
            return width, height
        f.seek(length - 2, os.SEEK_CUR)
    return None


def _wav_duration(f: BinaryIO, file_size: int) -> float | None:
    f.seek(12)
    byte_rate = 0
    for _ in range(64):
        header = f.read(8)
        if len(header) < 8:
            return None
        chunk_id, chunk_size = header[:4], struct.unpack("<I", header[4:])[0]
        if chunk_id == b"fmt ":
            fmt = f.read(chunk_size)
            if len(fmt) < 16:
                return None
            _, channels, sample_rate, byte_rate, _, _ = struct.unpack("<HHIIHH", fmt[:16])
            if channels == 0 or sample_rate == 0 or byte_rate == 0:
                return None
            if chunk_size % 2:
                f.seek(1, os.SEEK_CUR)
        elif chunk_id == b"data":
            if not byte_rate:
                return None
            available = max(0, file_size - f.tell())
            return float(min(chunk_size, available) / byte_rate)
        else:
            f.seek(chunk_size + (chunk_size % 2), os.SEEK_CUR)
    return None


_MP3_BITRATES = {
    1: [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0],  # MPEG-1 L3
    2: [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0],  # MPEG-2/2.5 L3
}
_MP3_RATES = {3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000]}


def _mp3_frame(header: bytes) -> tuple[int, int, int, int, int] | None:
    """Parse a Layer III header -> (version_bits, bitrate_kbps, sample_rate, frame_len, mono)."""
    if len(header) < 4 or header[0] != 0xFF or (header[1] & 0xE0) != 0xE0:
        return None
    version = (header[1] >> 3) & 0x03
    layer = (header[1] >> 1) & 0x03
    bitrate_index = header[2] >> 4
    rate_index = (header[2] >> 2) & 0x03
    if version == 1 or layer != 1 or bitrate_index in (0, 15) or rate_index == 3:
        return None
    bitrate = _MP3_BITRATES[1 if version == 3 else 2][bitrate_index]
    sample_rate = _MP3_RATES[version][rate_index]
    padding = (header[2] >> 1) & 0x01
    factor = 144 if version == 3 else 72
    frame_len = factor * bitrate * 1000 // sample_rate + padding
    mono = 1 if (header[3] >> 6) == 3 else 0
    return version, bitrate, sample_rate, frame_len, mono


def _mp3_duration(f: BinaryIO, file_size: int) -> float | None:
    f.seek(0)
    start = 0
    tag = f.read(10)
    if tag[:3] == b"ID3" and len(tag) == 10:
        size = (tag[6] << 21) | (tag[7] << 14) | (tag[8] << 7) | tag[9]
        start = 10 + size + (10 if tag[5] & 0x10 else 0)
    f.seek(start)
    window = f.read(64 * 1024)
    for offset in range(max(0, len(window) - 4)):
        frame = _mp3_frame(window[offset : offset + 4])
        if frame is None:
            continue
        version, bitrate, sample_rate, frame_len, mono = frame
        nxt = window[offset + frame_len : offset + frame_len + 4]
        if len(nxt) == 4 and _mp3_frame(nxt) is None:
            continue  # False sync: the next frame must also be valid.
        samples_per_frame = 1152 if version == 3 else 576
        side_info = (17 if mono else 32) if version == 3 else (9 if mono else 17)
        xing = offset + 4 + side_info
        if window[xing : xing + 4] in (b"Xing", b"Info"):
            if len(window) < xing + 12:
                return None  # Tag cut short: corrupted.
            flags = struct.unpack(">I", window[xing + 4 : xing + 8])[0]
            if flags & 0x01:
                frames = int(struct.unpack(">I", window[xing + 8 : xing + 12])[0])
                return frames * samples_per_frame / sample_rate
        vbri = offset + 4 + 32
        if window[vbri : vbri + 4] == b"VBRI":
            if len(window) < vbri + 18:
                return None
            frames = int(struct.unpack(">I", window[vbri + 14 : vbri + 18])[0])
            return frames * samples_per_frame / sample_rate
        audio_bytes = file_size - (start + offset)
        f.seek(max(0, file_size - 128))
        if f.read(3) == b"TAG":
            audio_bytes -= 128
        return max(0, audio_bytes) * 8 / (bitrate * 1000)  # CBR estimate
    return None


# --------------------------------------------------------------------------- main helper


def _check_hints(kind: str, ext: str, client_mime: str) -> None:
    _, extensions, mimes, _ = _KINDS[kind]
    if ext and ext not in extensions:
        raise _error("FILE_TYPE_MISMATCH")
    if client_mime not in _GENERIC_MIME and client_mime not in mimes:
        raise _error("FILE_TYPE_MISMATCH")


def _inspect(
    path: Path,
    size: int,
    input_type: str,
    filename: str | None,
    content_type: str | None,
    limits: FileLimits,
) -> tuple[str, int | None, int | None, float | None]:
    """Blocking part of validation (runs in a worker thread): sniff, check hints, read metadata."""
    try:
        f = open(path, "rb")  # noqa: SIM115 - closed by the with below
    except OSError as exc:
        # The OS or an antivirus can block a freshly written file (seen on Windows
        # Defender with a PHP web-shell payload). Refuse it in a controlled way.
        raise _error("FILE_CORRUPTED") from exc
    with f:
        try:
            return _inspect_open_file(f, size, input_type, filename, content_type, limits)
        except (struct.error, ValueError, OverflowError, IndexError, EOFError) as exc:
            # Defence in depth: a malformed header must be a 415, never an HTTP 500.
            raise _error("FILE_CORRUPTED") from exc


def _inspect_open_file(
    f: BinaryIO,
    size: int,
    input_type: str,
    filename: str | None,
    content_type: str | None,
    limits: FileLimits,
) -> tuple[str, int | None, int | None, float | None]:
    kind = _sniff(f.read(64))
    if kind is None or kind == "unsupported":
        raise _error("UNSUPPORTED_FILE_TYPE")
    if input_type not in _KINDS[kind][0]:
        raise _error("UNSUPPORTED_FILE_TYPE")
    _check_hints(kind, _extension(filename), (content_type or "").split(";")[0].strip().lower())

    if kind in ("png", "jpeg"):
        dims = _png_size(f) if kind == "png" else _jpeg_size(f)
        if not dims or dims[0] == 0 or dims[1] == 0:
            raise _error("FILE_CORRUPTED")
        if dims[0] * dims[1] > limits.max_image_pixels:
            raise _error("IMAGE_TOO_MANY_PIXELS")
        return kind, dims[0], dims[1], None

    duration = _wav_duration(f, size) if kind == "wav" else _mp3_duration(f, size)
    if duration is None or duration <= 0:
        raise _error("FILE_CORRUPTED")
    if duration > limits.max_audio_seconds:
        raise _error("AUDIO_TOO_LONG")
    return kind, None, None, duration


@asynccontextmanager
async def prepare_file(
    upload: UploadLike,
    input_type: str,
    limits: FileLimits | None = None,
    *,
    temp_dir: Path | None = None,
) -> AsyncIterator[ValidatedFile]:
    """Validate an upload, store it privately, yield it, then always delete it."""
    limits = limits or FileLimits()
    if input_type not in FILE_INPUT_TYPES:
        raise _error("INPUT_TYPE_NOT_FILE")

    directory = _private_dir(temp_dir or default_temp_dir())
    file_id = uuid.uuid4().hex
    path = directory / f"{file_id}.part"
    final_path: Path | None = None
    with _active_lock:
        _active_paths.add(path)
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        fd = await asyncio.to_thread(os.open, path, flags, 0o600)
        size = 0
        with os.fdopen(fd, "wb") as out:
            while True:
                chunk = await upload.read(CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                if size > limits.max_bytes:
                    raise _error("FILE_TOO_LARGE")
                await asyncio.to_thread(out.write, chunk)
        if size == 0:
            raise _error("EMPTY_FILE")

        kind, width, height, duration = await asyncio.to_thread(
            _inspect, path, size, input_type, upload.filename, upload.content_type, limits
        )
        stored_ext = _KINDS[kind][3]

        final_path = directory / f"{file_id}{stored_ext}"
        os.replace(path, final_path)
        with _active_lock:
            _active_paths.discard(path)
            _active_paths.add(final_path)
        yield ValidatedFile(
            file_id=file_id,
            input_type=input_type,
            media_type=_MEDIA_TYPE[kind],
            size_bytes=size,
            path=final_path,
            width=width,
            height=height,
            duration_seconds=round(duration, 3) if duration is not None else None,
        )
    finally:
        for candidate in (path, final_path):
            if candidate is None:
                continue
            try:
                candidate.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                pass  # Locked/quarantined: TTL cleanup retries later. Never mask the real error.
            with _active_lock:
                _active_paths.discard(candidate)
