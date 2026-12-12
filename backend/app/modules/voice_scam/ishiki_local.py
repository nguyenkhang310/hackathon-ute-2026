"""Offline Compact + frozen-feature head worker; no downloads or external AI."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

from .assets import ISHIKI_MODEL, _read_asset
from .local import AUDIO_ERRORS, VoiceError, decode_audio, quality_error

MANIFEST_SHA = "970025d1dcbfeb392689dea6b8fd3ec0fd827f2ce24433e351b0fb69fe539093"


def verified_run(run_dir: Path) -> tuple[dict, dict, dict]:
    """Pin all deployment metadata and Safetensors; never execute artifact scripts."""
    import torch
    from safetensors.torch import load

    from .benchmarking.ishiki.adapter import FEATURE_COUNT, PREPROCESSING_ID

    contents = {}
    for name, meta in ISHIKI_MODEL.manifest["assets"].items():
        body = _read_asset(run_dir / name, 256 * 1024)
        if hashlib.sha256(body).hexdigest() != meta["sha256"]:
            raise VoiceError("MODEL_CHECKSUM_MISMATCH")
        contents[name] = body
    info = json.loads(contents["best_checkpoint/artifact.json"])
    calibration = json.loads(contents["threshold.json"])
    if (
        info["model_revision"] != ISHIKI_MODEL.revision
        or info["checkpoint_sha256"] != ISHIKI_MODEL.weights_sha256
        or info["preprocessing"] != PREPROCESSING_ID
        or info["manifest_sha256"] != MANIFEST_SHA
        or calibration["manifest_sha256"] != MANIFEST_SHA
        or calibration["checkpoint_sha256"] != ISHIKI_MODEL.weights_sha256
        or calibration["selected_model"] != "linear_head"
        or calibration["score_direction"] != "higher_is_spoof"
        or calibration["source"] != "calibration/raw only"
        or not math.isfinite(calibration["threshold"])
    ):
        raise VoiceError("MODEL_CALIBRATION_MISMATCH")
    state = load(contents["best_checkpoint/model.safetensors"])
    shapes = {"weight": (1, FEATURE_COUNT), "bias": (1,),
              "mean": (FEATURE_COUNT,), "scale": (FEATURE_COUNT,)}
    if state.keys() != shapes.keys() or any(
        tensor.shape != shapes[key] or tensor.dtype != torch.float32
        or not torch.isfinite(tensor).all() for key, tensor in state.items()
    ) or (state["scale"] <= 0).any():
        raise VoiceError("INVALID_MODEL_OUTPUT")
    probe = torch.tensor(info["reload_probe"]["features"], dtype=torch.float32)
    actual = score_features(state, probe)
    expected = torch.tensor(info["reload_probe"]["scores"], dtype=torch.float32)
    if not torch.allclose(actual, expected, rtol=1e-6, atol=1e-6):
        raise VoiceError("MODEL_CHECKSUM_MISMATCH")
    return state, info, calibration


def score_features(state: dict, features):
    import torch

    return torch.nn.functional.linear(
        (features - state["mean"]) / state["scale"], state["weight"], state["bias"]
    ).flatten()


def assess(path: Path, checkpoint: Path, config: Path, run_dir: Path) -> dict:
    import torch

    from .benchmarking.ishiki.adapter import load_compact, prepare_waveform

    started = time.monotonic()
    samples = decode_audio(path)
    issue = quality_error(samples)
    if issue:
        raise VoiceError(issue)
    # Check crop quality too: later speech must not authorize scoring a silent prefix.
    issue = quality_error(samples[:64600])
    if issue:
        raise VoiceError(issue)
    torch.set_num_threads(2)
    state, _, calibration = verified_run(run_dir)
    detector = load_compact(checkpoint, "cpu", config=config)
    with torch.inference_mode():
        crop = prepare_waveform(torch.from_numpy(samples))
        features = detector.features(crop.unsqueeze(0)).float()
        score = float(score_features(state, features).item())
    if not math.isfinite(score):
        raise VoiceError("INVALID_MODEL_OUTPUT")
    threshold = calibration["threshold"]
    duration = round(len(samples) / 16000, 4)
    return {
        **identity(),
        "status": "SCORED_PILOT", "authenticity": "UNKNOWN",
        "vietnamese_validated": False, "duration_seconds": duration,
        "elapsed_seconds": round(time.monotonic() - started, 3), "error_code": None,
        "segments": [], "acoustic_summary": None,
        "pilot_detection": {
            "score": score, "threshold": threshold,
            "decision": "SPOOF_LIKE" if score >= threshold else "BONAFIDE_LIKE",
            "analyzed_seconds": min(duration, 4.0375), "scope": "first_window_64600",
            "calibration_scope": "pilot_development", "manifest_sha256": MANIFEST_SHA,
        },
        "limitations_vi": [
            "Chỉ xét tối đa 4,04 giây đầu; chưa xác minh danh tính hay toàn bộ cuộc gọi.",
            "Ngưỡng từ pilot tiếng Việt; điểm không phải xác suất giọng giả.",
            "Nén MP3, kênh điện thoại và giọng mới có thể làm kết quả sai.",
            "CPU dùng FP32, khác số học GPU benchmark; chưa đo lại toàn cohort trên CPU.",
        ],
    }


def identity() -> dict:
    return {"model": ISHIKI_MODEL.display_name, "revision": ISHIKI_MODEL.revision,
            "weights_sha256": ISHIKI_MODEL.weights_sha256, "device": "cpu"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--checkpoint", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--run-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = assess(args.file, args.checkpoint, args.config, args.run_dir)
    except (OSError, ValueError, ImportError, RuntimeError, VoiceError) as error:
        allowed = AUDIO_ERRORS | {
            "MODEL_CHECKSUM_MISMATCH", "MODEL_CALIBRATION_MISMATCH", "MODEL_ASSET_MISSING",
            "INVALID_MODEL_OUTPUT",
        }
        code = str(error) if str(error) in allowed else "MODEL_UNAVAILABLE"
        print(json.dumps({**identity(), "error_code": code}, allow_nan=False))
        return 2
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
