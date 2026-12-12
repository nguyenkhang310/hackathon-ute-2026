"""Private Modal pipeline for the Tamarillo adapter (owner: Trung Khang). Run from the repo root.

    $env:VSASV_VOLUME_NAME = 'tk-vsasv'; $env:VSASV_HF_SECRET = 'huggingface-secret'
    $env:VSASV_PROTOCOL_DIR = 'D:\\hackathon\\docs-nghia\\voice-data\\protocol'
    modal run -d backend/app/modules/voice_scam/benchmarking/tamarillo/modal_app.py \
        --action pipeline --manifest-sha <pilot-sha> --run-id <id>

The remote CPU ``controller`` runs PREFLIGHT -> PREPARE DATA (CPU) -> SMOKE (GPU) -> PILOT
(GPU: baseline, cached-feature head training, validation, calibration, development benchmark)
-> AUTO DECISION -> EXPORT (CPU, fresh process reload) -> FINISHED. With ``--detach`` the app
keeps running when the local process exits. Progress: /tamarillo/pipeline/<run>/progress.json.
Function timeouts bound spend; every stage resumes from committed Volume state.
"""

import os

import modal  # type: ignore[import-not-found]

VOLUME_NAME = os.environ.get("VSASV_VOLUME_NAME", "tk-vsasv")
HF_SECRET = os.environ.get("VSASV_HF_SECRET", "huggingface-secret")
PROTOCOL_DIR = os.environ.get("VSASV_PROTOCOL_DIR")
# Modal list prices (modal billing rates, 12/12/2026) used only for estimates and budget guards.
RATES = {"H100": 4.29, "CPU_CORE": 0.0473, "MEMORY_GIB": 0.008}
GPU_STAGE_RATE = RATES["H100"] + 8 * RATES["CPU_CORE"] + 32 * RATES["MEMORY_GIB"]
CPU_STAGE_RATE = 4 * RATES["CPU_CORE"] + 16 * RATES["MEMORY_GIB"]
BUDGET_TOTAL = 30.0
BUDGET_RESERVE = 5.0
TIMEOUTS = {"prepare": 9000, "smoke": 1800, "pilot": 7200, "export": 1800}
app = modal.App("tk-tamarillo")
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)
image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg")
    .pip_install("torch==2.11.0+cu128", index_url="https://download.pytorch.org/whl/cu128")
    .pip_install(
        "numpy==2.5.5",
        "safetensors==0.5.3",
        "transformers==4.51.3",
        "huggingface_hub==0.36.0",
        "scipy==1.16.3",
        "httpx==0.29.0",
        "python-dotenv==1.2.4",
        "pyarrow==26.0.1",
    )
    .env({"PYTHONPATH": "/root/backend", "PYTHONDONTWRITEBYTECODE": "1"})
    .add_local_dir(
        "backend/app/modules/voice_scam/benchmarking",
        remote_path="/root/backend/app/modules/voice_scam/benchmarking",
        ignore=["**/__pycache__/**", "**/*.pyc"],
    )
    .add_local_file(
        "backend/app/modules/voice_scam/assets.py",
        remote_path="/root/backend/app/modules/voice_scam/assets.py",
    )
    .add_local_file(  # imported by the shared evaluate.py (stdlib only)
        "backend/app/modules/voice_scam/summary.py",
        remote_path="/root/backend/app/modules/voice_scam/summary.py",
    )
    .add_local_file(
        "backend/app/modules/voice_scam/model_manifest.json",
        remote_path="/root/backend/app/modules/voice_scam/model_manifest.json",
    )
)
if PROTOCOL_DIR:
    # Only the two protocol files; never the repository or .env.
    for _name in ("dataset_manifest.jsonl", "dataset_info.json"):
        image = image.add_local_file(
            os.path.join(PROTOCOL_DIR, _name), remote_path=f"/protocol/{_name}"
        )
SHARED = {"image": image, "volumes": {"/data": volume}}
SECRETS = [modal.Secret.from_name(HF_SECRET)]
GPU_OPTIONS = {
    **SHARED,
    "gpu": "H100",
    "cpu": 8,
    "memory": 32768,
    "secrets": SECRETS,
    "max_containers": 1,
}
MODEL_ID_BASE = "tamarillo-voice-deepfake-guard-base"
MODEL_ID_TUNED = "tamarillo-voice-deepfake-guard-base-vsasv-head"
DATA_ROOT = "/data/vsasv-shared-v1"


def _atomic_json(path, value) -> None:  # noqa: ANN001
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


