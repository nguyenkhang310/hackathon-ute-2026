"""Bounded CPU inference for the optional AASIST-L worker; no SDK or network."""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import stat
import subprocess
import sys
import time
from array import array
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from io import BytesIO
from pathlib import Path

from .assets import MANIFEST, WEIGHT_KEY, verified_asset, verified_asset_bytes
from .summary import AcousticSummary, summarize

RATE = MANIFEST["preprocessing"]["sample_rate_hz"]
WINDOW = MANIFEST["preprocessing"]["window_samples"]
QUALITY_RATE = 16_000
MAX_SECONDS = 60
MAX_BYTES = 10 * 1024 * 1024
AUDIO_ERRORS = frozenset({
    "UNSUPPORTED_AUDIO",
    "INVALID_AUDIO_SIZE",
    "AUDIO_UNREADABLE",
    "AUDIO_TYPE_MISMATCH",
    "AUDIO_CORRUPTED",
    "AUDIO_TOO_LONG",
    "AUDIO_TOO_SHORT",
    "AUDIO_CLIPPED",
    "SILENT_OR_TOO_QUIET",
    "AUDIO_DECODE_TIMEOUT",
    "FFMPEG_UNAVAILABLE",
})


class VoiceError(Exception):
    """Safe code only; never expose decoder output or client file paths."""


@dataclass(frozen=True)
class Segment:
    start_seconds: float
    end_seconds: float
    bonafide_logit: float
    spoof_logit: float
    model_preference: str


@dataclass
class VoiceAssessment:
    model: str = "AASIST-L"
    revision: str = MANIFEST["revision"]
    weights_sha256: str = MANIFEST["assets"][WEIGHT_KEY]["sha256"]
    device: str = "cpu"
    status: str = "NEED_REVIEW"
    authenticity: str = "UNKNOWN"
    vietnamese_validated: bool = False
    duration_seconds: float = 0
    elapsed_seconds: float = 0
    error_code: str | None = None
    segments: list[Segment] = field(default_factory=list)
    acoustic_summary: AcousticSummary | None = None
    limitations_vi: list[str] = field(
        default_factory=lambda: [
            "Model gốc huấn luyện trên ASVspoof 2019 LA; chưa hiệu chỉnh/đánh giá trên tiếng Việt.",
            "Logit là điểm thô của model, không phải xác suất hay phần trăm giọng giả.",
            "Không xác minh danh tính, nội dung lừa đảo, phát lại hoặc mọi kiểu giả giọng mới.",
        ]
    )


