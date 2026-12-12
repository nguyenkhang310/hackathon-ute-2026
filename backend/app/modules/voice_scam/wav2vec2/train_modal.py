"""Execute disposable H100 smoke or the locked 8k pilot on a private Modal Volume."""

import os
import re
from datetime import UTC

import modal

MODULE = "backend/app/modules/voice_scam"
REMOTE_MODULE = "/root/backend/app/modules/voice_scam"
VOLUME_NAME = os.environ.get("VSASV_VOLUME_NAME", "shipcode-nk-wav2vec2-v1")
app = modal.App("shipcode-nk-wav2vec2-training")
volume = modal.Volume.from_name(VOLUME_NAME)
image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg")
    .pip_install("torch==2.11.0+cu128", index_url="https://download.pytorch.org/whl/cu128")
    .pip_install_from_requirements(f"{MODULE}/wav2vec2/requirements.txt")
    .env({"PYTHONPATH": "/root/backend", "HF_HUB_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    .add_local_dir(
        f"{MODULE}/benchmarking",
        f"{REMOTE_MODULE}/benchmarking",
        ignore=["**/__pycache__/**", "**/*.pyc"],
    )
    .add_local_file(f"{MODULE}/summary.py", f"{REMOTE_MODULE}/summary.py")
    .add_local_dir(
        f"{MODULE}/wav2vec2",
        f"{REMOTE_MODULE}/wav2vec2",
        ignore=[".venv", ".venv/**", "runs", "runs/**", "**/__pycache__/**", "**/*.pyc"],
    )
)


def execute(mode, digest, run_id, epochs, microbatch, accumulation):
    from pathlib import Path

    from app.modules.voice_scam.wav2vec2.experiment import run

    volume.reload()
    root = Path("/data")
    out = root / "wav2vec2/runs" / run_id
    report = run(root, out, mode, digest, epochs, microbatch, accumulation, volume.commit)
    return {**report, "artifact_path": str(out.relative_to(root))}


@app.function(
    image=image,
    volumes={"/data": volume},
    gpu="H100",
    cpu=2,
    memory=8192,
    timeout=480,
    max_containers=1,
)
def smoke(run_id: str, microbatch: int, accumulation: int):
    return execute("smoke", "", run_id, 1, microbatch, accumulation)


@app.function(
    image=image,
    volumes={"/data": volume},
    gpu="H100",
    cpu=2,
    memory=12288,
    timeout=7200,
    max_containers=1,
)
def pilot(manifest_sha: str, run_id: str, epochs: int, microbatch: int, accumulation: int):
    return execute("pilot", manifest_sha, run_id, epochs, microbatch, accumulation)


@app.local_entrypoint()
def main(
    mode: str = "smoke",
    manifest_sha: str = "",
    run_id: str = "",
    epochs: int = 1,
    microbatch: int = 8,
    accumulation: int = 4,
):
    import json
    from datetime import datetime

    run_id = run_id or f"{mode}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", run_id):
        raise ValueError("Invalid run ID")
    if mode == "smoke":
        result = smoke.remote(run_id, microbatch, accumulation)
    elif mode == "pilot" and re.fullmatch(r"[a-f0-9]{64}", manifest_sha):
        result = pilot.remote(manifest_sha, run_id, epochs, microbatch, accumulation)
    else:
        raise ValueError("Pilot needs the canonical SHA-256; full training is unavailable here")
    print(json.dumps(result, indent=2))
