"""Offline inference on a local audio file, outside the production worker."""

import argparse
import json
import subprocess
import time
from pathlib import Path

import numpy as np
import torch

from ..benchmarking.evaluate import peak_rss_bytes
from .adapter import Wav2Vec2Adapter
from .spec import MAX_SECONDS, MODEL_ID, WEIGHTS_SHA256

MAX_FILE_BYTES = 10 * 1024 * 1024


def decode_file(path: Path) -> tuple[np.ndarray, int]:
    if not path.is_file():
        raise ValueError("Audio file does not exist")
    with path.open("rb") as stream:
        payload = stream.read(MAX_FILE_BYTES + 1)
    if not 0 < len(payload) <= MAX_FILE_BYTES:
        raise ValueError("Audio is empty or exceeds 10 MiB")
    try:
        rate = int(
            subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "pipe",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=sample_rate",
                    "-of",
                    "default=nw=1:nk=1",
                    "pipe:0",
                ],
                input=payload,
                capture_output=True,
                check=True,
                timeout=10,
            ).stdout.strip()
        )
        if not 8000 <= rate <= 192000:
            raise ValueError("Unsupported audio sample rate")
        decoded = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-threads",
                "1",
                "-protocol_whitelist",
                "pipe",
                "-i",
                "pipe:0",
                "-map",
                "0:a:0",
                "-t",
                str(MAX_SECONDS + 0.1),
                "-ar",
                str(rate),
                "-ac",
                "1",
                "-f",
                "f32le",
                "pipe:1",
            ],
            input=payload,
            capture_output=True,
            check=True,
            timeout=15,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        raise ValueError("FFmpeg could not decode audio within the time limit") from None
    wave = np.frombuffer(decoded, dtype="<f4")
    if len(wave) > MAX_SECONDS * rate:
        raise ValueError("Audio exceeds 15 seconds")
    return wave, rate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--checkpoint-sha256")
    args = parser.parse_args()
    if bool(args.checkpoint) != bool(args.checkpoint_sha256):
        parser.error("Provide both --checkpoint and --checkpoint-sha256")
    try:
        torch.set_num_threads(2)
        started = time.perf_counter()
        adapter = Wav2Vec2Adapter(args.upstream)
        if args.checkpoint:
            adapter.restore(args.checkpoint, args.checkpoint_sha256)
        load_ms = (time.perf_counter() - started) * 1000
        started = time.perf_counter()
        value = adapter.score_wave(*decode_file(args.audio))
    except (ValueError, RuntimeError, OSError) as error:
        parser.exit(2, f"Cannot score audio: {error}\n")
    print(
        json.dumps(
            {
                "model": MODEL_ID,
                "revision": adapter.revision,
                "checkpoint_sha256": args.checkpoint_sha256 or WEIGHTS_SHA256,
                "score_direction": "higher_is_spoof",
                "spoof_margin": value,
                "load_ms": load_ms,
                "first_decode_and_score_ms": (time.perf_counter() - started) * 1000,
                "peak_rss_bytes": peak_rss_bytes(),
                "authenticity": "UNKNOWN",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
