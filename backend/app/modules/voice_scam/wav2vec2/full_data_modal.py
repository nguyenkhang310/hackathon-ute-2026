"""Private CPU deployment for the exact full VSASV candidate."""

import os
import re
from pathlib import Path

import modal

APP = "shipcode-nk-vsasv-full-data"
APP_DIR = "backend/app/modules/voice_scam"
REMOTE = "/root/" + APP_DIR
VOLUME_NAME = os.getenv("VSASV_VOLUME_NAME", "shipcode-nk-wav2vec2-v1")

app = modal.App(APP)
volume = modal.Volume.from_name(VOLUME_NAME)
image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("httpx==0.29.0", "python-dotenv==1.2.4", "pyarrow==26.0.1", "numpy==2.5.5")
    .env({"PYTHONPATH": "/root/backend", "PYTHONDONTWRITEBYTECODE": "1"})
    .add_local_dir(
        f"{APP_DIR}/benchmarking",
        f"{REMOTE}/benchmarking",
        ignore=["**/__pycache__/**", "**/*.pyc"],
    )
    .add_local_file(f"{APP_DIR}/assets.py", f"{REMOTE}/assets.py")
    .add_local_file(f"{APP_DIR}/model_manifest.json", f"{REMOTE}/model_manifest.json")
    .add_local_dir(
        f"{APP_DIR}/wav2vec2",
        f"{REMOTE}/wav2vec2",
        ignore=[".venv", ".venv/**", "runs", "runs/**", "**/__pycache__/**", "**/*.pyc"],
    )
)

protocol = os.getenv("VSASV_PROTOCOL_DIR")
if protocol:
    for filename in ("dataset_manifest.jsonl", "dataset_info.json"):
        image = image.add_local_file(str(Path(protocol) / filename), f"/protocol/{filename}")


@app.function(
    image=image,
    volumes={"/data": volume},
    cpu=(4, 4),
    memory=(12288, 12288),
    timeout=10800,
    max_containers=1,
    retries=0,
    secrets=[modal.Secret.from_name(os.getenv("VSASV_HF_SECRET", "huggingface-secret"))],
)
def materialize(sha: str, stop_at: int):
    import httpx

    from app.modules.voice_scam.benchmarking.import_vsasv import VERIFIED_REVISION
    from app.modules.voice_scam.benchmarking.vsasv import credential, snapshot
    from app.modules.voice_scam.wav2vec2.full_prepare import prepare_full
    from app.modules.voice_scam.wav2vec2.run_state import TRAINING_DEADLINE, Progress

    if not re.fullmatch(r"[a-f0-9]{64}", sha):
        raise ValueError("Pass the exact frozen full candidate SHA-256")
    volume.reload()
    pilot = Path("/data/vsasv-shared-v1")
    output = Path("/data/vsasv-full-v1") / sha
    log = Progress(output / "progress.json", volume.commit, {"manifest_sha256": sha})
    token = credential()
    if not token:
        return log.emit("VERIFY_FULL_AUDIO", "BLOCKED_DATA", reason="AUTH_REQUIRED")
    log.emit("FULL_SOURCE_PREFLIGHT")
    try:
        with httpx.Client(
            headers={"Authorization": f"Bearer {token}"}, timeout=90, follow_redirects=True
        ) as client:
            inventory, payload = snapshot(client, revision=VERIFIED_REVISION)
            if payload is None:
                return log.emit("VERIFY_FULL_AUDIO", "BLOCKED_DATA", reason=inventory.get("status"))
            return prepare_full(
                client,
                inventory,
                pilot,
                output,
                Path("/protocol"),
                sha,
                volume.commit,
                min(stop_at, TRAINING_DEADLINE),
            )
    except TimeoutError:
        return log.emit("VERIFY_FULL_AUDIO", "STOPPED_DEADLINE")
    except httpx.HTTPError as error:
        # HTTP errors can carry signed redirect URLs.
        return log.emit("VERIFY_FULL_AUDIO", "FAILED", error_type=type(error).__name__)


