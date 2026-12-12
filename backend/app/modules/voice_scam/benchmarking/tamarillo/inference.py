"""Score one audio file with the pinned Tamarillo encoder and an exported head.

    PYTHONPATH=backend python -m app.modules.voice_scam.benchmarking.tamarillo.inference \
        call.wav --model-dir <dir with config.json, preprocessor_config.json, model.safetensors> \
        --head <best_checkpoint dir> --checkpoint-sha256 <sha> [--threshold-json threshold.json]

Without --head the original Tamarillo head is used. Prints raw margin (higher = more spoof
evidence), latency and, when a threshold file is given, the pilot operating-point decision.
The pilot threshold is development evidence, not a validated Vietnamese product threshold.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path


def decode(path: Path) -> object:
    """ffmpeg decode to 16 kHz mono float32; no loudness or denoise processing."""
    import numpy as np

    output = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000"]
        + ["-f", "f32le", "pipe:1"],
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout
    return np.frombuffer(output, dtype="<f4").copy()


def main() -> int:
    import torch  # type: ignore[import-not-found]

    from ..training import load_artifact
    from .adapter import TamarilloEncoder, build_head, head_state_from_model, margin, to_16k

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--head", type=Path)
    parser.add_argument("--checkpoint-sha256")
    parser.add_argument("--threshold-json", type=Path)
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    args = parser.parse_args()
    device = torch.device(args.device)
    encoder = TamarilloEncoder(args.model_dir, device)
    head = build_head().to(device)
    if args.head:
        if not args.checkpoint_sha256:
            parser.error("--head requires --checkpoint-sha256")
        head.load_state_dict(load_artifact(args.head, args.checkpoint_sha256), strict=True)
    else:
        head.load_state_dict(head_state_from_model(encoder.model), strict=True)
    head.eval()
    started = time.perf_counter()
    audio = to_16k(decode(args.audio), 16000)
    with torch.no_grad():
        score = float(margin(head(encoder.clip_feature(audio)[None]))[0])
    result: dict[str, object] = {
        "score": score,
        "score_direction": "higher_is_spoof",
        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        "device": str(device),
        "authenticity": "UNKNOWN",
    }
    if args.threshold_json:
        threshold = json.loads(args.threshold_json.read_text(encoding="utf-8"))["threshold"]
        result["pilot_flag_spoof"] = score >= threshold
        result["threshold"] = threshold
        result["note"] = "pilot development threshold; not validated for production"
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
