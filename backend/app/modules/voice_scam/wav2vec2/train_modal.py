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
    cpu=(4, 4),
    memory=(12288, 12288),
    timeout=480,
    max_containers=1,
)
def profile_h100(run_id: str = "profile-h100-v1"):
    from pathlib import Path

    from app.modules.voice_scam.wav2vec2.frozen import profile

    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", run_id):
        raise ValueError("Invalid profile run ID")
    volume.reload()
    return profile(Path("/data"), Path("/data/wav2vec2/runs") / run_id, volume.commit)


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
    if leases.get(f"controller:{VOLUME_NAME}") is not None:
        raise RuntimeError("Use the existing autonomous controller for this Volume")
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


# The controller, data verifier, GPU and CPU export all execute inside the detached App.
cpu_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("httpx==0.29.0", "python-dotenv==1.2.4", "pyarrow==26.0.1", "numpy==2.5.5")
    .env({"PYTHONPATH": "/root/backend", "PYTHONDONTWRITEBYTECODE": "1"})
    .add_local_dir(
        f"{MODULE}/benchmarking",
        f"{REMOTE_MODULE}/benchmarking",
        ignore=["**/__pycache__/**", "**/*.pyc"],
    )
    .add_local_file(f"{MODULE}/assets.py", f"{REMOTE_MODULE}/assets.py")
    .add_local_file(f"{MODULE}/model_manifest.json", f"{REMOTE_MODULE}/model_manifest.json")
    .add_local_dir(
        f"{MODULE}/wav2vec2",
        f"{REMOTE_MODULE}/wav2vec2",
        ignore=[".venv", ".venv/**", "runs", "runs/**", "**/__pycache__/**", "**/*.pyc"],
    )
)
local_protocol = os.environ.get("VSASV_PROTOCOL_DIR")
if local_protocol:
    from pathlib import Path

    for filename in ("dataset_manifest.jsonl", "dataset_info.json"):
        cpu_image = cpu_image.add_local_file(
            str(Path(local_protocol) / filename), f"/protocol/{filename}"
        )
leases = modal.Dict.from_name("shipcode-nk-wav2vec2-private-runs", create_if_missing=True)


@app.function(
    image=cpu_image,
    volumes={"/data": volume},
    cpu=(2, 2),
    memory=(4096, 8192),
    timeout=6600,
    max_containers=1,
    secrets=[modal.Secret.from_name(os.environ.get("VSASV_HF_SECRET", "huggingface-secret"))],
)
def prepare_and_verify(sha: str, allow_download: bool):
    from collections import Counter
    from pathlib import Path

    import httpx

    from app.modules.voice_scam.benchmarking.import_vsasv import VERIFIED_REVISION
    from app.modules.voice_scam.benchmarking.shared_data import prepare_pilot
    from app.modules.voice_scam.benchmarking.training import AudioDataset, load_cohort
    from app.modules.voice_scam.benchmarking.vsasv import credential, snapshot
    from app.modules.voice_scam.wav2vec2.run_state import atomic_json

    volume.reload()
    root = Path("/data/vsasv-shared-v1")
    verified = root / f"pilot-integrity-{sha}.json"
    if allow_download and not (root / "dataset_manifest.jsonl").exists():
        mounted = Path("/protocol")
        load_cohort(mounted, sha)
        token = credential()
        if not token:
            raise ValueError("AUTH_REQUIRED")
        try:
            with httpx.Client(
                headers={"Authorization": f"Bearer {token}"}, timeout=60, follow_redirects=True
            ) as client:
                metadata, payload = snapshot(client, revision=VERIFIED_REVISION)
                if payload is None:
                    return {"status": "BLOCKED_DATA", "detail": metadata.get("status")}
                root.mkdir(parents=True, exist_ok=True)
                replica = prepare_pilot(
                    client, metadata, root, volume.commit, replicate=True, protocol_root=mounted
                )
        except (httpx.ConnectError, httpx.ReadTimeout):
            raise ConnectionError("Transient error reading the pinned VSASV revision") from None
        except httpx.HTTPError:
            raise RuntimeError("HF request failed while preparing verified VSASV audio") from None
        if replica["status"] != "VERIFIED":
            return {"status": "BLOCKED_DATA", "missing": len(replica.get("missing", []))}
    entries = load_cohort(root, sha)
    splits = Counter(item.split for item in entries)
    if splits != {"train": 5600, "validation": 800, "calibration": 400, "test": 1200}:
        raise ValueError("Pilot split counts differ from the shared protocol")
    if verified.exists():
        from app.modules.voice_scam.wav2vec2.run_state import read_json

        return read_json(verified)
    counts = Counter()
    for split in splits:
        for sample in AudioDataset(root, entries, split):
            counts[sample.entry.attack_type if sample.entry.label == "spoof" else "bonafide"] += 1
        print(
            {
                "stage": "PREPARE_DATA",
                "status": "RUNNING",
                "verified_split": split,
                "samples_processed": sum(counts.values()),
                "total_samples": 8000,
            },
            flush=True,
        )
    result = {
        "status": "VERIFIED",
        "manifest_sha256": sha,
        "dataset_revision": VERIFIED_REVISION,
        "split_counts": dict(splits),
        "attack_counts": dict(counts),
        "samples": len(entries),
    }
    atomic_json(verified, result)
    volume.commit()
    return result