@app.function(
    image=image,
    volumes={"/data": volume},
    cpu=(2, 2),
    memory=(4096, 4096),
    timeout=3600,
    max_containers=1,
    retries=0,
    secrets=[modal.Secret.from_name(os.getenv("VSASV_HF_SECRET", "huggingface-secret"))],
)
def survey_reserves():
    import httpx

    from app.modules.voice_scam.benchmarking.import_vsasv import VERIFIED_REVISION
    from app.modules.voice_scam.benchmarking.shared_data import survey
    from app.modules.voice_scam.benchmarking.vsasv import credential, snapshot

    volume.reload()
    root = Path("/data/vsasv-full-reserve-inventory")
    root.mkdir(parents=True, exist_ok=True)
    token = credential()
    if not token:
        raise RuntimeError("AUTH_REQUIRED")
    try:
        with httpx.Client(
            headers={"Authorization": f"Bearer {token}"}, timeout=90, follow_redirects=True
        ) as client:
            inventory, payload = snapshot(client, revision=VERIFIED_REVISION)
            if payload is None:
                raise RuntimeError(inventory.get("status", "SOURCE_UNAVAILABLE"))
            _, summary = survey(client, inventory, root, volume.commit)
    except httpx.HTTPError:
        raise RuntimeError("VSASV metadata survey encountered an HTTP error") from None
    return summary


@app.function(
    image=image,
    volumes={"/data": volume},
    cpu=(4, 4),
    memory=(12288, 12288),
    timeout=14400,
    max_containers=1,
    retries=0,
    secrets=[modal.Secret.from_name(os.getenv("VSASV_HF_SECRET", "huggingface-secret"))],
)
def repair_verified(source_sha: str, original_call_id: str, survey_call_id: str, stop_at: int):
    import httpx

    from app.modules.voice_scam.benchmarking.import_vsasv import VERIFIED_REVISION
    from app.modules.voice_scam.benchmarking.vsasv import credential, snapshot
    from app.modules.voice_scam.wav2vec2.full_repair import repair
    from app.modules.voice_scam.wav2vec2.run_state import TRAINING_DEADLINE, Progress, read_json

    if not re.fullmatch(r"[a-f0-9]{64}", source_sha):
        raise ValueError("Expected the original frozen candidate SHA-256")
    volume.reload()
    parent = Path("/data/vsasv-full-v1") / source_sha
    progress = Progress(
        parent / "repair/progress.json", volume.commit, {"parent_manifest_sha256": source_sha}
    )
    previous = parent / "repair/repair_report.json"
    if previous.is_file():
        previous_result = read_json(previous)
        if previous_result["status"] == "FULL_AUDIO_VERIFIED" or (
            "verified_replacements_ready" in previous_result
        ):
            return previous_result
    progress.emit("WAIT_FOR_ORIGINAL_AND_RESERVES")
    original = modal.FunctionCall.from_id(original_call_id).get()
    reserved = modal.FunctionCall.from_id(survey_call_id).get()
    volume.reload()
    if original.get("checked") != 50000 or original.get("source_manifest_sha256") != source_sha:
        return progress.emit(
            "REPAIR_CAPACITY", "BLOCKED_DATA", reason="Original scan is incomplete"
        )
    if original["status"] == "FULL_AUDIO_VERIFIED":
        return original
    if reserved.get("status") != "SURVEY_COMPLETE" or reserved.get("revision") != VERIFIED_REVISION:
        return progress.emit(
            "REPAIR_CAPACITY", "BLOCKED_DATA", reason="No verified reserve inventory"
        )
    token = credential()
    if not token:
        return progress.emit("REPAIR_CAPACITY", "BLOCKED_DATA", reason="AUTH_REQUIRED")
    try:
        with httpx.Client(
            headers={"Authorization": f"Bearer {token}"}, timeout=90, follow_redirects=True
        ) as client:
            inventory, payload = snapshot(client, revision=VERIFIED_REVISION)
            if payload is None:
                return progress.emit(
                    "REPAIR_CAPACITY", "BLOCKED_DATA", reason=inventory.get("status")
                )
            return repair(
                client,
                inventory,
                parent,
                Path("/data/vsasv-full-reserve-inventory"),
                source_sha,
                original,
                min(stop_at, TRAINING_DEADLINE),
                volume.commit,
            )
    except TimeoutError:
        return progress.emit("FULL_REPAIR", "STOPPED_DEADLINE")
    except httpx.HTTPError as error:
        return progress.emit("FULL_REPAIR", "FAILED", error_type=type(error).__name__)