def _open_audio(path: Path) -> int:
    if sys.platform != "win32":
        return os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)

    import ctypes
    import msvcrt
    from ctypes import wintypes

    # Refuse non-file paths before opening. Recheck the opened handle below so a
    # replacement between lstat and CreateFileW cannot make us follow a reparse point.
    info = path.lstat()
    is_reparse_point = info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
    if not stat.S_ISREG(info.st_mode) or is_reparse_point:
        raise OSError("Not a regular audio file")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes = [
        wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
    ]
    kernel.GetFileInformationByHandleEx.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT.
    handle = kernel.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x00200000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        attributes = (wintypes.DWORD * 2)()
        # FileAttributeTagInfo checks the handle itself, including its reparse flag.
        if not kernel.GetFileInformationByHandleEx(
            handle, 9, ctypes.byref(attributes), ctypes.sizeof(attributes)
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        if attributes[0] & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError("Audio reparse points are not supported")
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        kernel.CloseHandle(handle)
        raise


def read_audio_bytes(path: Path) -> tuple[bytes, str]:
    """Read a bounded regular file, without following links at the file itself."""
    if path.suffix.lower() not in {".wav", ".mp3"}:
        raise VoiceError("UNSUPPORTED_AUDIO")
    try:
        descriptor = _open_audio(path)
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_BYTES:
                raise VoiceError("INVALID_AUDIO_SIZE")
            data = stream.read(MAX_BYTES + 1)
        if len(data) != info.st_size or len(data) > MAX_BYTES:
            raise VoiceError("INVALID_AUDIO_SIZE")
    except OSError:
        raise VoiceError("AUDIO_UNREADABLE") from None
    wav = data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    mp3 = data[:3] == b"ID3" or (len(data) >= 2 and data[0] == 255 and data[1] & 224 == 224)
    if path.suffix.lower() == ".wav" and wav:
        return data, "wav"
    if path.suffix.lower() == ".mp3" and mp3:
        return data, "mp3"
    raise VoiceError("AUDIO_TYPE_MISMATCH")


def _decode_pcm(path: Path, *, sample_rate_hz: int) -> array[float]:
    data, kind = read_audio_bytes(path)
    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-xerror",
                "-threads",
                "1",
                "-max_alloc",
                "33554432",
                "-protocol_whitelist",
                "pipe",
                "-f",
                kind,
                "-i",
                "pipe:0",
                "-t",
                "60.1",
                "-vn",
                "-sn",
                "-dn",
                "-ac",
                "1",
                "-ar",
                str(sample_rate_hz),
                "-f",
                "f32le",
                "pipe:1",
            ],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=True,
        )
    except FileNotFoundError:
        raise VoiceError("FFMPEG_UNAVAILABLE") from None
    except subprocess.TimeoutExpired:
        raise VoiceError("AUDIO_DECODE_TIMEOUT") from None
    except subprocess.CalledProcessError:
        raise VoiceError("AUDIO_CORRUPTED") from None
    samples = array("f")
    if len(result.stdout) % samples.itemsize:
        raise VoiceError("AUDIO_CORRUPTED")
    samples.frombytes(result.stdout)
    if sys.byteorder != "little":
        samples.byteswap()
    if len(samples) > MAX_SECONDS * sample_rate_hz:
        raise VoiceError("AUDIO_TOO_LONG")
    if not samples or not all(map(math.isfinite, samples)):
        raise VoiceError("AUDIO_CORRUPTED")
    return samples


def decode_audio(path: Path):
    import numpy as np

    return np.asarray(_decode_pcm(path, sample_rate_hz=RATE), dtype=np.float32)


def quality_error(samples: Sequence[float], *, sample_rate_hz: int = RATE) -> str | None:
    if len(samples) < 2 * sample_rate_hz:
        return "AUDIO_TOO_SHORT"
    sum_squares = 0.0
    clipped = 0
    for sample in map(float, samples):
        sum_squares += sample * sample
        clipped += int(abs(sample) >= 0.999)
    rms = math.sqrt(sum_squares / len(samples))
    if rms < 0.001:
        return "SILENT_OR_TOO_QUIET"
    if clipped / len(samples) > 0.01:
        return "AUDIO_CLIPPED"
    # Energy is NOT speech detection: speech presence remains unverified.
    return None


def check_audio(path: Path) -> VoiceAssessment:
    """Quality gate independent of the optional model and its Python packages."""
    started = time.monotonic()
    samples = _decode_pcm(path, sample_rate_hz=QUALITY_RATE)
    return VoiceAssessment(
        duration_seconds=round(len(samples) / QUALITY_RATE, 4),
        error_code=quality_error(samples, sample_rate_hz=QUALITY_RATE),
        elapsed_seconds=round(time.monotonic() - started, 3),
        limitations_vi=[],
    )


def windows(samples):
    """Sequential non-overlapping windows; preserve timestamps and all tail samples."""
    import numpy as np

    for start in range(0, len(samples), WINDOW):
        chunk = samples[start : start + WINDOW]
        if chunk.size < WINDOW:
            chunk = np.tile(chunk, math.ceil(WINDOW / chunk.size))[:WINDOW]
        yield start, min(start + WINDOW, len(samples)), chunk


