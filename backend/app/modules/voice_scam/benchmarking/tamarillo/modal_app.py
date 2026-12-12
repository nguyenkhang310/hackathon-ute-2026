"""Private Modal jobs for the Tamarillo adapter (owner: Trung Khang). Run from the repo root.

    $env:VSASV_VOLUME_NAME = '<volume-rieng>'; $env:VSASV_HF_SECRET = 'huggingface-secret'
    modal run backend/app/modules/voice_scam/benchmarking/tamarillo/modal_app.py --action smoke
    modal run ... --action smoke --manifest-sha <pilot-sha> --samples 256
    modal run -d ... --action pilot --manifest-sha <pilot-sha> --run-id <new-id>

Reads only the shared cohort on the private Volume and the pinned model revision. Writes model
cache, features, checkpoints, scores and reports under /data/tamarillo. GPU: H100.
"""

import os

import modal  # type: ignore[import-not-found]

VOLUME_NAME = os.environ.get("VSASV_VOLUME_NAME", "tk-vsasv")
HF_SECRET = os.environ.get("VSASV_HF_SECRET", "huggingface-secret")
GPU_PRICE_PER_HOUR = 3.95  # Modal H100 list price used for estimates only; check billing.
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
    )
    .env({"PYTHONPATH": "/root/backend", "PYTHONDONTWRITEBYTECODE": "1"})
    .add_local_dir(
        "backend/app/modules/voice_scam/benchmarking",
        remote_path="/root/backend/app/modules/voice_scam/benchmarking",
        ignore=["**/__pycache__/**", "**/*.pyc"],
    )
)
GPU_OPTIONS = {
    "image": image,
    "gpu": "H100",
    "cpu": 8,
    "memory": 32768,
    "volumes": {"/data": volume},
    "secrets": [modal.Secret.from_name(HF_SECRET)],
}
MODEL_ID_BASE = "tamarillo-voice-deepfake-guard-base"
MODEL_ID_TUNED = "tamarillo-voice-deepfake-guard-base-vsasv-head"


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


@app.function(timeout=1800, **GPU_OPTIONS)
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
        root = Path("/data/vsasv-shared-v1")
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
    # 2. Clip feature path equals the weighted mean of per-window margins.
    long_clip = np.concatenate(audio[:3])
    plan = window_plan(len(long_clip))
    with torch.no_grad():
        per_window = sum(
            weight * float(margin(head(encoder.pooled([long_clip[s:e]])))[0])
            for s, e, weight in plan
        )
        pooled_clip = float(margin(head(encoder.clip_feature(long_clip)[None]))[0])
    window_gap = abs(per_window - pooled_clip)
    if window_gap > 1e-3:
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
    # 5. Warm end-to-end latency, one clip at a time.
    latencies = []
    for clip in audio[:20] * (2 if len(audio) < 20 else 1):
        torch.cuda.synchronize()
        tick = time.perf_counter()
        with torch.no_grad():
            float(margin(head(encoder.clip_feature(clip)[None]))[0])
        torch.cuda.synchronize()
        latencies.append((time.perf_counter() - tick) * 1000)
    latencies = latencies[3:]
    full = [np.resize(clip, WINDOW).astype(np.float32) for clip in (audio * 32)[:32]]
    encoder.pooled(full)  # warm-up
    torch.cuda.synchronize()
    tick = time.perf_counter()
    for _ in range(3):
        encoder.pooled(full)
    torch.cuda.synchronize()
    windows, seconds = 96, time.perf_counter() - tick
    volume.commit()
    return {
        "status": "ENGINEERING_SMOKE_PASSED",
        "source": source,
        "samples": len(audio),
        "manifest_sha256": manifest_sha,
        "model_revision": MODEL_REVISION,
        "model_safetensors_sha256": model_sha,
        "device": torch.cuda.get_device_name(),
        "torch": str(torch.__version__),
        "head_parity_max_abs_logit": parity,
        "window_aggregation_gap": window_gap,
        "loss": loss.item(),
        "frozen_encoder_unchanged": True,
        "trainable_parameters": sum(p.numel() for p in head.parameters()),
        "artifact": str(run.relative_to("/data")),
        "checkpoint_sha256": info["checkpoint_sha256"],
        "model_load_seconds": round(load_seconds, 2),
        "encoder_windows_per_second": round(windows / seconds, 1) if seconds else None,
        "latency_ms_p50_bs1": round(statistics.median(latencies), 2),
        **_peaks(),
    }