class Progress:
    """Standard team progress record; one writer at a time, throttled Volume commits."""

    def __init__(self, run_id: str, stage: str, interval: float = 60.0):
        import time
        from pathlib import Path

        self.path = Path(f"/data/tamarillo/pipeline/{run_id}/progress.json")
        self.interval = interval
        self.last = 0.0
        self.started = time.time()
        self.record = {
            "model": MODEL_ID_BASE,
            "run_id": run_id,
            "stage": stage,
            "status": "RUNNING",
            "epoch": None,
            "global_step": 0,
            "samples_processed": 0,
            "total_samples": 0,
            "loss": None,
            "samples_per_second": None,
            "gpu_memory_gb": None,
            "eta_minutes": None,
            "estimated_cost_usd": None,
        }
        if self.path.exists():
            import json

            previous = json.loads(self.path.read_text(encoding="utf-8"))
            self.record.update(
                {k: previous[k] for k in ("estimated_cost_usd", "history") if k in previous}
            )
        self.record["stage"] = stage

    def update(self, force: bool = False, **fields) -> None:  # noqa: ANN003
        import time

        self.record.update(fields)
        now = time.time()
        if force or now - self.last >= self.interval:
            try:
                import torch  # type: ignore[import-not-found]

                if torch.cuda.is_available():
                    self.record["gpu_memory_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 2)
            except ImportError:
                pass
            self.record["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            _atomic_json(self.path, self.record)
            volume.commit()
            self.last = now


def fetch_model() -> tuple[str, str]:
    """Download only the pinned PyTorch files once; verify the checkpoint against Hub LFS SHA."""
    import hashlib
    import json
    from pathlib import Path

    from huggingface_hub import HfApi, hf_hub_download  # type: ignore[import-not-found]

    from app.modules.voice_scam.benchmarking.tamarillo.adapter import (
        MODEL_FILES,
        MODEL_ID,
        MODEL_REVISION,
    )

    root = Path(f"/data/tamarillo/model-{MODEL_REVISION}")
    receipt = root / "receipt.json"
    if receipt.exists():
        return str(root), json.loads(receipt.read_text())["model_safetensors_sha256"]
    info = HfApi().model_info(MODEL_ID, revision=MODEL_REVISION, files_metadata=True)
    if info.sha != MODEL_REVISION:
        raise ValueError("Hub returned a different revision")
    expected = {s.rfilename: s.lfs.sha256 for s in info.siblings or [] if s.lfs}
    for name in MODEL_FILES:
        hf_hub_download(MODEL_ID, name, revision=MODEL_REVISION, local_dir=str(root))
    with (root / "model.safetensors").open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected.get("model.safetensors"):
        raise ValueError("model.safetensors SHA-256 differs from Hub LFS metadata")
    receipt.write_text(
        json.dumps(
            {"model": MODEL_ID, "revision": MODEL_REVISION, "model_safetensors_sha256": digest}
        )
    )
    volume.commit()
    return str(root), digest


def _audio(dataset, index):  # noqa: ANN001, ANN202
    import numpy as np  # type: ignore[import-not-found]

    from app.modules.voice_scam.benchmarking.tamarillo.adapter import to_16k

    sample = dataset[index]
    return sample, to_16k(np.asarray(sample.samples, dtype=np.float32), sample.sample_rate)


def _peaks() -> dict:
    import resource

    import torch  # type: ignore[import-not-found]

    return {
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        "peak_vram_bytes": int(torch.cuda.max_memory_allocated()),
    }


def _gpu_facts(encoder) -> dict:  # noqa: ANN001
    import torch

    params = list(encoder.model.parameters())
    return {
        "cuda_available": torch.cuda.is_available(),
        "device": torch.cuda.get_device_name(),
        "bf16_supported": torch.cuda.is_bf16_supported(),
        "model_device": str(next(encoder.model.parameters()).device),
        "encoder_eval_mode": not encoder.model.training,
        "total_parameters": sum(p.numel() for p in params),
        "encoder_trainable_parameters": sum(p.numel() for p in params if p.requires_grad),
        "frozen_parameters": sum(p.numel() for p in params if not p.requires_grad),
        "torch": str(torch.__version__),
    }


@app.function(cpu=4, memory=16384, timeout=TIMEOUTS["prepare"], secrets=SECRETS, **SHARED)
def prepare_data(manifest_sha: str) -> dict:
    """CPU: replicate the owner's VERIFIED pilot WAVs (resumable), then check every file."""
    import collections
    import hashlib
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    import httpx  # type: ignore[import-not-found]

    from app.modules.voice_scam.benchmarking.training import AudioDataset, load_cohort

    volume.reload()
    root = Path(DATA_ROOT)
    protocol = Path("/protocol")
    try:
        entries = load_cohort(root, manifest_sha)
        source = "existing Volume cohort"
    except (FileNotFoundError, ValueError):
        manifest = protocol / "dataset_manifest.jsonl"
        if not manifest.exists():
            return {"status": "BLOCKED_DATA", "reason": "protocol files not mounted"}
        with manifest.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != manifest_sha:
                return {"status": "BLOCKED_DATA", "reason": "protocol SHA-256 mismatch"}
        from app.modules.voice_scam.benchmarking.shared_data import prepare_pilot
        from app.modules.voice_scam.benchmarking.vsasv import credential, snapshot

        token = credential()
        if not token:
            return {"status": "BLOCKED_DATA", "reason": "AUTH_REQUIRED"}
        root.mkdir(parents=True, exist_ok=True)
        with httpx.Client(
            headers={"Authorization": f"Bearer {token}"}, timeout=60, follow_redirects=True
        ) as client:
            metadata, payload = snapshot(client)
            if payload is None:
                return {"status": metadata.get("status", "BLOCKED_DATA"), "source": metadata}
            result = prepare_pilot(
                client, metadata, root, volume.commit, replicate=True, protocol_root=protocol
            )
        volume.commit()
        if result.get("status") != "VERIFIED":
            safe = {k: result.get(k) for k in ("status", "missing", "missing_sample_ids")}
            return {"status": "BLOCKED_DATA", "reason": "replication incomplete", **safe}
        entries = load_cohort(root, manifest_sha)
        source = "replicated from owner protocol"

    def check(item: tuple[str, int]) -> tuple[str, int]:
        split, index = item
        sample = datasets[split][index]  # reads bytes and verifies the manifest SHA-256
        return split, len(sample.samples)

    datasets = {
        s: AudioDataset(root, entries, s) for s in ("train", "validation", "calibration", "test")
    }
    jobs = [(s, i) for s, d in datasets.items() for i in range(len(d))]
    with ThreadPoolExecutor(max_workers=8) as pool:
        verified = collections.Counter(split for split, _ in pool.map(check, jobs))
    speakers = collections.defaultdict(set)
    for entry in entries:
        speakers[entry.speaker_id].add(entry.split)
    counts = collections.Counter(f"{e.split}/{e.label}/{e.attack_type}" for e in entries)
    return {
        "status": "VERIFIED",
        "source": source,
        "manifest_sha256": manifest_sha,
        "samples": len(entries),
        "audio_verified": dict(verified),
        "speaker_leakage": sum(len(s) > 1 for s in speakers.values()),
        "duplicate_ids": len(entries) - len({e.id for e in entries}),
        "duplicate_audio_sha": len(entries) - len({e.sha256 for e in entries}),
        "counts": dict(sorted(counts.items())),
        "dataset_revision": entries[0].revision,
    }


@app.function(timeout=TIMEOUTS["smoke"], **GPU_OPTIONS)
def smoke(manifest_sha: str = "", samples: int = 256) -> dict:
    """Engineering smoke: synthetic audio without a manifest, real cohort samples with one."""
    import hashlib
    import statistics
    import time
    from pathlib import Path
    from uuid import uuid4

    import numpy as np
    import torch

    from app.modules.voice_scam.benchmarking.tamarillo.adapter import (
        ADAPTER_REVISION,
        MODEL_REVISION,
        PREPROCESSING,
        WINDOW,
        TamarilloEncoder,
        build_head,
        check_head_parity,
        head_state_from_model,
        margin,
        window_plan,
    )
    from app.modules.voice_scam.benchmarking.training import (
        AudioDataset,
        load_artifact,
        load_cohort,
        save_artifact,
        seed_training,
    )

    seed_training(2026)
    started = time.perf_counter()
    model_dir, model_sha = fetch_model()
    device = torch.device("cuda")
    torch.cuda.reset_peak_memory_stats()
    encoder = TamarilloEncoder(model_dir, device)
    load_seconds = time.perf_counter() - started
    rng = np.random.default_rng(2026)
    if manifest_sha:
        volume.reload()
        root = Path(DATA_ROOT)
        entries = load_cohort(root, manifest_sha)
        train = AudioDataset(root, entries, "train")
        chosen = rng.choice(len(train), size=min(samples, len(train)), replace=False)
        clips = [_audio(train, int(i)) for i in chosen]
        audio = [clip for _, clip in clips]
        labels = [sample.entry.target for sample, _ in clips]
        source = "VSASV pilot train"
    else:
        manifest_sha = hashlib.sha256(b"tamarillo-synthetic-env-smoke").hexdigest()
        t = np.arange(16000 * 6) / 16000
        audio = [
            (0.1 * np.sin(2 * np.pi * (120 + 40 * k) * t[: 16000 * (2 + k % 5)])).astype(np.float32)
            + rng.normal(0, 0.01, 16000 * (2 + k % 5)).astype(np.float32)
            for k in range(16)
        ]
        labels = [k % 2 for k in range(16)]
        source = "synthetic sine+noise (no dataset)"
    if set(labels) != {0, 1}:
        raise ValueError("Smoke batch needs both classes")
    # 1. Head re-implementation equals the Transformers forward pass (FP32, single window).
    pretrained = head_state_from_model(encoder.model)
    head = build_head().to(device)
    head.load_state_dict(pretrained, strict=True)
    parity = max(check_head_parity(encoder, head, clip) for clip in audio[:4])
    if parity > 1e-3:
        raise ValueError(f"Head parity failed: {parity}")
    # 2. Clip feature path equals the weighted mean of per-window margins (BF16 tolerance).
    long_clip = np.concatenate(audio[:3])
    plan = window_plan(len(long_clip))
    with torch.no_grad():
        per_window = sum(
            weight * float(margin(head(encoder.pooled([long_clip[s:e]])))[0])
            for s, e, weight in plan
        )
        pooled_clip = float(margin(head(encoder.clip_feature(long_clip)[None]))[0])
    window_gap = abs(per_window - pooled_clip)
    if window_gap > 0.02 * max(1.0, abs(pooled_clip)):
        raise ValueError(f"Window aggregation mismatch: {window_gap}")
    # 3. Forward/backward/optimizer on the head; encoder must stay frozen and unchanged.
    digest_before = encoder.encoder_digest()
    crops = []
    for clip in audio:
        start = int(rng.integers(0, max(1, len(clip) - WINDOW + 1)))
        crops.append(clip[start : start + WINDOW])
    features = []
    for length in sorted({len(c) for c in crops}):
        group = [c for c in crops if len(c) == length]
        for first in range(0, len(group), 32):
            features.append(encoder.pooled(group[first : first + 32]))
    order = [
        i
        for length in sorted({len(c) for c in crops})
        for i, c in enumerate(crops)
        if len(c) == length
    ]
    batch = torch.cat(features)
    target = torch.tensor([1 - labels[i] for i in order], device=device)  # spoof -> class 0
    optimizer = torch.optim.AdamW(head.parameters(), lr=3e-4)
    before = {k: v.detach().clone() for k, v in head.state_dict().items()}
    loss = torch.nn.functional.cross_entropy(head(batch), target)
    loss.backward()
    grads_finite = all(torch.isfinite(p.grad).all().item() for p in head.parameters())
    encoder_grads = [p.grad for p in encoder.model.wav2vec2.parameters() if p.grad is not None]
    optimizer.step()
    changed = any(not torch.equal(before[k], v) for k, v in head.state_dict().items())
    if not torch.isfinite(loss) or not grads_finite or encoder_grads or not changed:
        raise ValueError("Head update failed or encoder received gradients")
    if encoder.encoder_digest() != digest_before:
        raise ValueError("Frozen encoder parameters changed")
    # 4. Artifact save and strict reload give identical scores.
    run = Path("/data/tamarillo/smoke") / uuid4().hex
    info = save_artifact(
        run,
        {k: v for k, v in head.state_dict().items()},
        {
            "model_id": MODEL_ID_TUNED,
            "model_revision": MODEL_REVISION,
            "adapter_revision": ADAPTER_REVISION,
            "preprocessing": PREPROCESSING,
            "manifest_sha256": manifest_sha,
            "base_model_safetensors_sha256": model_sha,
            "purpose": "SMOKE_ONLY",
        },
    )
    restored = build_head().to(device)
    restored.load_state_dict(load_artifact(run, info["checkpoint_sha256"]), strict=True)
    with torch.no_grad():
        reload_equal = torch.equal(head(batch), restored(batch))
    if not reload_equal:
        raise ValueError("Reloaded head differs")
    # 5. Warm end-to-end latency, one clip at a time; encoder throughput on 64 x 4 s windows.
    latencies = []
    for clip in audio[:20] * (2 if len(audio) < 20 else 1):
        torch.cuda.synchronize()
        tick = time.perf_counter()
        with torch.no_grad():
            float(margin(head(encoder.clip_feature(clip)[None]))[0])
        torch.cuda.synchronize()
        latencies.append((time.perf_counter() - tick) * 1000)
    latencies = latencies[3:]
    full = [np.resize(clip, WINDOW).astype(np.float32) for clip in (audio * 64)[:64]]
    encoder.pooled(full)  # warm-up
    torch.cuda.synchronize()
    tick = time.perf_counter()
    for _ in range(3):
        encoder.pooled(full)
    torch.cuda.synchronize()
    windows, seconds = 192, time.perf_counter() - tick
    volume.commit()
    return {
        "status": "ENGINEERING_SMOKE_PASSED",
        "source": source,
        "samples": len(audio),
        "manifest_sha256": manifest_sha,
        "model_revision": MODEL_REVISION,
        "model_safetensors_sha256": model_sha,
        **_gpu_facts(encoder),
        "head_parity_max_abs_logit": parity,
        "window_aggregation_gap": window_gap,
        "loss": loss.item(),
        "frozen_encoder_unchanged": True,
        "trainable_parameters": sum(p.numel() for p in head.parameters()),
        "artifact": str(run.relative_to("/data")),
        "checkpoint_sha256": info["checkpoint_sha256"],
        "model_load_seconds": round(load_seconds, 2),
        "encoder_windows_per_second_bs64": round(windows / seconds, 1) if seconds else None,
        "latency_ms_p50_bs1": round(statistics.median(latencies), 2),
        **_peaks(),
    }


@app.function(timeout=TIMEOUTS["pilot"], **GPU_OPTIONS)
def pilot(manifest_sha: str, run_id: str, views: int = 3, noise_probability: float = 0.5) -> dict:
    """GPU: cache frozen features, train the head, score baseline + tuned with the protocol."""
    import hashlib
    import json
    import statistics
    import time
    from pathlib import Path

    import numpy as np
    import torch
    from torch.utils.data import DataLoader  # type: ignore[import-not-found]

    from app.modules.voice_scam.benchmarking.evaluate import transform
    from app.modules.voice_scam.benchmarking.score_manifest import CONDITIONS, evaluate
    from app.modules.voice_scam.benchmarking.tamarillo.adapter import (
        ADAPTER_REVISION,
        MODEL_REVISION,
        PREPROCESSING,
        WINDOW,
        TamarilloEncoder,
        build_head,
        head_state_from_model,
        margin,
    )
    from app.modules.voice_scam.benchmarking.tamarillo.data import ClipSource, keep
    from app.modules.voice_scam.benchmarking.tamarillo.train import (
        HeadConfig,
        train_head,
        validation_metrics,
    )
    from app.modules.voice_scam.benchmarking.training import (
        AudioDataset,
        load_artifact,
        load_cohort,
        save_artifact,
        seed_training,
    )

    volume.reload()
    progress = Progress(run_id, "PILOT_PREFLIGHT")
    out = Path("/data/tamarillo/runs") / run_id
    out.mkdir(parents=True, exist_ok=True)
    clock: dict[str, float] = {}
    profile: dict[str, dict[str, float]] = {}
    started_all = time.perf_counter()
    root = Path(DATA_ROOT)
    entries = load_cohort(root, manifest_sha)  # VERIFIED pilot + manifest hash check
    seed_training(2026)
    model_dir, model_sha = fetch_model()
    device = torch.device("cuda")
    torch.cuda.reset_peak_memory_stats()
    encoder = TamarilloEncoder(model_dir, device)
    facts = _gpu_facts(encoder)
    if not facts["cuda_available"] or facts["encoder_trainable_parameters"]:
        raise ValueError("GPU missing or encoder not frozen")
    digest_before = encoder.encoder_digest()

    def cost() -> float:
        return round((time.perf_counter() - started_all) / 3600 * GPU_STAGE_RATE, 3)

    def cache(split: str, train: bool) -> tuple:
        key_source = json.dumps(
            {
                "model": model_sha,
                "preprocessing": PREPROCESSING,
                "adapter": ADAPTER_REVISION,
                "manifest": manifest_sha,
                "split": split,
                "train": train,
                "views": views if train else 0,
                "noise": noise_probability if train else 0,
                "seed": 2026,
            },
            sort_keys=True,
        )
        key = hashlib.sha256(key_source.encode()).hexdigest()[:20]
        path = Path(f"/data/tamarillo/features/{key}.pt")
        source = ClipSource(
            root, entries, split, train=train, views=views, noise_probability=noise_probability
        )
        ids = [entry.id for entry in source.entries]
        if path.exists():
            saved = torch.load(path, weights_only=True)
            if saved["ids"] != ids or saved["key"] != key_source:
                raise ValueError("Feature cache key mismatch")
            return saved["x"], saved["y"]
        stage = f"CACHE_{split.upper()}"
        loader = DataLoader(
            source,
            batch_size=16,
            num_workers=6,
            collate_fn=keep,
            prefetch_factor=4,
            persistent_workers=False,
        )
        rows: list = [None] * len(source)
        labels: list = [None] * len(source)
        timings: dict[str, float] = {}
        cpu: dict[str, float] = {}
        tick = time.perf_counter()
        warm_tick, warm_done, done = None, 0, 0
        for batch_number, items in enumerate(loader):
            for item in items:
                for name, value in item["seconds"].items():
                    cpu[name] = cpu.get(name, 0.0) + value
            features = encoder.encode_items(items, train=train, timings=timings)
            for item, feature in zip(items, features, strict=True):
                rows[item["index"]] = feature.half().cpu()
                labels[item["index"]] = item["target"]
            done += len(items)
            if batch_number == 1:
                warm_tick, warm_done = time.perf_counter(), done
            rate = (done - warm_done) / (time.perf_counter() - warm_tick) if warm_tick else None
            progress.update(
                stage=stage,
                samples_processed=done,
                total_samples=len(source),
                samples_per_second=round(rate, 1) if rate else None,
                eta_minutes=round((len(source) - done) / rate / 60, 1) if rate else None,
                estimated_cost_usd=cost(),
            )
        x, y = torch.stack(rows), torch.tensor(labels)
        temporary = path.with_suffix(".tmp")
        path.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"x": x, "y": y, "ids": ids, "key": key_source}, temporary)
        temporary.replace(path)
        volume.commit()
        elapsed = time.perf_counter() - tick
        clock[f"cache_{split}"] = elapsed
        profile[split] = {
            "wall_seconds": round(elapsed, 1),
            "clips_per_second_after_warmup": round(rate, 1) if rate else None,
            "cpu_worker_seconds_total": {k: round(v, 1) for k, v in cpu.items()},
            "gpu_main_seconds": {k: round(v, 1) for k, v in timings.items()},
        }
        return x, y

    train_x, train_y = cache("train", True)
    val_x, val_y = cache("validation", False)
    if encoder.encoder_digest() != digest_before:
        raise ValueError("Frozen encoder parameters changed")
    pretrained = head_state_from_model(encoder.model)
    baseline_head = build_head().to(device)
    baseline_head.load_state_dict(pretrained, strict=True)
    baseline_head.eval()
    # Feature parity: cached (batched) validation features vs direct bs=1 forward.
    validation = AudioDataset(root, entries, "validation")
    gaps = []
    with torch.no_grad():
        for index in range(16):
            _, clip = _audio(validation, index)
            direct = float(margin(baseline_head(encoder.clip_feature(clip)[None]))[0])
            cached = float(margin(baseline_head(val_x[index : index + 1].float().to(device)))[0])
            gaps.append(abs(direct - cached) / max(1.0, abs(direct)))
    if max(gaps) > 0.02:
        raise ValueError(f"Cached feature parity failed: {max(gaps)}")
    config = HeadConfig()
    meta = {
        "model_revision": MODEL_REVISION,
        "model_safetensors_sha256": model_sha,
        "manifest_sha256": manifest_sha,
        "adapter_revision": ADAPTER_REVISION,
        "views": views,
        "noise_probability": noise_probability,
    }
    train_tick = time.perf_counter()

    def on_step(info: dict) -> None:
        elapsed = time.perf_counter() - train_tick
        done = info.get("samples_processed")
        total = info.get("total_samples")
        fields = dict(info)
        if done and total and elapsed > 0:
            fields["samples_per_second"] = round(done / elapsed, 1)
            fields["eta_minutes"] = round((total - done) / (done / elapsed) / 60, 2)
        progress.update(
            stage="TRAIN_HEAD",
            estimated_cost_usd=cost(),
            force="eer" in info,
            **fields,
        )

    result = train_head(
        pretrained,
        train_x,
        train_y,
        val_x,
        val_y.tolist(),
        config,
        out / "head",
        device,
        meta=meta,
        commit=volume.commit,
        on_step=on_step,
    )
    clock["train"] = time.perf_counter() - train_tick
    artifact = out / "artifact"
    if artifact.exists():
        info = json.loads((artifact / "artifact.json").read_text())
    else:
        info = save_artifact(
            artifact,
            result["head"],
            {
                **meta,
                "model_id": MODEL_ID_TUNED,
                "preprocessing": PREPROCESSING,
                "base_model_id": "Tamarillo/voice-deepfake-guard-base",
                "trainable": "layer_weights, projector, classifier (encoder frozen)",
                "head_config": config.__dict__,
                "best_step": result["best_step"],
                "validation": result["best_validation"],
                "purpose": "PILOT_NOT_PRODUCTION_VALIDATION",
            },
        )
        volume.commit()
    tuned_head = build_head().to(device)
    tuned_head.load_state_dict(load_artifact(artifact, info["checkpoint_sha256"]), strict=True)
    tuned_head.eval()
    reloaded = validation_metrics(tuned_head, val_x, val_y.tolist())
    if abs(reloaded["eer"] - result["best_validation"]["eer"]) > 1e-9:
        raise ValueError("Reloaded checkpoint does not reproduce best validation EER")
    heads = {"baseline": baseline_head, "tuned": tuned_head}
    scores_done = all((out / f"scores-{n}.jsonl").exists() for n in heads)
    failures: list[str] = []
    latencies: list[float] = []
    if not scores_done:
        with torch.no_grad():
            for _ in range(3):  # warm-up so latency excludes load / CUDA init
                baseline_head(encoder.clip_feature(np.zeros(WINDOW, dtype=np.float32))[None])
        tick = time.perf_counter()
        rows: dict[str, list[dict]] = {"baseline": [], "tuned": []}
        plan = [("calibration", ("raw",)), ("test", CONDITIONS)]
        total = sum(len(AudioDataset(root, entries, s)) * len(c) for s, c in plan)
        done = 0
        for split, conditions in plan:
            dataset = AudioDataset(root, entries, split)
            for index in range(len(dataset)):
                for condition in conditions:
                    started = time.perf_counter()
                    sample, clip = _audio(dataset, index)
                    decode = time.perf_counter() - started
                    try:
                        clip = transform(clip, condition)  # stress fixture, excluded from latency
                        torch.cuda.synchronize()
                        started = time.perf_counter()
                        with torch.no_grad():
                            feature = encoder.clip_feature(clip)[None]
                        torch.cuda.synchronize()
                        shared = decode + time.perf_counter() - started
                        for name, head in heads.items():
                            started = time.perf_counter()
                            with torch.no_grad():
                                score = float(margin(head(feature))[0])
                            latency = (shared + time.perf_counter() - started) * 1000
                            latencies.append(latency)
                            rows[name].append(
                                {
                                    "id": sample.entry.id,
                                    "condition": condition,
                                    "score": score,
                                    "latency_ms": round(latency, 3),
                                }
                            )
                    except Exception as exc:  # failure lowers coverage, never a default score
                        failures.append(f"{condition}:{type(exc).__name__}")
                        for name in heads:
                            rows[name].append(
                                {
                                    "id": sample.entry.id,
                                    "condition": condition,
                                    "score": None,
                                    "latency_ms": None,
                                }
                            )
                    done += 1
                    elapsed = time.perf_counter() - tick
                    progress.update(
                        stage="SCORE_CALIBRATION_AND_DEVELOPMENT",
                        samples_processed=done,
                        total_samples=total,
                        samples_per_second=round(done / elapsed, 1),
                        eta_minutes=round((total - done) / (done / elapsed) / 60, 1),
                        estimated_cost_usd=cost(),
                    )
        clock["score"] = time.perf_counter() - tick
        if encoder.encoder_digest() != digest_before:
            raise ValueError("Frozen encoder parameters changed")
        peaks = _peaks()
        for name, checkpoint, model_id, revision in (
            ("baseline", model_sha, MODEL_ID_BASE, MODEL_REVISION),
            (
                "tuned",
                info["checkpoint_sha256"],
                MODEL_ID_TUNED,
                f"{MODEL_REVISION[:12]}.head-{run_id[:24]}",
            ),
        ):
            metadata = {
                "type": "metadata",
                "schema_version": 2,
                "manifest_sha256": manifest_sha,
                "model_id": model_id,
                "model_revision": revision,
                "checkpoint_sha256": checkpoint,
                "score_direction": "higher_is_spoof",
                "latency_scope": "warm_end_to_end",
                "hardware": f"Modal {facts['device']} bs=1 BF16 encoder",
                "memory_scope": "whole pilot process incl. caching/training",
                **peaks,
            }
            target = out / f"scores-{name}.jsonl"
            temporary = target.with_suffix(".tmp")
            temporary.write_text(
                "".join(json.dumps(r, allow_nan=False) + "\n" for r in [metadata, *rows[name]]),
                encoding="utf-8",
            )
            temporary.replace(target)
        volume.commit()
    progress.update(stage="EVALUATE", force=True, estimated_cost_usd=cost())
    reports = {}
    for name in heads:
        report = evaluate(root / "dataset_manifest.jsonl", out / f"scores-{name}.jsonl", 0.15)
        _atomic_json(out / f"report-{name}.json", report)
        reports[name] = report
    summary = {
        "status": "PILOT_COMPLETED",
        "run_id": run_id,
        "manifest_sha256": manifest_sha,
        "model_revision": MODEL_REVISION,
        "model_safetensors_sha256": model_sha,
        "tuned_checkpoint_sha256": info["checkpoint_sha256"],
        "gpu": facts,
        "feature_parity_max_relative_gap": max(gaps),
        "train": {k: v for k, v in result.items() if k not in ("head", "history")},
        "history": result["history"],
        "reloaded_validation": reloaded,
        "train_views": views,
        "noise_probability": noise_probability,
        "train_clips": int(len(train_y)),
        "validation_clips": int(len(val_y)),
        "profile": profile,
        "scoring_failures": len(failures),
        "scoring_failure_kinds": sorted(set(failures)),
        "scoring_latency_ms_p50": round(statistics.median(latencies), 2) if latencies else None,
        "seconds": {k: round(v, 1) for k, v in clock.items()},
        "estimated_gpu_stage_cost_usd": cost(),
        **_peaks(),
    }
    _atomic_json(out / "summary.json", summary)
    volume.commit()
    return {"summary": summary, "reports": reports}