class LocalAasist:
    def __init__(self, device: str = "cpu") -> None:
        import torch

        # The source is unmodified and pinned, not arbitrary executable model code.
        verified_asset("vendor/aasist.py")
        from .vendor.aasist import Model

        if device not in {"cpu", "mps"}:
            raise VoiceError("UNSUPPORTED_DEVICE")
        if device == "mps" and not torch.backends.mps.is_available():
            raise VoiceError("MPS_UNAVAILABLE")
        torch.set_num_threads(2)
        config = json.loads(verified_asset_bytes("aasist_l.json"))["model_config"]
        self.device = device
        self.model = Model(copy.deepcopy(config))
        weights = BytesIO(verified_asset_bytes(WEIGHT_KEY))
        state_dict = torch.load(weights, map_location="cpu", weights_only=True)
        self.model.load_state_dict(state_dict, strict=True)
        self.model.to(device).eval()

    def assess(self, path: Path) -> VoiceAssessment:
        started = time.monotonic()
        samples = decode_audio(path)
        return self.assess_samples(samples, started=started)

    def assess_samples(self, samples, *, started: float | None = None) -> VoiceAssessment:
        """Same frozen protocol for raw and explicitly labelled offline stress conditions."""
        import torch

        started = time.monotonic() if started is None else started
        report = VoiceAssessment(device=self.device, duration_seconds=round(len(samples) / RATE, 4))
        issue = quality_error(samples)
        if issue:
            report.error_code = issue
        else:
            with torch.inference_mode():
                for start, end, chunk in windows(samples):
                    waveform = torch.from_numpy(chunk.copy()).unsqueeze(0).to(self.device)
                    _, output = self.model(waveform)
                    spoof, bona = (float(v) for v in output[0].cpu().tolist())
                    if not all(math.isfinite(v) for v in (spoof, bona)):
                        raise VoiceError("INVALID_MODEL_OUTPUT")
                    report.segments.append(
                        Segment(
                            round(start / RATE, 4),
                            round(end / RATE, 4),
                            bona,
                            spoof,
                            "SPOOF_LIKE" if spoof > bona else "BONAFIDE_LIKE",
                        )
                    )
            report.status = "SCORED_UNVALIDATED"
            report.acoustic_summary = summarize(report.segments)
            if report.acoustic_summary and report.acoustic_summary.conflicting_segments:
                report.limitations_vi.append(
                    "Các đoạn cho xu hướng trái nhau; "
                    "chưa thể xác nhận giả giọng hay vị trí cắt ghép."
                )
        report.elapsed_seconds = round(time.monotonic() - started, 3)
        return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Experimental local AASIST-L; no identity verdict")
    parser.add_argument("file", type=Path)
    parser.add_argument("--device", choices=("cpu", "mps"), default="cpu")
    parser.add_argument("--check-audio", action="store_true")
    args = parser.parse_args()
    started = time.monotonic()
    try:
        if args.check_audio:
            result = check_audio(args.file)
        else:
            result = LocalAasist(args.device).assess(args.file)
        result.elapsed_seconds = round(time.monotonic() - started, 3)
        print(json.dumps(asdict(result), allow_nan=False))
        return 0
    except (VoiceError, ValueError, OSError, ImportError, RuntimeError) as error:
        allowed = AUDIO_ERRORS | {
            "UNSUPPORTED_DEVICE",
            "MPS_UNAVAILABLE",
            "INVALID_MODEL_OUTPUT",
            "MODEL_ASSET_MISSING",
            "MODEL_CHECKSUM_MISMATCH",
        }
        unavailable = "AUDIO_CHECK_UNAVAILABLE" if args.check_audio else "MODEL_UNAVAILABLE"
        code = str(error) if str(error) in allowed else unavailable
        print(json.dumps(asdict(VoiceAssessment(error_code=code))))
        return 2


if __name__ == "__main__":
    sys.exit(main())