@app.function(timeout=3 * 3600, **GPU_OPTIONS)
def pilot(manifest_sha: str, run_id: str, views: int = 3, noise_probability: float = 0.5) -> dict:
    """Cache frozen features, train the head, score baseline + tuned with the shared protocol."""
    import json
    import time
    from pathlib import Path

    import numpy as np
    import torch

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
    from app.modules.voice_scam.benchmarking.tamarillo.train import HeadConfig, train_head
    from app.modules.voice_scam.benchmarking.training import (
        AudioDataset,
        load_artifact,
        load_cohort,
        save_artifact,
        seed_training,
    )

    volume.reload()
    out = Path("/data/tamarillo/runs") / run_id
    out.mkdir(parents=True, exist_ok=True)
    clock: dict[str, float] = {}
    root = Path("/data/vsasv-shared-v1")
    entries = load_cohort(root, manifest_sha)  # VERIFIED pilot + manifest hash check
    seed_training(2026)
    model_dir, model_sha = fetch_model()
    device = torch.device("cuda")
    torch.cuda.reset_peak_memory_stats()
    encoder = TamarilloEncoder(model_dir, device)
    digest_before = encoder.encoder_digest()
    rng = np.random.default_rng(2026)

    def cache(split: str, augmented: bool) -> tuple:
        path = out / f"features-{split}.pt"
        if path.exists():
            saved = torch.load(path, weights_only=True)
            return saved["x"], saved["y"]
        tick = time.perf_counter()
        dataset = AudioDataset(root, entries, split)
        rows, labels = [], []
        for index in range(len(dataset)):
            sample, clip = _audio(dataset, index)
            labels.append(sample.entry.target)
            if not augmented:
                rows.append(encoder.clip_feature(clip).half().cpu())
                continue
            crops = []
            for _ in range(views):  # augmentation on train only: random 4 s crop + noise
                start = int(rng.integers(0, max(1, len(clip) - WINDOW + 1)))
                crop = clip[start : start + WINDOW].copy()
                if rng.random() < noise_probability:
                    snr = rng.uniform(15, 35)
                    power = float(np.mean(crop**2)) or 1e-8
                    crop += rng.normal(0, np.sqrt(power / 10 ** (snr / 10)), len(crop)).astype(
                        np.float32
                    )
                crops.append(crop)
            rows.append(encoder.pooled(crops).half().cpu())
        x, y = torch.stack(rows), torch.tensor(labels)
        torch.save({"x": x, "y": y}, path)
        volume.commit()
        clock[f"cache_{split}_seconds"] = time.perf_counter() - tick
        return x, y

    train_x, train_y = cache("train", True)
    val_x, val_y = cache("validation", False)
    if encoder.encoder_digest() != digest_before:
        raise ValueError("Frozen encoder parameters changed")
    config = HeadConfig()
    tick = time.perf_counter()
    pretrained = head_state_from_model(encoder.model)
    result = train_head(
        pretrained, train_x, train_y, val_x.float(), val_y.tolist(), config, out / "head", device
    )
    clock["train_seconds"] = time.perf_counter() - tick
    artifact = out / "artifact"
    if artifact.exists():
        info = json.loads((artifact / "artifact.json").read_text())
    else:
        info = save_artifact(
            artifact,
            result["head"],
            {
                "model_id": MODEL_ID_TUNED,
                "model_revision": MODEL_REVISION,
                "adapter_revision": ADAPTER_REVISION,
                "preprocessing": PREPROCESSING,
                "manifest_sha256": manifest_sha,
                "base_model_id": "Tamarillo/voice-deepfake-guard-base",
                "base_model_safetensors_sha256": model_sha,
                "trainable": "layer_weights, projector, classifier (encoder frozen)",
                "head_config": config.__dict__,
                "best_step": result["best_step"],
                "validation": result["best_validation"],
                "purpose": "PILOT_NOT_PRODUCTION_VALIDATION",
            },
        )
        volume.commit()
    heads = {}
    for name, state in (
        ("baseline", pretrained),
        ("tuned", load_artifact(artifact, info["checkpoint_sha256"])),
    ):
        heads[name] = build_head().to(device)
        heads[name].load_state_dict(state, strict=True)
        heads[name].eval()
    # Warm-up so latency excludes model load / CUDA init.
    with torch.no_grad():
        for _ in range(3):
            heads["baseline"](encoder.clip_feature(np.zeros(WINDOW, dtype=np.float32))[None])
    tick = time.perf_counter()
    rows: dict[str, list[dict]] = {"baseline": [], "tuned": []}
    failures: list[str] = []
    for split, conditions in (("calibration", ("raw",)), ("test", CONDITIONS)):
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
                        torch.cuda.synchronize()
                        latency = (shared + time.perf_counter() - started) * 1000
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
    clock["score_seconds"] = time.perf_counter() - tick
    if encoder.encoder_digest() != digest_before:
        raise ValueError("Frozen encoder parameters changed")
    peaks = _peaks()
    reports = {}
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
            "hardware": f"Modal {torch.cuda.get_device_name()} bs=1 BF16 encoder",
            "memory_scope": "whole scoring process incl. caching/training",
            **peaks,
        }
        scores = out / f"scores-{name}.jsonl"
        scores.write_text(
            "".join(json.dumps(r, allow_nan=False) + "\n" for r in [metadata, *rows[name]]),
            encoding="utf-8",
        )
        report = evaluate(root / "dataset_manifest.jsonl", scores, 0.15)
        (out / f"report-{name}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        reports[name] = report
    gpu_seconds = sum(clock.values())
    summary = {
        "status": "PILOT_COMPLETED",
        "run_id": run_id,
        "manifest_sha256": manifest_sha,
        "model_revision": MODEL_REVISION,
        "model_safetensors_sha256": model_sha,
        "tuned_checkpoint_sha256": info["checkpoint_sha256"],
        "train": {k: v for k, v in result.items() if k != "head"},
        "train_views": views,
        "noise_probability": noise_probability,
        "train_clips": int(len(train_y)),
        "validation_clips": int(len(val_y)),
        "scoring_failures": len(failures),
        "scoring_failure_kinds": sorted(set(failures)),
        "seconds": {k: round(v, 1) for k, v in clock.items()},
        "estimated_gpu_cost_usd": round(gpu_seconds / 3600 * GPU_PRICE_PER_HOUR, 2),
        **peaks,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    volume.commit()
    return {"summary": summary, "reports": reports}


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

    train_x, train_y = make(512, 3)
    val_x, val_y = make(128, None)
    initial = {k: v.clone() for k, v in build_head().state_dict().items()}
    config = HeadConfig(epochs=3, batch_size=16, accumulation=2, learning_rate=1e-3)
    cpu = torch.device("cpu")
    with tempfile.TemporaryDirectory() as directory:
        full = train_head(
            initial, train_x, train_y, val_x.float(), val_y.tolist(), config, Path(directory), cpu
        )
    with tempfile.TemporaryDirectory() as directory:
        first = train_head(
            initial,
            train_x,
            train_y,
            val_x.float(),
            val_y.tolist(),
            replace(config, epochs=1),
            Path(directory) / "a",
            cpu,
        )
        resumed = train_head(
            initial,
            train_x,
            train_y,
            val_x.float(),
            val_y.tolist(),
            replace(config, epochs=1),
            Path(directory) / "a",
            cpu,
        )
        if resumed["steps"] != first["steps"] or resumed["best_step"] != first["best_step"]:
            raise ValueError("Resume of a finished run trained again")
        try:
            train_head(
                initial,
                train_x,
                train_y,
                val_x.float(),
                val_y.tolist(),
                config,
                Path(directory) / "a",
                cpu,
            )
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
        "early_stopped": full["early_stopped"],
        "resume_config_guard": config_guard,
    }


@app.local_entrypoint()
def main(action: str = "smoke", manifest_sha: str = "", run_id: str = "", samples: int = 256):
    import json
    from pathlib import Path

    target = Path("backend/app/modules/voice_scam/benchmark-output/tamarillo")
    target.mkdir(parents=True, exist_ok=True)
    if action == "selftest":
        result = train_selftest.remote()
        name = "train-selftest.json"
    elif action == "smoke":
        result = smoke.remote(manifest_sha, samples)
        name = f"smoke-{'real' if manifest_sha else 'synthetic'}.json"
    elif action == "pilot":
        if not manifest_sha or not run_id:
            raise SystemExit("pilot needs --manifest-sha and --run-id")
        result = pilot.remote(manifest_sha, run_id)
        name = f"pilot-{run_id}.json"
    else:
        raise SystemExit("action must be selftest, smoke or pilot")
    (target / name).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result.get("summary", result), indent=2))