@app.function(cpu=2, memory=8192, timeout=TIMEOUTS["export"], **SHARED)
def export_artifacts(run_id: str, decision: dict, data: dict, smoke_result: dict) -> dict:
    """CPU, fresh process: strict reload of best checkpoint, then write the handoff folder."""
    import csv
    import json
    import shutil
    from pathlib import Path

    import torch

    from app.modules.voice_scam.benchmarking.tamarillo.adapter import (
        MODEL_ID,
        MODEL_REVISION,
        PREPROCESSING,
        build_head,
    )
    from app.modules.voice_scam.benchmarking.tamarillo.train import validation_metrics
    from app.modules.voice_scam.benchmarking.training import load_artifact

    volume.reload()
    run = Path("/data/tamarillo/runs") / run_id
    summary = json.loads((run / "summary.json").read_text())
    reports = {n: json.loads((run / f"report-{n}.json").read_text()) for n in ("baseline", "tuned")}
    sha = summary["tuned_checkpoint_sha256"]
    head = build_head()
    head.load_state_dict(load_artifact(run / "artifact", sha), strict=True)
    features = [p for p in Path("/data/tamarillo/features").glob("*.pt")]
    reload_check = None
    for path in features:
        saved = torch.load(path, weights_only=True)
        if saved["x"].dim() == 3 and '"split": "validation"' in saved["key"]:
            reload_check = validation_metrics(head, saved["x"], saved["y"].tolist())
    expected = summary["train"]["best_validation"]["eer"]
    if reload_check is None or abs(reload_check["eer"] - expected) > 1e-9:
        raise ValueError("Fresh-process checkpoint reload does not reproduce validation EER")
    target = Path("/data/tamarillo/artifacts/tamarillo-voice-deepfake-guard-base")
    if target.exists():
        target = target.with_name(f"{target.name}-{run_id}")
    if target.exists():
        return {"status": "EXISTS", "path": str(target)}
    staging = target.with_name(target.name + ".staging")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    shutil.copytree(run / "artifact", staging / "best_checkpoint")
    (staging / "latest_checkpoint").mkdir()
    shutil.copy2(run / "head" / "last.pt", staging / "latest_checkpoint" / "last.pt")
    source = Path("/root/backend/app/modules/voice_scam/benchmarking/tamarillo")
    for name in ("inference.py", "adapter.py"):
        shutil.copy2(source / name, staging / name)
    _atomic_json(
        staging / "preprocessing.json",
        {
            "model": MODEL_ID,
            "revision": MODEL_REVISION,
            "sample_rate": 16000,
            "window_seconds": 4.0,
            "description": PREPROCESSING,
            "score": "logit_fake - logit_real (higher_is_spoof)",
        },
    )
    _atomic_json(
        staging / "threshold.json",
        {
            "threshold": reports["tuned"]["threshold"],
            "baseline_threshold": reports["baseline"]["threshold"],
            "source": "pilot calibration/raw only, FPR target <= 0.15",
            "score_direction": "higher_is_spoof",
            "status": "PILOT_DEVELOPMENT_NOT_PRODUCTION",
        },
    )
    _atomic_json(
        staging / "metrics.json",
        {
            "tuned": reports["tuned"],
            "baseline": reports["baseline"],
            "validation": summary["train"],
            "decision": decision,
        },
    )
    shutil.copy2(run / "scores-tuned.jsonl", staging / "predictions.jsonl")
    shutil.copy2(run / "scores-baseline.jsonl", staging / "predictions-baseline.jsonl")
    with (staging / "training_log.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["step", "epoch", "loss", "eer", "roc_auc"])
        writer.writeheader()
        for row in summary["history"]:
            writer.writerow({k: row.get(k) for k in writer.fieldnames})
    progress_file = Path(f"/data/tamarillo/pipeline/{run_id}/progress.json")
    if progress_file.exists():
        shutil.copy2(progress_file, staging / "progress.json")
    (staging / "requirements.txt").write_text(
        "torch==2.11.0\nnumpy==2.5.5\nsafetensors==0.5.3\ntransformers==4.51.3\n"
        "huggingface_hub==0.36.0\nscipy==1.16.3\n# plus ffmpeg on PATH\n",
        encoding="utf-8",
    )
    _atomic_json(
        staging / "run_config.json",
        {
            "run_id": run_id,
            "manifest_sha256": summary["manifest_sha256"],
            "model_revision": MODEL_REVISION,
            "model_safetensors_sha256": summary["model_safetensors_sha256"],
            "tuned_checkpoint_sha256": sha,
            "train": {k: v for k, v in summary["train"].items() if k != "seconds"},
            "views": summary["train_views"],
            "noise_probability": summary["noise_probability"],
            "data": data,
            "smoke": smoke_result,
            "fresh_process_reload": reload_check,
        },
    )
    (staging / "benchmark_report.md").write_text(
        _report_markdown(summary, reports, decision, data), encoding="utf-8"
    )
    staging.rename(target)
    volume.commit()
    return {"status": "EXPORTED", "path": str(target.relative_to("/data")), "reload": reload_check}


def _fmt(value) -> str:  # noqa: ANN001
    return "N/A" if value is None else (f"{value:.4f}" if isinstance(value, float) else str(value))


def _report_markdown(summary: dict, reports: dict, decision: dict, data: dict) -> str:
    lines = [
        "# Tamarillo Voice Deepfake Guard Base — VSASV pilot (development only)",
        "",
        f"- Manifest SHA-256: `{summary['manifest_sha256']}`",
        f"- Model revision: `{summary['model_revision']}`; tuned head SHA-256: "
        f"`{summary['tuned_checkpoint_sha256']}`",
        f"- GPU: {summary['gpu']['device']}; encoder frozen; trainable head 262,939 params",
        f"- Validation (pilot validation split): baseline EER "
        f"{_fmt(summary['train']['pretrained_validation']['eer'])} -> tuned "
        f"{_fmt(summary['train']['best_validation']['eer'])} (best step "
        f"{summary['train']['best_step']})",
        "- Threshold: calibration/raw only, FPR target <= 15%. Final test NOT_EVALUATED.",
        "",
        "| Model | Condition | Precision | Recall | F1 | Accuracy | FPR | FNR | EER | AUC |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, report in reports.items():
        for condition, block in report["test"].items():
            cells = [
                block.get(k)
                for k in (
                    "precision",
                    "recall",
                    "f1",
                    "accuracy",
                    "false_positive_rate",
                    "false_negative_rate",
                    "eer",
                    "roc_auc",
                )
            ]
            lines.append(f"| {name} | {condition} | " + " | ".join(map(_fmt, cells)) + " |")
    lines += ["", "Recall by attack type (raw, shared threshold):", ""]
    for name, report in reports.items():
        attacks = report["test"]["raw"]["by_attack_type"]
        lines.append(
            f"- {name}: " + ", ".join(f"{a} {_fmt(b.get('recall'))}" for a, b in attacks.items())
        )
    lines += [
        "",
        "Coverage, confusion matrix and latency details are in metrics.json.",
        f"Auto decision: {decision.get('full', 'N/A')} — {decision.get('reason', '')}",
        "",
        "Limitations: pilot development split only; speaker-disjoint but recording-disjointness",
        "not verified; VSASV has VC/adversarial/replay, no TTS; all adversarial_attack clips",
        "are 40 kHz (others 16 kHz) so resampling artefacts may be a shortcut; not validated for",
        "production or for Vietnamese calls in general.",
    ]
    return "\n".join(lines) + "\n"


TRANSIENT_STATUS = {"RATE_LIMITED"}
LOGIC_ERRORS = (ValueError, KeyError, TypeError, AssertionError, FileNotFoundError)


@app.function(cpu=1, memory=2048, timeout=6 * 3600, **SHARED)
def controller(run_id: str, manifest_sha: str, spent_before_usd: float, deadline_epoch: float):
    """Remote CPU orchestrator; survives local disconnect when the app runs detached."""
    import json
    import time
    from pathlib import Path

    pipe = Path(f"/data/tamarillo/pipeline/{run_id}")
    lock = Path("/data/tamarillo/pipeline/LOCK.json")
    volume.reload()
    if lock.exists():
        held = json.loads(lock.read_text())
        if held.get("run_id") != run_id and held.get("state") == "RUNNING":
            if time.time() - held.get("heartbeat", 0) < 3 * 3600:
                return {"status": "FAILED", "reason": f"another run active: {held['run_id']}"}
    state = {"stages": {}, "spent_estimate_usd": spent_before_usd}
    state_file = pipe / "controller.json"
    if state_file.exists():
        state = json.loads(state_file.read_text())

    def save(status: str, stage: str, **extra) -> None:  # noqa: ANN003
        volume.reload()
        _atomic_json(state_file, state)
        _atomic_json(lock, {"run_id": run_id, "state": status, "heartbeat": time.time()})
        progress = Progress(run_id, stage)
        progress.update(
            force=True, status=status, estimated_cost_usd=state["spent_estimate_usd"], **extra
        )

    def remaining_budget() -> float:
        return BUDGET_TOTAL - BUDGET_RESERVE - state["spent_estimate_usd"]

    def call(stage: str, function, rate: float, timeout: int, *args):  # noqa: ANN001, ANN202
        if stage in state["stages"] and state["stages"][stage].get("ok"):
            return state["stages"][stage]["result"]
        worst = timeout / 3600 * rate
        if worst > remaining_budget():
            raise RuntimeError(f"STOPPED_BUDGET before {stage}: worst case {worst:.2f} USD")
        if time.time() + 300 > deadline_epoch:
            raise RuntimeError(f"STOPPED_DEADLINE before {stage}")
        for attempt in range(3):  # first try + at most 2 transient retries
            save("RUNNING", stage, attempt=attempt)
            started = time.time()
            try:
                result = function.remote(*args)
            except LOGIC_ERRORS:
                state["spent_estimate_usd"] += (time.time() - started) / 3600 * rate
                raise
            except Exception as exc:  # transient infrastructure error: resume from Volume
                state["spent_estimate_usd"] += (time.time() - started) / 3600 * rate
                state["stages"][stage] = {"ok": False, "error": type(exc).__name__}
                if attempt == 2:
                    raise
                time.sleep(30)
                continue
            state["spent_estimate_usd"] += (time.time() - started) / 3600 * rate
            if (
                isinstance(result, dict)
                and result.get("status") in TRANSIENT_STATUS
                and attempt < 2
            ):
                time.sleep(120)
                continue
            state["stages"][stage] = {
                "ok": True,
                "result": result,
                "seconds": round(time.time() - started, 1),
            }
            save("RUNNING", stage)
            return result
        return result

    try:
        save("RUNNING", "PREFLIGHT")
        data = call("PREPARE_DATA", prepare_data, CPU_STAGE_RATE, TIMEOUTS["prepare"], manifest_sha)
        if data.get("status") != "VERIFIED":
            state["final"] = {"status": "BLOCKED_DATA", "data": data}
            save("BLOCKED_DATA", "PREPARE_DATA")
            return state["final"]
        smoke_result = call("SMOKE", smoke, GPU_STAGE_RATE, TIMEOUTS["smoke"], manifest_sha, 128)
        pilot_result = call("PILOT", pilot, GPU_STAGE_RATE, TIMEOUTS["pilot"], manifest_sha, run_id)
        summary = pilot_result["summary"]
        info_path = Path(DATA_ROOT) / "dataset_info.json"
        volume.reload()
        info = json.loads(info_path.read_text())
        train = summary["train"]
        checks = {
            "engineering_pass": smoke_result.get("status") == "ENGINEERING_SMOKE_PASSED",
            "pilot_completed": summary["status"] == "PILOT_COMPLETED",
            "checkpoint_reload": summary["reloaded_validation"]["eer"]
            == train["best_validation"]["eer"],
            "no_scoring_failures": summary["scoring_failures"] == 0,
            "baseline_auc_above_chance": train["pretrained_validation"]["roc_auc"] > 0.5,
            "tuned_better_than_baseline_on_validation": train["best_validation"]["eer"]
            < train["pretrained_validation"]["eer"],
            "full_manifest_locked": info.get("status") == "VERIFIED",
            "full_audio_authorized": info.get("full_audio_authorized") is True,
        }
        eligible = all(checks.values())
        decision = {
            "full": "RUN" if eligible else "NOT_ELIGIBLE",
            "checks": checks,
            "reason": "all conditions met"
            if eligible
            else "failed: " + ", ".join(k for k, v in checks.items() if not v),
            "used_final_test": False,
        }
        state["decision"] = decision
        save("RUNNING", "AUTO_DECISION", decision=decision)
        # FULL needs a locked full manifest and authorized full audio; the shared protocol does
        # not provide them yet, so this pipeline never trains FULL on its own.
        exported = call(
            "EXPORT",
            export_artifacts,
            CPU_STAGE_RATE / 2,
            TIMEOUTS["export"],
            run_id,
            decision,
            data,
            smoke_result,
        )
        state["final"] = {
            "status": "COMPLETED_PILOT",
            "decision": decision,
            "export": exported,
            "validation": train["best_validation"],
            "baseline_validation": train["pretrained_validation"],
        }
        save("COMPLETED_PILOT", "FINISHED", final=state["final"])
        return state["final"]
    except Exception as exc:
        message = str(exc)
        status = (
            "STOPPED_BUDGET"
            if message.startswith("STOPPED_BUDGET")
            else "STOPPED_DEADLINE"
            if message.startswith("STOPPED_DEADLINE")
            else "FAILED"
        )
        state["final"] = {
            "status": status,
            "error_type": type(exc).__name__,
            "error": message[:500],
        }
        save(status, "FINISHED", final=state["final"])
        return state["final"]


# ---------------------------------------------------------------- FULL 50k (TK self-verified)
# The owner's full cohort is PROVISIONAL (no audio hashes). With the user's approval TK
# materializes exactly the listed non-test rows (no reselection, no split change) with the
# shared row-to-WAV code, records the hashes, and keeps the final test untouched. Results are
# labelled TK_SELF_VERIFIED_FULL_AUDIO, not the owner's locked full protocol.
FULL_ROOT = "/data/vsasv-full-tk"
FULL_WORKERS = 4
FULL_INDEX = f"{FULL_ROOT}/full_index.json"


def _protocol_rows(manifest_sha: str) -> list[dict]:
    import hashlib
    import json
    from pathlib import Path

    manifest = Path("/protocol/dataset_manifest.jsonl")
    with manifest.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != manifest_sha:
            raise ValueError("Protocol SHA-256 mismatch")
    return [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines() if line]


@app.function(cpu=2, memory=8192, timeout=5400, secrets=SECRETS, **SHARED)
def materialize_full(worker: int, manifest_sha: str) -> dict:
    """CPU worker: one disjoint shard slice of the full non-test rows into its own root."""
    import json
    from pathlib import Path

    import httpx  # type: ignore[import-not-found]

    from app.modules.voice_scam.benchmarking.shared_data import _known_audio, _pilot_materialize
    from app.modules.voice_scam.benchmarking.vsasv import credential, snapshot

    volume.reload()
    rows = [r for r in _protocol_rows(manifest_sha) if r["partition"] != "test"]
    shards = sorted({r["source_shard"] for r in rows})[worker::FULL_WORKERS]
    mine = [
        {**r, "pilot_partition": r["partition"]}  # in-memory flag for the shared writer only
        for r in rows
        if r["source_shard"] in set(shards)
    ]
    root = Path(f"{FULL_ROOT}/part-{worker}")
    root.mkdir(parents=True, exist_ok=True)
    rejected_path = root / "pilot-rejections.json"
    rejected = json.loads(rejected_path.read_text()) if rejected_path.exists() else {}
    known = _known_audio(root)
    token = credential()
    if not token:
        return {"status": "BLOCKED_DATA", "reason": "AUTH_REQUIRED"}
    with httpx.Client(
        headers={"Authorization": f"Bearer {token}"}, timeout=60, follow_redirects=True
    ) as client:
        metadata, payload = snapshot(client)
        if payload is None:
            return {"status": metadata.get("status", "BLOCKED_DATA")}
        downloaded = _pilot_materialize(
            client, metadata, root, mine, known, rejected, volume.commit
        )
    volume.commit()
    done = {r["sample_id"] for r in mine if r["sample_id"] in known}
    missing = [r["sample_id"] for r in mine if r["sample_id"] not in known]
    return {
        "status": "DONE",
        "worker": worker,
        "shards": len(shards),
        "rows": len(mine),
        "materialized": len(done),
        "rejected": len(rejected),
        "rejected_reasons": sorted(set(rejected.values())),
        "missing_not_rejected": len(
            [
                i
                for i in missing
                if i not in {r["sample_id"] for r in mine if r["source_file"] in rejected}
            ]
        ),
        "download_bytes": downloaded,
    }


@app.function(cpu=2, memory=8192, timeout=1800, **SHARED)
def index_full(manifest_sha: str) -> dict:
    """CPU: merge worker receipts into one index; every row is hash-checked by later readers."""
    import collections
    import json
    from pathlib import Path

    volume.reload()
    rows = [r for r in _protocol_rows(manifest_sha) if r["partition"] != "test"]
    known: dict = {}
    rejected: dict = {}
    for worker in range(FULL_WORKERS):
        root = Path(f"{FULL_ROOT}/part-{worker}")
        receipts = root / "pilot-audio-receipts.json"
        if receipts.exists():
            for key, value in json.loads(receipts.read_text()).items():
                known[key] = {**value, "root": str(root)}
        if (root / "pilot-rejections.json").exists():
            rejected.update(json.loads((root / "pilot-rejections.json").read_text()))
    pilot_eval_speakers = sorted(
        {r["speaker_id"] for r in rows if r["pilot_partition"] == "evaluation"}
    )
    index = []
    for r in rows:
        receipt = known.get(r["sample_id"])
        if receipt is None:
            continue
        if r["audio_sha256"] and r["audio_sha256"] != receipt["sha256"]:
            raise ValueError("Owner-verified pilot audio differs from TK materialization")
        index.append(
            {
                "id": r["sample_id"],
                "path": r["path"],
                "root": receipt["root"],
                "sha256": receipt["sha256"],
                "label": r["binary_label"],
                "split": r["partition"],
                "speaker_id": r["speaker_id"],
                "attack_type": r["utt_type"],
                "pilot_partition": r["pilot_partition"],
            }
        )
    counts = collections.Counter(f"{x['split']}/{x['label']}" for x in index)
    result = {
        "status": "TK_SELF_VERIFIED_FULL_AUDIO",
        "manifest_sha256": manifest_sha,
        "rows_expected": len(rows),
        "rows_materialized": len(index),
        "rejected": len(rejected),
        "rejected_reasons": dict(collections.Counter(rejected.values())),
        "counts": dict(sorted(counts.items())),
        "pilot_evaluation_speakers_excluded_from_selection": len(pilot_eval_speakers),
        "final_test": "NOT_MATERIALIZED_NOT_USED",
    }
    _atomic_json(
        Path(FULL_INDEX),
        {"summary": result, "rows": index, "pilot_eval_speakers": pilot_eval_speakers},
    )
    volume.commit()
    return result


def _full_entries(index: dict) -> tuple[list, dict]:
    from pathlib import Path

    from app.modules.voice_scam.benchmarking.manifest import Entry
    from app.modules.voice_scam.benchmarking.tamarillo.adapter import MODEL_ID  # noqa: F401

    excluded = set(index["pilot_eval_speakers"])
    entries, roots = [], {}
    for row in index["rows"]:
        split = row["split"]
        if split == "validation" and row["speaker_id"] in excluded:
            split = "validation_pilot_eval"  # kept out of checkpoint selection
        entries.append(
            Entry(
                id=row["id"],
                path=row["path"],
                label=row["label"],
                split=split,
                speaker_id=row["speaker_id"],
                origin_id=row["speaker_id"],
                sha256=row["sha256"],
                dataset="hustep-lab/VSASV-Dataset",
                revision="92de668616780ed4f3d7f58a82262f82b56b4557",
                attack_type=row["attack_type"],
                origin_scope="speaker_proxy",
            )
        )
        roots[row["id"]] = Path(row["root"])
    return entries, roots


@app.function(timeout=TIMEOUTS["pilot"], **GPU_OPTIONS)
def full_train(manifest_sha: str, run_id: str, epochs: int = 3, views: int = 3) -> dict:
    """GPU: cache full train/selection features, train head <=3 epochs, score pilot protocol."""
    import hashlib
    import json
    import statistics
    import time
    from pathlib import Path

    import numpy as np
    import torch
    from torch.utils.data import DataLoader  # type: ignore[import-not-found]

    from app.modules.voice_scam.benchmarking.evaluate import transform
    from app.modules.voice_scam.benchmarking.metrics import calibrate
    from app.modules.voice_scam.benchmarking.score_manifest import CONDITIONS, evaluate
    from app.modules.voice_scam.benchmarking.tamarillo.adapter import (
        ADAPTER_REVISION,
        MODEL_REVISION,
        PREPROCESSING,
        TamarilloEncoder,
        build_head,
        head_state_from_model,
        margin,
    )
    from app.modules.voice_scam.benchmarking.tamarillo.data import ClipSource, keep
    from app.modules.voice_scam.benchmarking.tamarillo.train import (
        HeadConfig,
        train_head,
        validation_metrics,
    )
    from app.modules.voice_scam.benchmarking.training import (
        AudioDataset,
        load_artifact,
        load_cohort,
        save_artifact,
        seed_training,
    )

    volume.reload()
    progress = Progress(run_id, "FULL_PREFLIGHT")
    out = Path("/data/tamarillo/runs") / run_id
    out.mkdir(parents=True, exist_ok=True)
    index_path = Path(FULL_INDEX)
    index = json.loads(index_path.read_text())
    with index_path.open("rb") as stream:
        index_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    entries, roots = _full_entries(index)
    seed_training(2026)
    model_dir, model_sha = fetch_model()
    device = torch.device("cuda")
    torch.cuda.reset_peak_memory_stats()
    encoder = TamarilloEncoder(model_dir, device)
    facts = _gpu_facts(encoder)
    if not facts["cuda_available"] or facts["encoder_trainable_parameters"]:
        raise ValueError("GPU missing or encoder not frozen")
    digest_before = encoder.encoder_digest()
    started_all = time.perf_counter()
    clock: dict[str, float] = {}

    def cost() -> float:
        return round((time.perf_counter() - started_all) / 3600 * GPU_STAGE_RATE, 3)

    def cache(split: str, train: bool) -> tuple:
        source = ClipSource(Path(FULL_ROOT), entries, split, train=train, views=views, roots=roots)
        ids = [e.id for e in source.entries]
        key_source = json.dumps(
            {
                "model": model_sha,
                "preprocessing": PREPROCESSING,
                "adapter": ADAPTER_REVISION,
                "index": index_sha,
                "split": split,
                "train": train,
                "views": views if train else 0,
                "noise": 0.5 if train else 0,
                "seed": 2026,
            },
            sort_keys=True,
        )
        key = hashlib.sha256(key_source.encode()).hexdigest()[:20]
        path = Path(f"/data/tamarillo/features/full-{key}.pt")
        if path.exists():
            saved = torch.load(path, weights_only=True)
            if saved["ids"] != ids or saved["key"] != key_source:
                raise ValueError("Feature cache key mismatch")
            return saved["x"], saved["y"]
        loader = DataLoader(
            source, batch_size=16, num_workers=7, collate_fn=keep, prefetch_factor=6
        )
        rows: list = [None] * len(source)
        labels: list = [None] * len(source)
        tick = time.perf_counter()
        warm_tick, warm_done, done = None, 0, 0
        for number, items in enumerate(loader):
            for item, feature in zip(items, encoder.encode_items(items, train=train), strict=True):
                rows[item["index"]] = feature.half().cpu()
                labels[item["index"]] = item["target"]
            done += len(items)
            if number == 1:
                warm_tick, warm_done = time.perf_counter(), done
            rate = (done - warm_done) / (time.perf_counter() - warm_tick) if warm_tick else None
            progress.update(
                stage=f"FULL_CACHE_{split.upper()}",
                samples_processed=done,
                total_samples=len(source),
                samples_per_second=round(rate, 1) if rate else None,
                eta_minutes=round((len(source) - done) / rate / 60, 1) if rate else None,
                estimated_cost_usd=cost(),
            )
        x, y = torch.stack(rows), torch.tensor(labels)
        temporary = path.with_suffix(".tmp")
        torch.save({"x": x, "y": y, "ids": ids, "key": key_source}, temporary)
        temporary.replace(path)
        volume.commit()
        clock[f"cache_{split}"] = time.perf_counter() - tick
        return x, y

    train_x, train_y = cache("train", True)
    val_x, val_y = cache("validation", False)
    cal_x, cal_y = cache("calibration", False)
    if encoder.encoder_digest() != digest_before:
        raise ValueError("Frozen encoder parameters changed")
    pretrained = head_state_from_model(encoder.model)
    config = HeadConfig(
        epochs=epochs, batch_size=64, accumulation=2, evaluations_per_epoch=4, patience=4
    )
    meta = {
        "model_revision": MODEL_REVISION,
        "model_safetensors_sha256": model_sha,
        "manifest_sha256": manifest_sha,
        "full_index_sha256": index_sha,
        "adapter_revision": ADAPTER_REVISION,
        "views": views,
        "noise_probability": 0.5,
        "data_status": "TK_SELF_VERIFIED_FULL_AUDIO",
    }
    train_tick = time.perf_counter()

    def on_step(info: dict) -> None:
        elapsed = time.perf_counter() - train_tick
        fields = dict(info)
        done, total = info.get("samples_processed"), info.get("total_samples")
        if done and total and elapsed > 0:
            fields["samples_per_second"] = round(done / elapsed, 1)
            fields["eta_minutes"] = round((total - done) / (done / elapsed) / 60, 2)
        progress.update(
            stage="FULL_TRAIN_HEAD", estimated_cost_usd=cost(), force="eer" in info, **fields
        )

    result = train_head(
        pretrained,
        train_x,
        train_y,
        val_x,
        val_y.tolist(),
        config,
        out / "head",
        device,
        meta=meta,
        commit=volume.commit,
        on_step=on_step,
    )
    clock["train"] = time.perf_counter() - train_tick
    artifact = out / "artifact"
    if artifact.exists():
        info = json.loads((artifact / "artifact.json").read_text())
    else:
        info = save_artifact(
            artifact,
            result["head"],
            {
                **meta,
                "model_id": MODEL_ID_TUNED + "-full",
                "preprocessing": PREPROCESSING,
                "base_model_id": "Tamarillo/voice-deepfake-guard-base",
                "trainable": "layer_weights, projector, classifier (encoder frozen)",
                "head_config": config.__dict__,
                "best_step": result["best_step"],
                "validation": result["best_validation"],
                "selection_split": "full validation minus pilot-evaluation speakers",
                "purpose": "FULL_DEVELOPMENT_NOT_PRODUCTION",
            },
        )
        volume.commit()
    head = build_head().to(device)
    head.load_state_dict(load_artifact(artifact, info["checkpoint_sha256"]), strict=True)
    head.eval()
    reloaded = validation_metrics(head, val_x, val_y.tolist())
    if abs(reloaded["eer"] - result["best_validation"]["eer"]) > 1e-9:
        raise ValueError("Reloaded full checkpoint does not reproduce validation EER")
    with torch.no_grad():
        cal_scores = margin(head(cal_x.float().to(device))).float().cpu().tolist()
    full_threshold = calibrate(cal_y.tolist(), cal_scores, 0.15)
    # Development benchmark on the owner's VERIFIED pilot protocol (pilot evaluation speakers
    # were excluded from selection); shared evaluator, threshold from pilot calibration/raw.
    root = Path(DATA_ROOT)
    pilot_entries = load_cohort(root, manifest_sha)
    rows_out: list[dict] = []
    failures: list[str] = []
    latencies: list[float] = []
    scores_path = out / "scores-full.jsonl"
    if not scores_path.exists():
        with torch.no_grad():
            for _ in range(3):
                head(encoder.clip_feature(np.zeros(64000, dtype=np.float32))[None])
        tick = time.perf_counter()
        plan = [("calibration", ("raw",)), ("test", CONDITIONS)]
        total = sum(len(AudioDataset(root, pilot_entries, s)) * len(c) for s, c in plan)
        done = 0
        for split, conditions in plan:
            dataset = AudioDataset(root, pilot_entries, split)
            for index_number in range(len(dataset)):
                for condition in conditions:
                    started = time.perf_counter()
                    sample, clip = _audio(dataset, index_number)
                    decode = time.perf_counter() - started
                    try:
                        clip = transform(clip, condition)
                        torch.cuda.synchronize()
                        started = time.perf_counter()
                        with torch.no_grad():
                            score = float(margin(head(encoder.clip_feature(clip)[None]))[0])
                        torch.cuda.synchronize()
                        latency = (decode + time.perf_counter() - started) * 1000
                        latencies.append(latency)
                        rows_out.append(
                            {
                                "id": sample.entry.id,
                                "condition": condition,
                                "score": score,
                                "latency_ms": round(latency, 3),
                            }
                        )
                    except Exception as exc:
                        failures.append(f"{condition}:{type(exc).__name__}")
                        rows_out.append(
                            {
                                "id": sample.entry.id,
                                "condition": condition,
                                "score": None,
                                "latency_ms": None,
                            }
                        )
                    done += 1
                    elapsed = time.perf_counter() - tick
                    progress.update(
                        stage="FULL_SCORE_PILOT_PROTOCOL",
                        samples_processed=done,
                        total_samples=total,
                        samples_per_second=round(done / elapsed, 1),
                        eta_minutes=round((total - done) / (done / elapsed) / 60, 1),
                        estimated_cost_usd=cost(),
                    )
        clock["score"] = time.perf_counter() - tick
        metadata = {
            "type": "metadata",
            "schema_version": 2,
            "manifest_sha256": manifest_sha,
            "model_id": MODEL_ID_TUNED + "-full",
            "model_revision": f"{MODEL_REVISION[:12]}.full-{run_id[:24]}",
            "checkpoint_sha256": info["checkpoint_sha256"],
            "score_direction": "higher_is_spoof",
            "latency_scope": "warm_end_to_end",
            "hardware": f"Modal {facts['device']} bs=1 BF16 encoder",
            "memory_scope": "whole full process incl. caching/training",
            **_peaks(),
        }
        temporary = scores_path.with_suffix(".tmp")
        temporary.write_text(
            "".join(json.dumps(r, allow_nan=False) + "\n" for r in [metadata, *rows_out]),
            encoding="utf-8",
        )
        temporary.replace(scores_path)
        volume.commit()
    report = evaluate(root / "dataset_manifest.jsonl", scores_path, 0.15)
    _atomic_json(out / "report-full.json", report)
    summary = {
        "status": "FULL_COMPLETED",
        "data_status": "TK_SELF_VERIFIED_FULL_AUDIO",
        "run_id": run_id,
        "manifest_sha256": manifest_sha,
        "full_index_sha256": index_sha,
        "full_index": index["summary"],
        "model_revision": MODEL_REVISION,
        "model_safetensors_sha256": model_sha,
        "tuned_checkpoint_sha256": info["checkpoint_sha256"],
        "gpu": facts,
        "train": {k: v for k, v in result.items() if k not in ("head", "history")},
        "history": result["history"],
        "reloaded_validation": reloaded,
        "full_calibration_threshold_fpr15": full_threshold,
        "train_clips": int(len(train_y)),
        "selection_clips": int(len(val_y)),
        "calibration_clips": int(len(cal_y)),
        "scoring_failures": len(failures),
        "scoring_latency_ms_p50": round(statistics.median(latencies), 2) if latencies else None,
        "seconds": {k: round(v, 1) for k, v in clock.items()},
        "estimated_gpu_stage_cost_usd": cost(),
        **_peaks(),
    }
    _atomic_json(out / "summary.json", summary)
    volume.commit()
    return {"summary": summary, "report": report}


@app.function(cpu=2, memory=8192, timeout=TIMEOUTS["export"], **SHARED)
def export_full(run_id: str, pilot_run_id: str) -> dict:
    """CPU fresh process: strict reload, then write the full handoff folder."""
    import csv
    import json
    import shutil
    from pathlib import Path

    from app.modules.voice_scam.benchmarking.tamarillo.adapter import (
        MODEL_ID,
        MODEL_REVISION,
        PREPROCESSING,
        build_head,
    )
    from app.modules.voice_scam.benchmarking.training import load_artifact

    volume.reload()
    run = Path("/data/tamarillo/runs") / run_id
    pilot = Path("/data/tamarillo/runs") / pilot_run_id
    summary = json.loads((run / "summary.json").read_text())
    reports = {
        "full": json.loads((run / "report-full.json").read_text()),
        "pilot": json.loads((pilot / "report-tuned.json").read_text()),
        "baseline": json.loads((pilot / "report-baseline.json").read_text()),
    }
    sha = summary["tuned_checkpoint_sha256"]
    head = build_head()
    head.load_state_dict(load_artifact(run / "artifact", sha), strict=True)
    target = Path("/data/tamarillo/artifacts/tamarillo-voice-deepfake-guard-base-full")
    if target.exists():
        return {"status": "EXISTS", "path": str(target.relative_to("/data"))}
    staging = target.with_name(target.name + ".staging")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    shutil.copytree(run / "artifact", staging / "best_checkpoint")
    (staging / "latest_checkpoint").mkdir()
    shutil.copy2(run / "head" / "last.pt", staging / "latest_checkpoint" / "last.pt")
    source = Path("/root/backend/app/modules/voice_scam/benchmarking/tamarillo")
    for name in ("inference.py", "adapter.py"):
        shutil.copy2(source / name, staging / name)
    _atomic_json(
        staging / "preprocessing.json",
        {
            "model": MODEL_ID,
            "revision": MODEL_REVISION,
            "sample_rate": 16000,
            "window_seconds": 4.0,
            "description": PREPROCESSING,
            "score": "logit_fake - logit_real (higher_is_spoof)",
        },
    )
    _atomic_json(
        staging / "threshold.json",
        {
            "threshold": reports["full"]["threshold"],
            "source": "owner pilot calibration/raw (400), FPR target <= 0.15",
            "full_calibration_threshold": summary["full_calibration_threshold_fpr15"],
            "full_calibration_source": "TK full calibration (cached features), FPR target <= 0.15",
            "score_direction": "higher_is_spoof",
            "status": "DEVELOPMENT_NOT_PRODUCTION",
        },
    )
    _atomic_json(staging / "metrics.json", {**reports, "validation": summary["train"]})
    shutil.copy2(run / "scores-full.jsonl", staging / "predictions.jsonl")
    with (staging / "training_log.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["step", "epoch", "loss", "eer", "roc_auc"])
        writer.writeheader()
        for row in summary["history"]:
            writer.writerow({k: row.get(k) for k in writer.fieldnames})
    progress_file = Path(f"/data/tamarillo/pipeline/{run_id}/progress.json")
    if progress_file.exists():
        shutil.copy2(progress_file, staging / "progress.json")
    (staging / "requirements.txt").write_text(
        "torch==2.11.0\nnumpy==2.5.5\nsafetensors==0.5.3\ntransformers==4.51.3\n"
        "huggingface_hub==0.36.0\nscipy==1.16.3\n# plus ffmpeg on PATH\n",
        encoding="utf-8",
    )
    _atomic_json(staging / "run_config.json", {k: v for k, v in summary.items() if k != "history"})
    lines = [
        "# Tamarillo Voice Deepfake Guard Base — VSASV full head (development only)",
        "",
        f"- Data: {summary['data_status']} — TK materialized the owner's listed full non-test "
        "rows; owner full protocol still PROVISIONAL. Final test NOT used.",
        f"- Train clips {summary['train_clips']}, selection clips {summary['selection_clips']} "
        "(full validation minus pilot-evaluation speakers).",
        f"- Selection EER: pretrained {_fmt(summary['train']['pretrained_validation']['eer'])}"
        f" -> best {_fmt(summary['train']['best_validation']['eer'])} "
        f"(step {summary['train']['best_step']})",
        "- Benchmark below: owner's VERIFIED pilot evaluation (1,200 clips, speakers never used"
        " for training or selection), shared evaluator, threshold from pilot calibration/raw.",
        "",
        "| Model | Condition | Precision | Recall | F1 | Accuracy | FPR | FNR | EER | AUC |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    keys = (
        "precision",
        "recall",
        "f1",
        "accuracy",
        "false_positive_rate",
        "false_negative_rate",
        "eer",
        "roc_auc",
    )
    for name, report in reports.items():
        for condition, block in report["test"].items():
            lines.append(
                f"| {name} | {condition} | " + " | ".join(_fmt(block.get(k)) for k in keys) + " |"
            )
    lines += ["", "Recall by attack type (raw):", ""]
    for name, report in reports.items():
        attacks = report["test"]["raw"]["by_attack_type"]
        lines.append(
            f"- {name}: " + ", ".join(f"{a} {_fmt(b.get('recall'))}" for a, b in attacks.items())
        )
    lines += [
        "",
        "Limitations: development split; recording-disjointness not verified; no TTS "
        "in VSASV; adversarial_attack clips are 40 kHz (shortcut risk); full audio is TK "
        "self-verified, not the owner's locked protocol.",
    ]
    (staging / "benchmark_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    staging.rename(target)
    volume.commit()
    return {"status": "EXPORTED", "path": str(target.relative_to("/data"))}


@app.function(cpu=1, memory=2048, timeout=5 * 3600, **SHARED)
def controller_full(
    run_id: str,
    manifest_sha: str,
    pilot_run_id: str,
    spent_before_usd: float,
    deadline_epoch: float,
) -> dict:
    """Remote CPU orchestrator for FULL: parallel CPU workers, then one H100 stage, export."""
    import json
    import time
    from pathlib import Path

    pipe = Path(f"/data/tamarillo/pipeline/{run_id}")
    state_file = pipe / "controller.json"
    volume.reload()
    state = (
        json.loads(state_file.read_text())
        if state_file.exists()
        else {"stages": {}, "spent_estimate_usd": spent_before_usd}
    )

    def save(status: str, stage: str, **extra) -> None:  # noqa: ANN003
        volume.reload()
        _atomic_json(state_file, state)
        Progress(run_id, stage).update(
            force=True,
            status=status,
            estimated_cost_usd=round(state["spent_estimate_usd"], 3),
            **extra,
        )

    def guard(stage: str, worst: float, minutes: float) -> None:
        if state["spent_estimate_usd"] + worst > BUDGET_TOTAL - BUDGET_RESERVE:
            raise RuntimeError(f"STOPPED_BUDGET before {stage}")
        if time.time() + minutes * 60 > deadline_epoch:
            raise RuntimeError(f"STOPPED_DEADLINE before {stage}")

    def run(stage: str, call, rate: float, worst: float, minutes: float):  # noqa: ANN001, ANN202
        if state["stages"].get(stage, {}).get("ok"):
            return state["stages"][stage]["result"]
        guard(stage, worst, minutes)
        for attempt in range(3):
            save("RUNNING", stage, attempt=attempt)
            started = time.time()
            try:
                result = call()
            except LOGIC_ERRORS:
                state["spent_estimate_usd"] += (time.time() - started) / 3600 * rate
                raise
            except Exception as exc:  # transient: bounded retry, stages resume from Volume
                state["spent_estimate_usd"] += (time.time() - started) / 3600 * rate
                state["stages"][stage] = {"ok": False, "error": type(exc).__name__}
                if attempt == 2:
                    raise
                time.sleep(30)
                continue
            state["spent_estimate_usd"] += (time.time() - started) / 3600 * rate
            state["stages"][stage] = {
                "ok": True,
                "result": result,
                "seconds": round(time.time() - started, 1),
            }
            save("RUNNING", stage)
            return result
        raise RuntimeError("unreachable")

    try:
        worker_rate = FULL_WORKERS * (2 * RATES["CPU_CORE"] + 8 * RATES["MEMORY_GIB"])
        workers = run(
            "FULL_MATERIALIZE",
            lambda: list(
                materialize_full.starmap([(w, manifest_sha) for w in range(FULL_WORKERS)])
            ),
            worker_rate,
            worker_rate * 1.5,
            30,
        )
        if any(w.get("status") != "DONE" for w in workers):
            state["final"] = {"status": "BLOCKED_DATA", "workers": workers}
            save("BLOCKED_DATA", "FULL_MATERIALIZE", final=state["final"])
            return state["final"]
        index = run("FULL_INDEX", lambda: index_full.remote(manifest_sha), CPU_STAGE_RATE, 0.2, 5)
        # Shared quality-gate rejections (2-15 s, silence, size) are excluded and reported, never
        # replaced; every other listed row must be present.
        accounted = index["rows_materialized"] + index["rejected"]
        if accounted != index["rows_expected"] or index["rows_materialized"] < 30000:
            state["final"] = {"status": "BLOCKED_DATA", "index": index}
            save("BLOCKED_DATA", "FULL_INDEX", final=state["final"])
            return state["final"]
        trained = run(
            "FULL_TRAIN",
            lambda: full_train.remote(manifest_sha, run_id),
            GPU_STAGE_RATE,
            TIMEOUTS["pilot"] / 3600 * GPU_STAGE_RATE,
            45,
        )
        exported = run(
            "FULL_EXPORT", lambda: export_full.remote(run_id, pilot_run_id), CPU_STAGE_RATE, 0.2, 5
        )
        summary = trained["summary"]
        state["final"] = {
            "status": "COMPLETED_FULL",
            "export": exported,
            "selection": summary["train"]["best_validation"],
            "pretrained_selection": summary["train"]["pretrained_validation"],
        }
        save("COMPLETED_FULL", "FINISHED", final=state["final"])
        return state["final"]
    except Exception as exc:
        message = str(exc)
        status = (
            "STOPPED_BUDGET"
            if message.startswith("STOPPED_BUDGET")
            else "STOPPED_DEADLINE"
            if message.startswith("STOPPED_DEADLINE")
            else "FAILED"
        )
        state["final"] = {
            "status": status,
            "error_type": type(exc).__name__,
            "error": message[:500],
        }
        save(status, "FINISHED", final=state["final"])
        return state["final"]


@app.function(image=image, cpu=4, memory=8192, timeout=900)
def train_selftest() -> dict:
    """CPU check of head training, early stopping and resume on separable random features."""
    import tempfile
    from dataclasses import replace
    from pathlib import Path

    import torch

    from app.modules.voice_scam.benchmarking.tamarillo.adapter import build_head
    from app.modules.voice_scam.benchmarking.tamarillo.train import HeadConfig, train_head

    torch.manual_seed(0)
    signal = torch.randn(25, 1024)

    def make(n: int, views: int | None) -> tuple:
        y = torch.randint(0, 2, (n,))
        shape = (n, views, 25, 1024) if views else (n, 25, 1024)
        sign = (y.float() * 2 - 1).view(-1, *([1] * (len(shape) - 1)))
        return (torch.randn(shape) + 0.3 * sign * signal).half(), y

    train_x, train_y = make(500, 3)
    val_x, val_y = make(128, None)
    initial = {k: v.clone() for k, v in build_head().state_dict().items()}
    config = HeadConfig(epochs=3, batch_size=16, accumulation=2, learning_rate=1e-3)
    cpu = torch.device("cpu")
    args = (train_x, train_y, val_x, val_y.tolist())
    with tempfile.TemporaryDirectory() as directory:
        full = train_head(initial, *args, config, Path(directory), cpu)
    with tempfile.TemporaryDirectory() as directory:
        one = replace(config, epochs=1)
        first = train_head(initial, *args, one, Path(directory) / "a", cpu)
        resumed = train_head(initial, *args, one, Path(directory) / "a", cpu)
        if resumed["steps"] != first["steps"] or resumed["best_step"] != first["best_step"]:
            raise ValueError("Resume of a finished run trained again")
        try:
            train_head(initial, *args, config, Path(directory) / "a", cpu)
            config_guard = False
        except ValueError:
            config_guard = True
    improved = full["best_validation"]["eer"] < full["pretrained_validation"]["eer"]
    if not improved or not config_guard or first["steps"] <= 0:
        raise ValueError("Head training self-test failed")
    return {
        "status": "TRAIN_SELFTEST_PASSED",
        "initial_eer": full["pretrained_validation"]["eer"],
        "best_eer": full["best_validation"]["eer"],
        "best_step": full["best_step"],
        "steps": full["steps"],
        "steps_per_epoch": full["steps_per_epoch"],
        "effective_batch_size": full["effective_batch_size"],
        "early_stopped": full["early_stopped"],
        "resume_config_guard": config_guard,
        "loss_log": [row["loss"] for row in full["history"]],
    }


@app.local_entrypoint()
def main(
    action: str = "pipeline",
    manifest_sha: str = "",
    run_id: str = "",
    samples: int = 256,
    spent_before_usd: float = 0.0,
    deadline: str = "2026-12-13T05:30:00+07:00",
):
    import json
    from datetime import datetime
    from pathlib import Path

    target = Path("backend/app/modules/voice_scam/benchmark-output/tamarillo")
    target.mkdir(parents=True, exist_ok=True)
    if action == "selftest":
        result = train_selftest.remote()
        name = "train-selftest.json"
    elif action == "smoke":
        result = smoke.remote(manifest_sha, samples)
        name = f"smoke-{'real' if manifest_sha else 'synthetic'}.json"
    elif action == "pipeline":
        if not manifest_sha or not run_id:
            raise SystemExit("pipeline needs --manifest-sha and --run-id")
        deadline_epoch = datetime.fromisoformat(deadline).timestamp()
        print(f"controller app {app.app_id}; run {run_id}; deadline {deadline}", flush=True)
        result = controller.remote(run_id, manifest_sha, spent_before_usd, deadline_epoch)
        name = f"pipeline-{run_id}.json"
    else:
        raise SystemExit("action must be selftest, smoke or pipeline")
    (target / name).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2)[:4000])
