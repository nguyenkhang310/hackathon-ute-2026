"""Remote CPU controller; only the bounded feature stage reserves an L4 GPU."""

import os

import modal

app = modal.App("shipcode-ishiki-pilot")
volume = modal.Volume.from_name(os.environ.get("VSASV_VOLUME_NAME", "shipcode-vsasv-shared"))
locks = modal.Dict.from_name("shipcode-ishiki-pilot-locks", create_if_missing=True)
image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg")
    .pip_install("torch==2.11.0+cu128", index_url="https://download.pytorch.org/whl/cu128")
    .pip_install("numpy==2.5.5", "scipy==1.16.3", "safetensors==0.5.3", "huggingface-hub==0.36.0")
    .env({"PYTHONPATH": "/root/backend", "PYTHONDONTWRITEBYTECODE": "1"})
    .add_local_dir(
        "backend/app/modules/voice_scam/benchmarking",
        remote_path="/root/backend/app/modules/voice_scam/benchmarking",
        ignore=["**/__pycache__/**", "**/*.pyc"],
    )
    .add_local_file(
        "backend/app/modules/voice_scam/summary.py",
        remote_path="/root/backend/app/modules/voice_scam/summary.py",
    )
)
VOLUMES = {"/data": volume}


def paths(run_id: str):
    import re
    from pathlib import Path

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", run_id):
        raise ValueError("Invalid run ID")
    return Path("/data/vsasv-shared-v1"), Path("/data/artifacts/ishiki") / run_id


def progress(run_dir, stage: str, **fields):
    import time

    from app.modules.voice_scam.benchmarking.ishiki.pipeline import atomic_json

    value = {
        "model": "ishiki-compact",
        "stage": stage,
        "status": "RUNNING",
        "epoch": None,
        "global_step": 0,
        "samples_processed": 0,
        "total_samples": 10400,
        "loss": None,
        "samples_per_second": None,
        "gpu_memory_gb": None,
        "eta_minutes": None,
        "estimated_cost_usd": None,
        "updated_at_unix": time.time(),
        **fields,
    }
    atomic_json(run_dir / "progress.json", value)
    print(__import__("json").dumps(value, allow_nan=False), flush=True)
    volume.commit()
    return value


@app.function(
    image=image,
    volumes=VOLUMES,
    cpu=4,
    memory=16384,
    timeout=1800,
    max_containers=1,
    retries=0,
    nonpreemptible=True,
)
def prepare(run_id: str) -> dict:
    return _prepare_audio(run_id)