@app.function(
    image=image,
    volumes={"/data": volume},
    gpu="H100",
    cpu=(4, 4),
    memory=(12288, 12288),
    timeout=7200,
    max_containers=1,
)
def train_verified_pilot(run_id: str, sha: str, deadline: int, epochs: int):
    from pathlib import Path

    from app.modules.voice_scam.wav2vec2.pilot_cached import DeadlineReached, run_pilot

    volume.reload()
    root = Path("/data")
    out = root / "wav2vec2/artifacts/wav2vec2" / run_id
    try:
        return run_pilot(root, out, sha, deadline, epochs, volume.commit)
    except DeadlineReached:
        return {
            "status": "STOPPED_DEADLINE",
            "best_checkpoint_saved": (out / "best_checkpoint").is_dir(),
        }


@app.function(
    image=image,
    volumes={"/data": volume},
    cpu=(2, 2),
    memory=(8192, 8192),
    timeout=240,
    max_containers=1,
)
def export_pilot(run_id: str, sha: str):
    import shutil
    from pathlib import Path

    from app.modules.voice_scam.wav2vec2.pilot_cached import cpu_diagnostics
    from app.modules.voice_scam.wav2vec2.run_state import atomic_json, read_json

    volume.reload()
    root = Path("/data")
    output = root / "wav2vec2/artifacts/wav2vec2" / run_id
    result = read_json(output / "gpu_result.json")
    result["cpu"] = cpu_diagnostics(root, output, sha)
    for source, dest in (("infer.py", "inference.py"), ("requirements.txt", "requirements.txt")):
        shutil.copyfile(Path(REMOTE_MODULE) / "wav2vec2" / source, output / dest)
    atomic_json(output / "metrics.json", result)
    volume.commit()
    return result


