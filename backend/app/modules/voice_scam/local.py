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
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .assets import MANIFEST, ROOT, WEIGHT_KEY, verified_asset
from .summary import AcousticSummary, summarize

RATE = 16_000
WINDOW = 64_600  # Exactly the upstream ASVspoof evaluation window.
MAX_SECONDS = 60
MAX_BYTES = 10 * 1024 * 1024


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


def read_audio_bytes(path: Path) -> tuple[bytes, str]:
    """Local CLI input only; HTTP must supply its own validated private upload handle."""
    if path.suffix.lower() not in {".wav", ".mp3"}:
        raise VoiceError("UNSUPPORTED_AUDIO")
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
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


def decode_audio(path: Path):
    import numpy as np

    data, kind = read_audio_bytes(path)
    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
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
                str(RATE),
                "-f",
                "f32le",
                "pipe:1",
            ],
            input=data,
            capture_output=True,
            timeout=15,
            check=True,
        )
    except FileNotFoundError:
        raise VoiceError("FFMPEG_UNAVAILABLE") from None
    except subprocess.TimeoutExpired:
        raise VoiceError("AUDIO_DECODE_TIMEOUT") from None
    except subprocess.CalledProcessError:
        raise VoiceError("AUDIO_CORRUPTED") from None
    samples = np.frombuffer(result.stdout, dtype="<f4").copy()
    if len(samples) > MAX_SECONDS * RATE:
        raise VoiceError("AUDIO_TOO_LONG")
    if not samples.size or not np.isfinite(samples).all():
        raise VoiceError("AUDIO_CORRUPTED")
    return samples


def quality_error(samples) -> str | None:
    import numpy as np

    if len(samples) < 2 * RATE:
        return "AUDIO_TOO_SHORT"
    rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))
    if rms < 0.001:
        return "SILENT_OR_TOO_QUIET"
    if float(np.mean(np.abs(samples) >= 0.999)) > 0.01:
        return "AUDIO_CLIPPED"
    # Energy is NOT speech detection: speech presence remains unverified.
    return None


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
        verified_asset("aasist_l.json")
        from .vendor.aasist import Model

        if device not in {"cpu", "mps"}:
            raise VoiceError("UNSUPPORTED_DEVICE")
        if device == "mps" and not torch.backends.mps.is_available():
            raise VoiceError("MPS_UNAVAILABLE")
        torch.set_num_threads(2)
        config = json.loads((ROOT / "aasist_l.json").read_text())["model_config"]
        self.device = device
        self.model = Model(copy.deepcopy(config))
        self.model.load_state_dict(
            torch.load(verified_asset(WEIGHT_KEY), map_location="cpu", weights_only=True),
            strict=True,
        )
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
    args = parser.parse_args()
    started = time.monotonic()
    try:
        result = LocalAasist(args.device).assess(args.file)
        result.elapsed_seconds = round(time.monotonic() - started, 3)
        print(json.dumps(asdict(result), ensure_ascii=False, allow_nan=False))
        return 0
    except (VoiceError, ValueError, OSError, ImportError, RuntimeError) as error:
        allowed = {
            "UNSUPPORTED_AUDIO",
            "INVALID_AUDIO_SIZE",
            "AUDIO_UNREADABLE",
            "AUDIO_TYPE_MISMATCH",
            "AUDIO_CORRUPTED",
            "AUDIO_TOO_LONG",
            "AUDIO_DECODE_TIMEOUT",
            "FFMPEG_UNAVAILABLE",
            "UNSUPPORTED_DEVICE",
            "MPS_UNAVAILABLE",
            "INVALID_MODEL_OUTPUT",
            "MODEL_ASSET_MISSING",
            "MODEL_CHECKSUM_MISMATCH",
        }
        code = str(error) if str(error) in allowed else "MODEL_UNAVAILABLE"
        print(json.dumps(asdict(VoiceAssessment(error_code=code)), ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