def _prepare_audio(
    run_id: str, *, full: bool = False, part_index: int = 0, parts: int = 1,
    sub_index: int = 0, sub_parts: int = 1,
) -> dict:
    import json
    import math
    import shutil
    import time

    import numpy as np
    from huggingface_hub import hf_hub_download
    from scipy.signal import resample_poly

    from app.modules.voice_scam.benchmarking.evaluate import transform
    from app.modules.voice_scam.benchmarking.ishiki.pipeline import (
        CONFIG_SHA,
        MANIFEST_SHA,
        MODEL_ID,
        MODEL_REVISION,
        MODEL_SHA,
        adapter_preprocessing,
        atomic_json,
        fingerprint,
        full_training_manifest,
        sha256,
        validate_resume,
    )
    from app.modules.voice_scam.benchmarking.manifest import read_audio_bytes, read_float_wav
    from app.modules.voice_scam.benchmarking.training import load_cohort

    volume.reload()
    root, run_dir = paths(run_id)
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest_sha = MANIFEST_SHA
    if full:
        entries, manifest_sha = full_training_manifest(root, run_dir)
    else:
        entries = load_cohort(root, MANIFEST_SHA)
    if not full and len(entries) != 8000:
        raise ValueError("The official pilot must contain 8000 samples")
    entries = partition_entries(entries, part_index, parts)
    entries = partition_entries(entries, sub_index, sub_parts)
    for name in ("dataset_manifest.jsonl", "dataset_info.json"):
        shutil.copyfile(root / name, run_dir / name)
    model_dir = root / "models" / MODEL_REVISION
    model_dir.mkdir(parents=True, exist_ok=True)
    for name, expected in (("model.safetensors", MODEL_SHA), ("config.json", CONFIG_SHA)):
        destination = model_dir / name
        if destination.exists() and sha256(destination) != expected:
            raise ValueError("Existing model asset checksum mismatch; refusing replacement")
        if not destination.exists():
            downloaded = hf_hub_download(
                MODEL_ID,
                name,
                revision=MODEL_REVISION,
                token=False,
                cache_dir=str(root / "model-hf-cache"),
            )
            if sha256(__import__("pathlib").Path(downloaded)) != expected:
                raise ValueError("Downloaded model checksum mismatch")
            staged = destination.with_suffix(destination.suffix + ".tmp")
            shutil.copyfile(downloaded, staged)
            os.replace(staged, destination)
    adapter_dir = __import__("pathlib").Path(__file__).parent
    preprocessing = adapter_preprocessing(adapter_dir)
    rows = []
    for entry in entries:
        conditions = ("raw", "telephone", "mp3_64k") if entry.split == "test" else ("raw",)
        for condition in conditions:
            rows.append({"id": entry.id, "sha256": entry.sha256, "condition": condition})
    key = fingerprint(
        manifest_sha,
        MODEL_SHA,
        preprocessing,
        [(row["id"], row["sha256"], row["condition"]) for row in rows],
    )
    identity = {"cache_key": key, "rows": rows, "preprocessing": preprocessing}
    metadata = run_dir / "prepared.json"
    if metadata.exists():
        validate_resume(json.loads(metadata.read_text()), identity)
        prepared = np.load(run_dir / "prepared.npy", mmap_mode="r", allow_pickle=False)
        if prepared.shape != (len(rows), 64600) or prepared.dtype != np.float32:
            raise ValueError("Prepared tensor shape/dtype differs")
        integrity = json.loads((run_dir / "prepared_integrity.json").read_text())
        if integrity["sha256"] != sha256(run_dir / "prepared.npy"):
            raise ValueError("Prepared waveform cache checksum differs")
        return {"rows": len(rows), "cache_key": key, "reused": True}
    progress(run_dir, "PREPARE_DATA", model_revision=MODEL_REVISION, total_samples=len(rows))
    temporary = run_dir / "prepared.tmp.npy"
    samples = np.lib.format.open_memmap(
        temporary, mode="w+", dtype=np.float32, shape=(len(rows), 64600)
    )
    offset = 0
    started = last_log = time.monotonic()
    def load_audio(entry):
        return read_float_wav(read_audio_bytes(root, entry))

    for entry, (waveform, rate) in zip(entries, prefetch_audio(entries, load_audio), strict=True):
        audio = np.asarray(waveform, dtype=np.float32)
        if rate != 16000:
            divisor = math.gcd(rate, 16000)
            audio = resample_poly(audio, 16000 // divisor, rate // divisor).astype(np.float32)
        conditions = ("raw", "telephone", "mp3_64k") if entry.split == "test" else ("raw",)
        for condition in conditions:
            transformed = transform(audio, condition)
            if not transformed.size or not np.isfinite(transformed).all():
                raise ValueError("Invalid waveform; do not silently drop cohort samples")
            cropped = transformed[:64600]
            if len(cropped) < 64600:
                cropped = np.tile(cropped, math.ceil(64600 / len(cropped)))[:64600]
            samples[offset] = cropped
            offset += 1
        if time.monotonic() - last_log >= 60:
            progress(
                run_dir,
                "PREPARE_DATA",
                samples_processed=offset,
                total_samples=len(rows),
                samples_per_second=offset / (time.monotonic() - started),
            )
            last_log = time.monotonic()
    samples.flush()
    del samples
    os.replace(temporary, run_dir / "prepared.npy")
    atomic_json(
        run_dir / "prepared_integrity.json",
        {
            "sha256": sha256(run_dir / "prepared.npy"),
            "cache_key": key,
        },
    )
    atomic_json(metadata, identity)
    volume.commit()
    return {
        "rows": len(rows),
        "cache_key": key,
        "reused": False,
        "seconds": time.monotonic() - started,
        "model_dir": str(model_dir),
        "manifest_sha256": manifest_sha,
    }


@app.function(
    image=image,
    volumes=VOLUMES,
    gpu="L4",
    cpu=4,
    memory=16384,
    timeout=2700,
    max_containers=1,
    retries=0,
    nonpreemptible=False,
)
def extract(run_id: str) -> dict:
    return _extract_features(run_id)


def _extract_features(run_id: str, *, require_h100: bool = False) -> dict:
    import json
    import time

    import numpy as np
    import torch

    from app.modules.voice_scam.benchmarking.ishiki.adapter import load_compact
    from app.modules.voice_scam.benchmarking.ishiki.pipeline import (
        MODEL_REVISION,
        atomic_json,
        sha256,
    )

    volume.reload()
    root, run_dir = paths(run_id)
    identity = json.loads((run_dir / "prepared.json").read_text())
    if (run_dir / "features.npz").exists() and (run_dir / "gpu_report.json").exists():
        report = json.loads((run_dir / "gpu_report.json").read_text())
        if report["cache_key"] != identity["cache_key"]:
            raise ValueError("Completed feature cache identity differs")
        if report["features_sha256"] != sha256(run_dir / "features.npz"):
            raise ValueError("Completed feature cache checksum differs")
        return report
    if not torch.cuda.is_available():
        raise RuntimeError("A CUDA GPU is required for this bounded stage")
    if require_h100 and "H100" not in torch.cuda.get_device_name(0):
        raise RuntimeError("This training stage requires an H100")
    torch.set_num_threads(4)
    torch.manual_seed(2026)
    torch.cuda.reset_peak_memory_stats()
    model = load_compact(root / "models" / MODEL_REVISION / "model.safetensors", "cuda")
    model.eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    versions = {name: parameter._version for name, parameter in model.named_parameters()}
    prepared = np.load(run_dir / "prepared.npy", mmap_mode="r", allow_pickle=False)
    integrity = json.loads((run_dir / "prepared_integrity.json").read_text())
    if integrity["sha256"] != sha256(run_dir / "prepared.npy"):
        raise ValueError("Prepared waveform cache checksum differs")
    rows = identity["rows"]
    n = len(rows)
    features = np.zeros((n, 14), dtype=np.float32)
    baseline = np.zeros(n, dtype=np.float32)
    latency = np.zeros(n, dtype=np.float64)
    offset = 0
    resume = run_dir / "features.partial.npz"
    if resume.exists():
        with np.load(resume, allow_pickle=False) as saved:
            if str(saved["cache_key"].item()) != identity["cache_key"]:
                raise ValueError("Partial feature cache identity differs")
            offset = int(saved["offset"].item())
            if not 0 <= offset <= n or saved["features"].shape != features.shape:
                raise ValueError("Invalid partial feature cache")
            features[:] = saved["features"]
            baseline[:] = saved["baseline"]
            latency[:] = saved["latency_ms"]
    batch_size = 32 if require_h100 else 4
    with torch.inference_mode():
        warm = torch.from_numpy(np.array(prepared[:2], copy=True)).to("cuda")
        first = model.features(warm).float()
        second = model.features(warm).float()
        if first.shape != (2, 14) or not torch.isfinite(first).all():
            raise ValueError("Invalid real Ishiki feature smoke")
        if not torch.allclose(first, second, rtol=1e-4, atol=1e-4):
            raise ValueError("Frozen encoder features are not deterministic")
        direct = model.baseline(first).float()
        cached = model.baseline(first.clone()).float()
        if not torch.equal(direct, cached) or not torch.isfinite(direct).all():
            raise ValueError("Original predictor feature-cache parity failed")
    # A real model output feeds a separate trainable head; no base parameter is optimized.
    head = torch.nn.Linear(14, 1).cuda()
    optimizer = torch.optim.SGD(head.parameters(), lr=0.01)
    before = head.weight.detach().clone()
    loss = torch.nn.functional.binary_cross_entropy_with_logits(
        head(first.clone()).squeeze(-1), torch.tensor([0.0, 1.0], device="cuda")
    )
    loss.backward()
    if not torch.isfinite(loss) or any(
        p.grad is None or not torch.isfinite(p.grad).all() for p in head.parameters()
    ):
        raise ValueError("Non-finite gradients in real-feature head smoke")
    optimizer.step()
    if torch.equal(before, head.weight) or any(
        parameter._version != versions[name] or parameter.grad is not None
        for name, parameter in model.named_parameters()
    ):
        raise ValueError("Head update/base freeze invariant failed")
    torch.cuda.synchronize()
    started = last_log = time.monotonic()
    initial_offset = offset
    while offset < n:
        end = min(offset + batch_size, n)
        batch = torch.from_numpy(np.array(prepared[offset:end], copy=True))
        transfer_started = time.perf_counter()
        batch = batch.pin_memory().to("cuda", non_blocking=True)
        torch.cuda.synchronize()
        transfer_seconds = time.perf_counter() - transfer_started
        torch.cuda.synchronize()
        forward_started = time.perf_counter()
        try:
            with torch.inference_mode():
                output = model.features(batch).float()
                scores = model.baseline(output).float()
            torch.cuda.synchronize()
        except torch.cuda.OutOfMemoryError:
            del batch
            torch.cuda.empty_cache()
            if batch_size == 1:
                raise
            batch_size = max(1, batch_size // 2)
            continue
        elapsed = time.perf_counter() - forward_started
        if not torch.isfinite(output).all() or not torch.isfinite(scores).all():
            raise ValueError("Non-finite Ishiki outputs; do not publish invalid scores")
        features[offset:end] = output.cpu().numpy()
        baseline[offset:end] = scores.cpu().numpy()
        latency[offset:end] = elapsed * 1000 / (end - offset)
        offset = end
        # Committing every two H100 batches stalls inference on remote storage.
        # Keep a bounded checkpoint interval without changing model arithmetic.
        if offset % 1024 == 0 or offset == n:
            temporary = run_dir / "features.partial.tmp.npz"
            np.savez(
                temporary,
                features=features,
                baseline=baseline,
                latency_ms=latency,
                cache_key=identity["cache_key"],
                offset=offset,
            )
            os.replace(temporary, resume)
            volume.commit()
        if time.monotonic() - last_log >= 60 or offset == n:
            speed = (offset - initial_offset) / (time.monotonic() - started)
            progress(
                run_dir,
                "FROZEN_FEATURE_EXTRACTION",
                samples_processed=offset,
                total_samples=n,
                samples_per_second=speed,
                eta_minutes=(n - offset) / max(speed, 1e-9) / 60,
                gpu_memory_gb=torch.cuda.max_memory_allocated() / 1024**3,
                cpu_to_gpu_seconds_last_batch=transfer_seconds,
                estimated_cost_usd=(time.monotonic() - started)
                / 3600
                * (4.29 if require_h100 else 1.10),
            )
            last_log = time.monotonic()
    temporary = run_dir / "features.tmp.npz"
    np.savez(
        temporary,
        features=features,
        baseline=baseline,
        latency_ms=latency,
        ids=np.array([row["id"] for row in rows]),
        conditions=np.array([row["condition"] for row in rows]),
    )
    os.replace(temporary, run_dir / "features.npz")
    report = {
        "status": "GPU_SMOKE_AND_EXTRACTION_VERIFIED",
        "cache_key": identity["cache_key"],
        "device": torch.cuda.get_device_name(),
        "torch": str(torch.__version__),
        "total_parameters": sum(p.numel() for p in model.parameters()),
        "frozen_parameters": sum(p.numel() for p in model.parameters()),
        "head_trainable_parameters": sum(p.numel() for p in head.parameters()),
        "batch_size": batch_size,
        "effective_batch_size": batch_size,
        "mixed_precision": "upstream adapter fp16 autocast",
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
        "feature_cache_parity": True,
        "encoder_unchanged": True,
        "finite_gradients": True,
        "head_parameter_updated": True,
        "smoke_loss": loss.item(),
        "seconds": time.monotonic() - started,
        "samples": n,
        "features_sha256": sha256(run_dir / "features.npz"),
        "latency_scope": "warm batched preprocessed forward; per-item batch amortized",
        "cpu_latency": "NOT_MEASURED",
    }
    atomic_json(run_dir / "gpu_report.json", report)
    volume.commit()
    return report


def prefetch_audio(entries, load_audio, workers=8):
    """Overlap bounded read/hash/decode work while preserving manifest row order."""
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor
    from itertools import islice

    if not 1 <= workers <= 8:
        raise ValueError("Invalid prefetch concurrency")
    iterator = iter(entries)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        pending = deque(executor.submit(load_audio, entry) for entry in islice(iterator, workers))
        while pending:
            result = pending.popleft().result()
            for entry in islice(iterator, 1):
                pending.append(executor.submit(load_audio, entry))
            yield result


def partition_entries(entries, index: int, parts: int):
    """Disjoint striding balances test/codec work even for split-sorted input."""
    if not 1 <= parts <= 3 or not 0 <= index < parts or len(entries) < parts:
        raise ValueError("Invalid extraction partition")
    return entries[index::parts]


@app.function(
    image=image,
    volumes=VOLUMES,
    cpu=2,
    memory=8192,
    timeout=600,
    max_containers=1,
    retries=0,
    nonpreemptible=True,
)
def fit(run_id: str) -> dict:
    from app.modules.voice_scam.benchmarking.ishiki.pipeline import MANIFEST_SHA
    from app.modules.voice_scam.benchmarking.ishiki.train import train_head
    from app.modules.voice_scam.benchmarking.training import load_cohort

    volume.reload()
    root, run_dir = paths(run_id)
    progress(run_dir, "PILOT_TRAINING")
    return train_head(run_dir, load_cohort(root, MANIFEST_SHA), MANIFEST_SHA, volume.commit)


@app.function(
    image=image,
    volumes=VOLUMES,
    cpu=1,
    memory=4096,
    timeout=180,
    max_containers=1,
    retries=0,
    nonpreemptible=True,
    single_use_containers=True,
)
def reload_checkpoint(run_id: str) -> dict:
    from app.modules.voice_scam.benchmarking.ishiki.train import verify_head

    volume.reload()
    _, run_dir = paths(run_id)
    return verify_head(run_dir)


@app.function(
    image=image,
    volumes=VOLUMES,
    gpu="H100",
    cpu=2,
    memory=8192,
    timeout=600,
    max_containers=1,
    retries=0,
)
def fit_h100(run_id: str, source_run_id: str = "pilot-v1") -> dict:
    """Reuse verified frozen features; perform the actual head updates on H100."""
    import json
    import shutil
    import subprocess
    import sys
    import time

    import torch

    from app.modules.voice_scam.benchmarking.ishiki.pipeline import (
        MANIFEST_SHA,
        atomic_json,
        sha256,
    )
    from app.modules.voice_scam.benchmarking.ishiki.train import train_head
    from app.modules.voice_scam.benchmarking.training import load_cohort

    volume.reload()
    _, source = paths(source_run_id)
    _, run_dir = paths(run_id)
    if source == run_dir:
        raise ValueError("H100 adaptation requires a separate run ID")
    controller = json.loads((source / "controller.json").read_text())
    if controller.get("status") != "COMPLETED_PILOT":
        raise ValueError("Source pilot must be completed before H100 adaptation")
    if not torch.cuda.is_available() or "H100" not in torch.cuda.get_device_name(0):
        raise RuntimeError("Requested H100 CUDA device is not available")
    run_dir.mkdir(parents=True, exist_ok=True)
    for name in ("dataset_manifest.jsonl", "dataset_info.json", "features.npz", "gpu_report.json"):
        target = run_dir / name
        if target.exists():
            if sha256(target) != sha256(source / name):
                raise ValueError("H100 source cache differs from the existing run")
        else:
            shutil.copyfile(source / name, target)
    progress(run_dir, "H100_HEAD_TRAINING", gpu=torch.cuda.get_device_name(0))
    started = time.monotonic()
    result = train_head(
        run_dir,
        load_cohort(run_dir, MANIFEST_SHA),
        MANIFEST_SHA,
        volume.commit,
        epochs=3,
        device="cuda",
        early_stopping_patience=1,
    )
    # A fresh interpreter must replay the exported CPU probe, independent of CUDA state.
    command = (
        "import json; from pathlib import Path; "
        "from app.modules.voice_scam.benchmarking.ishiki.train import verify_head; "
        "print(json.dumps(verify_head(Path(__import__('sys').argv[1]))))"
    )
    checked = subprocess.run(
        [sys.executable, "-B", "-c", command, str(run_dir)],
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    reloaded = json.loads(checked.stdout)
    if reloaded.get("checkpoint_sha256") != result["checkpoint_sha256"]:
        raise ValueError("Fresh H100 artifact reload checksum differs")
    report = {
        "status": "COMPLETED_PILOT_H100",
        "source_run_id": source_run_id,
        "run_id": run_id,
        "training_gpu": torch.cuda.get_device_name(0),
        "cuda": torch.version.cuda,
        "bf16_supported": torch.cuda.is_bf16_supported(),
        "training_precision": "FP32; 15-parameter head",
        "feature_extraction_gpu": "NVIDIA L4 (reused, no duplicate extraction)",
        "elapsed_seconds": time.monotonic() - started,
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
        "training": result,
        "fresh_process_reload": reloaded,
    }
    atomic_json(run_dir / "h100_report.json", report)
    progress(run_dir, "FINISHED", status="COMPLETED_PILOT_H100")
    volume.commit()
    return report


@app.function(
    image=image,
    volumes=VOLUMES,
    cpu=0.25,
    memory=1024,
    timeout=18000,
    max_containers=1,
    retries=0,
    nonpreemptible=True,
)
def orchestrate(run_id: str, spent_usd: float, deadline: str = "2026-12-13T05:30:00+07:00") -> dict:
    paths(run_id)
    call_id = modal.current_function_call_id()
    if not locks.put(run_id, call_id, skip_if_exists=True):
        raise ValueError("Run already has a controller; inspect stored call before resuming")
    try:
        return _orchestrate_body(run_id, spent_usd, deadline, call_id)
    finally:
        locks.pop(run_id)


def _orchestrate_body(run_id: str, spent_usd: float, deadline: str, call_id: str) -> dict:
    import datetime
    import json
    import time
    import traceback

    from app.modules.voice_scam.benchmarking.ishiki.pipeline import (
        MANIFEST_SHA,
        adapter_preprocessing,
        atomic_json,
        full_decision,
        gate,
    )

    root, run_dir = paths(run_id)
    volume.reload()
    run_dir.mkdir(parents=True, exist_ok=True)
    deadline_unix = datetime.datetime.fromisoformat(deadline).timestamp()
    state_path = run_dir / "controller.json"
    state = (
        json.loads(state_path.read_text())
        if state_path.exists()
        else {
            "run_id": run_id,
            "calls": {},
            "results": {},
            "attempts": {},
            "manifest_sha256": MANIFEST_SHA,
            "controller_call_id": call_id,
            "remote_orchestration": True,
            "spent_before_job_usd": spent_usd,
            "maximum_additional_compute_reservation_usd": 10,
            "full_status": "BLOCKED_PROVISIONAL_FULL_DATA",
        }
    )
    if state.get("manifest_sha256") != MANIFEST_SHA:
        raise ValueError("Controller manifest identity differs; preserve the existing run")
    prepared_path = run_dir / "prepared.json"
    if prepared_path.exists():
        prepared_identity = json.loads(prepared_path.read_text())
        current = adapter_preprocessing(__import__("pathlib").Path(__file__).parent)
        if prepared_identity.get("preprocessing") != current:
            raise ValueError("Controller resume adapter differs from prepared feature cache")
    atomic_json(
        run_dir / "controller_config.json",
        {
            "manifest_sha256": MANIFEST_SHA,
            "run_id": run_id,
            "spent_before_job_usd": spent_usd,
            "maximum_additional_reservation_usd": 10,
            "deadline": deadline,
            "max_attempts_each_stage": 3,
            "gpu": "L4",
            "gpu_timeout_seconds": 2700,
            "gpu_max_containers": 1,
            "cpu_prepare_timeout_seconds": 1800,
            "head_epochs": 2,
            "full_training": "BLOCKED until a distinct validated full protocol is implemented",
        },
    )

    def persist():
        atomic_json(state_path, state)
        volume.commit()

    def stage(name, function, timeout):
        if name in state["results"]:
            return state["results"][name]
        progress(run_dir, name, controller_call_id=call_id)
        while name in state["calls"] or state["attempts"].get(name, 0) < 3:
            if name not in state["calls"]:
                decision = gate(time.time(), deadline_unix, timeout + 600, spent_usd, 10)
                if decision != "READY":
                    raise RuntimeError(decision)
                state["attempts"][name] = state["attempts"].get(name, 0) + 1
                # Persist intent: ambiguous submission must be reconciled before retrying.
                state["calls"][name] = "SUBMITTING"
                persist()
                child = function.spawn(run_id)
                state["calls"][name] = child.object_id
                persist()
            elif state["calls"][name] == "SUBMITTING":
                raise ValueError("Ambiguous previous spawn; reconcile Modal calls manually")
            else:
                child = modal.FunctionCall.from_id(state["calls"][name])
            try:
                for read_attempt in range(3):
                    try:
                        result = child.get(timeout=max(1, deadline_unix - time.time() - 300))
                        break
                    except (ConnectionError, modal.exception.ConnectionError):
                        # A failed read does not prove the worker stopped. Re-read this
                        # call; timeout from any read still reaches the handlers below.
                        if read_attempt == 2:
                            raise
                volume.reload()
                state["results"][name] = result
                persist()
                return result
            except modal.exception.FunctionTimeoutError as exc:
                state.setdefault("transient_errors", []).append({"stage": name, "error": str(exc)})
                del state["calls"][name]
                persist()
                if gate(time.time(), deadline_unix, timeout + 600, spent_usd, 10) != "READY":
                    raise RuntimeError("STOPPED_DEADLINE") from exc
            except modal.exception.TimeoutError as exc:
                child.cancel(terminate_containers=True)
                raise RuntimeError("STOPPED_DEADLINE") from exc
        raise RuntimeError("Transient retry limit exhausted")

    try:
        persist()
        stage("PREPARE_DATA", prepare, 1800)
        stage("SMOKE_AND_FROZEN_FEATURES", extract, 2700)
        trained = stage("PILOT_TRAINING_AND_BENCHMARK", fit, 600)
        reloaded = stage("CHECKPOINT_RELOAD_NEW_PROCESS", reload_checkpoint, 180)
        if reloaded["status"] != "PASS" or (
            reloaded["checkpoint_sha256"] != trained["checkpoint_sha256"]
        ):
            raise ValueError("Independent checkpoint reload did not match trained artifact")
        # Candidate FULL metadata is deliberately insufficient. No final test is used here.
        decision = full_decision(
            full_verified=False,
            pilot_completed=True,
            reloaded=True,
            finite=True,
            coverage=float(trained["coverage_complete"]),
            baseline_auc=trained["baseline_validation"]["roc_auc"],
            validation_auc=trained["head_validation"]["roc_auc"],
            resources_ready=False,
        )
        atomic_json(run_dir / "full_decision.json", decision)
        state["status"] = "COMPLETED_PILOT"
        state["full_decision"] = decision
        progress(
            run_dir,
            "FINISHED",
            status="COMPLETED_PILOT",
            controller_call_id=call_id,
            full_status="BLOCKED_PROVISIONAL_FULL_DATA",
        )
        persist()
        return state
    except Exception as exc:
        status = str(exc) if str(exc) in {"STOPPED_BUDGET", "STOPPED_DEADLINE"} else "FAILED"
        state["status"] = status
        state["error_type"] = type(exc).__name__
        state["traceback"] = traceback.format_exc()
        persist()
        progress(run_dir, "STOPPED", status=status, error_type=type(exc).__name__)
        raise