@app.function(
    image=cpu_image,
    volumes={"/data": volume},
    cpu=(0.25, 0.25),
    memory=(512, 512),
    timeout=25200,
    max_containers=1,
)
def controller(
    run_id: str,
    sha: str,
    metered: float,
    wait_replica: bool,
    epochs: int,
    budget: float,
    deadline: int,
    owner: str,
    resume_stopped: str = "",
):
    import time
    import traceback
    from pathlib import Path

    from app.modules.voice_scam.wav2vec2.run_state import (
        RETRYABLE_NAMES,
        TRAINING_DEADLINE,
        Progress,
        atomic_json,
        limits,
        read_json,
        safe_id,
    )

    safe_id(run_id)
    if not re.fullmatch(r"[a-f0-9]{64}", sha) or epochs not in (1, 2):
        raise ValueError("The pilot needs a canonical SHA-256 and 1–2 epochs")
    deadline = min(deadline, TRAINING_DEADLINE)
    root = Path("/data")
    lock_key = f"controller:{VOLUME_NAME}"
    claim = {"app_id": owner, "run_id": run_id}
    active = leases.get(lock_key)
    if resume_stopped and active == {"app_id": resume_stopped, "run_id": run_id}:
        leases.pop(lock_key, None)
    if not leases.put(lock_key, claim, skip_if_exists=True) and leases.get(lock_key) != claim:
        return {"status": "DUPLICATE", "existing": leases.get(lock_key)}
    volume.reload()
    output = root / "wav2vec2/artifacts/wav2vec2" / run_id
    progress = Progress(
        output / "progress.json", volume.commit, {"manifest_sha256": sha, "app_id": owner}
    )
    receipt = output / "controller_calls.json"
    calls = read_json(receipt) if receipt.exists() else {}
    if resume_stopped:
        calls = {
            name: attempts
            for name, attempts in calls.items()
            if attempts[-1]["state"] == "RETURNED"
            and (name != "PILOT_GPU" or (output / "gpu_result.json").exists())
        }
        atomic_json(receipt, calls)
        volume.commit()

    def stage(name, function, args, *, retry_limit=2):
        attempts = calls.setdefault(name, [])
        while len(attempts) <= retry_limit:
            if not attempts or attempts[-1]["state"] == "TRANSIENT":
                call = function.spawn(*args)
                attempts.append({"call_id": call.object_id, "state": "SUBMITTED"})
                atomic_json(receipt, calls)
                volume.commit()
            call = modal.FunctionCall.from_id(attempts[-1]["call_id"])
            try:
                result = call.get()
                volume.reload()
                attempts[-1]["state"] = "RETURNED"
                atomic_json(receipt, calls)
                volume.commit()
                return result
            except Exception as error:
                # Only retry infrastructure/network failures. Do not repeat failed loader checks.
                retryable = type(error).__name__ in RETRYABLE_NAMES
                attempts[-1]["state"] = "TRANSIENT" if retryable else "FAILED"
                attempts[-1]["error_type"] = type(error).__name__
                volume.reload()
                atomic_json(receipt, calls)
                volume.commit()
                if not retryable or len(attempts) > retry_limit or time.time() + 300 >= deadline:
                    raise
                progress.emit(name, "WARNING", warning="TRANSIENT_RETRY", attempt=len(attempts))
                time.sleep(10 * len(attempts))
        raise RuntimeError("Retry budget exhausted")

    try:
        if (output / "metrics.json").exists() and (output / "benchmark_report.md").exists():
            return progress.emit("FINISHED", "COMPLETED_PILOT")
        progress.emit(
            "PREFLIGHT", metered_usd_at_submission=metered, hard_incremental_cap_usd=budget
        )
        profile = read_json(root / "wav2vec2/runs/profile-h100-v1/profile.json")
        smoke = read_json(root / "wav2vec2/runs/smoke-20261212T150751Z/summary.json")
        if profile["status"] != "GPU_PROFILE_VERIFIED" or smoke["status"] != "GPU_SMOKE_VERIFIED":
            raise RuntimeError("Missing verified GPU engineering evidence")
        available, cap = limits(metered, deadline, budget)
        if available < 600:
            reason = "STOPPED_DEADLINE" if time.time() + 900 >= deadline else "STOPPED_BUDGET"
            return progress.emit("FINISHED", reason)
        progress.emit("PREPARE_DATA", external_replication=wait_replica, gpu_requested=False)
        manifest = root / "vsasv-shared-v1/dataset_manifest.jsonl"
        if wait_replica:
            wait_end = min(time.time() + 6600, deadline - 900)
            while not manifest.is_file():
                replica = manifest.parent / "replication_report.json"
                if replica.is_file() and read_json(replica).get("status") == "PARTIAL":
                    return progress.emit(
                        "FINISHED", "BLOCKED_DATA", reason="Replica contains missing samples"
                    )
                if time.time() >= wait_end:
                    return progress.emit(
                        "FINISHED", "BLOCKED_DATA", reason="Verified replica unavailable"
                    )
                time.sleep(15)
                volume.reload()
                progress.emit("PREPARE_DATA", force=False, waiting_for_verified_replica=True)
        cpu = stage("PREPARE_DATA", prepare_and_verify, (sha, not wait_replica))
        if cpu["status"] != "VERIFIED":
            return progress.emit("FINISHED", "BLOCKED_DATA", preparation=cpu)
        progress.emit(
            "SMOKE_TEST", evidence_reused=True, gpu_device=profile["device"], integrity=cpu
        )
        max_gpu_s, cap = limits(metered, deadline, budget)
        if max_gpu_s < 600:
            reason = "STOPPED_DEADLINE" if time.time() + 900 >= deadline else "STOPPED_BUDGET"
            return progress.emit("FINISHED", reason)
        progress.emit(
            "PRETRAINED_BASELINE", gpu_timeout_seconds=max_gpu_s, incremental_cost_cap_usd=cap
        )
        # No automatic second allocation after a reserved GPU timeout. A recovered
        # controller reconnects to the exact child call, and checkpoints survive a manual resume.
        gpu = stage(
            "PILOT_GPU",
            train_verified_pilot.with_options(timeout=max_gpu_s),
            (run_id, sha, min(deadline - 300, int(time.time()) + max_gpu_s - 90), epochs),
            retry_limit=0,
        )
        if gpu["status"] != "PILOT_GPU_COMPLETE":
            return progress.emit("FINISHED", gpu["status"], gpu_result=gpu)
        progress.emit("AUTO_DECISION")
        manifest_info = read_json(manifest.parent / "dataset_info.json")
        full = {
            "eligible": False,
            "reason": "Canonical full audio has not been verified by the shared protocol",
            "manifest_status": manifest_info.get("status"),
            "baseline_validation_auc": gpu["baseline_validation"]["roc_auc"],
            "best_validation_auc": gpu["best_validation"]["roc_auc"],
        }
        atomic_json(output / "full_decision.json", full)
        volume.commit()
        progress.emit("ARTIFACT_EXPORT")
        report = stage("ARTIFACT_EXPORT", export_pilot, (run_id, sha))
        raw = report["fine_tuned"]["test"]["raw"]
        lines = [
            "# Wav2Vec2 pilot VSASV",
            "",
            f"Manifest `{sha}`.",
            "",
            "| Metric | Pretrained raw | Fine-tuned raw |",
            "| --- | ---: | ---: |",
        ]
        for metric in (
            "accuracy",
            "precision",
            "recall",
            "f1",
            "false_positive_rate",
            "false_negative_rate",
            "eer",
            "roc_auc",
            "coverage",
        ):
            lines.append(
                f"| {metric} | {report['baseline']['test']['raw'][metric]} | {raw[metric]} |"
            )
        lines.extend(
            [
                "",
                "Attack type, confusion matrix and codec results are in metrics.json.",
                "Full needs the owner's verified full audio cohort. Final test was held out.",
                "",
            ]
        )
        (output / "benchmark_report.md").write_text("\n".join(lines), encoding="utf-8")
        return progress.emit(
            "FINISHED",
            "COMPLETED_PILOT",
            estimated_cost_usd=gpu["estimated_gpu_compute_usd"],
            full_decision=full,
            artifact_path=str(output.relative_to(root)),
        )
    except Exception as error:
        traceback.print_exc()
        return progress.emit("FINISHED", "FAILED", error_type=type(error).__name__)
    finally:
        if leases.get(lock_key) == claim:
            leases.pop(lock_key, None)


@app.function(
    image=image,
    volumes={"/data": volume},
    gpu="H100",
    cpu=(4, 4),
    memory=(12288, 12288),
    timeout=7200,
    max_containers=1,
    retries=0,
)
def full_gpu(run_id: str, source_sha: str, pilot_id: str, deadline: int, epochs: int):
    from pathlib import Path

    from app.modules.voice_scam.wav2vec2.full_training import train_full
    from app.modules.voice_scam.wav2vec2.pilot_cached import DeadlineReached
    from app.modules.voice_scam.wav2vec2.run_state import Progress, safe_id

    for name in (run_id, pilot_id):
        safe_id(name)
    if not re.fullmatch(r"[a-f0-9]{64}", source_sha):
        raise ValueError("Invalid frozen manifest SHA-256")
    volume.reload()
    root = Path("/data")
    output = root / "wav2vec2/artifacts/wav2vec2" / run_id
    try:
        return train_full(root, output, source_sha, pilot_id, deadline, epochs, volume.commit)
    except DeadlineReached:
        return Progress(output / "progress.json", volume.commit).emit(
            "FINISHED", "STOPPED_DEADLINE"
        )


@app.function(
    image=cpu_image,
    volumes={"/data": volume},
    cpu=(0.25, 0.25),
    memory=(512, 512),
    timeout=24600,
    max_containers=1,
    retries=0,
)
def full_controller(
    run_id: str,
    source_sha: str,
    pilot_id: str,
    data_call_id: str,
    billed_start: float,
    claim_id: str,
    epochs: int = 2,
):
    import time
    from pathlib import Path

    from app.modules.voice_scam.wav2vec2.run_state import (
        TRAINING_DEADLINE,
        Progress,
        atomic_json,
        limits,
        read_json,
        safe_id,
    )

    for name in (run_id, pilot_id):
        safe_id(name)
    if not re.fullmatch(r"[a-f0-9]{64}", source_sha):
        raise ValueError("Invalid frozen manifest SHA-256")
    lock_key = f"controller:{VOLUME_NAME}"
    claim = {"run_id": run_id, "claim_id": claim_id}
    if not leases.put(lock_key, claim, skip_if_exists=True) and leases.get(lock_key) != claim:
        return {"status": "DUPLICATE", "existing": leases.get(lock_key)}
    volume.reload()
    root = Path("/data")
    output = root / "wav2vec2/artifacts/wav2vec2" / run_id
    progress = Progress(
        output / "controller_progress.json", volume.commit, {"manifest_sha256": source_sha}
    )
    try:
        progress.emit("VERIFY_FULL_AUDIO", data_call_id=data_call_id, gpu_requested=False)
        validated = modal.FunctionCall.from_id(data_call_id).get()
        verified_sha = validated.get("source_manifest_sha256")
        if (
            validated["status"] != "FULL_AUDIO_VERIFIED"
            or validated["verified"] != 50000
            or not isinstance(verified_sha, str)
            or not re.fullmatch(r"[a-f0-9]{64}", verified_sha)
            or validated.get("parent_manifest_sha256", verified_sha) != source_sha
        ):
            volume.reload()
            return progress.emit("FINISHED", "BLOCKED_DATA", integrity=validated)
        volume.reload()
        verified = read_json(root / "vsasv-full-v1" / verified_sha / "full_integrity.json")
        if verified != validated:
            raise ValueError("Data result differs from the committed audio integrity receipt")
        # Reserve CPU/egress overhead and bound the actual GPU invocation.
        seconds, cap = limits(billed_start, TRAINING_DEADLINE, requested=11)
        if seconds < 4200:
            reason = (
                "STOPPED_DEADLINE" if TRAINING_DEADLINE - time.time() < 4500 else "STOPPED_BUDGET"
            )
            return progress.emit("FINISHED", reason, gpu_seconds_available=seconds)
        receipt = output / "full_gpu_call.json"
        if receipt.exists():
            call = modal.FunctionCall.from_id(read_json(receipt)["call_id"])
        else:
            progress.emit("FULL_PREFLIGHT", gpu_timeout_seconds=seconds, run_cost_cap_usd=cap)
            deadline = min(TRAINING_DEADLINE - 300, int(time.time()) + seconds - 60)
            call = full_gpu.with_options(timeout=seconds).spawn(
                run_id, verified_sha, pilot_id, deadline, epochs
            )
            atomic_json(receipt, {"call_id": call.object_id, "cutoff_epoch": deadline})
            volume.commit()
        result = call.get()
        volume.reload()
        return progress.emit("FINISHED", result["status"], result=result)
    except Exception as error:
        return progress.emit("FINISHED", "FAILED", error_type=type(error).__name__)
    finally:
        if leases.get(lock_key) == claim:
            leases.pop(lock_key, None)
