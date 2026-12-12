"""Bounded GPU integration smoke test using an eight-sample VSASV smoke Volume."""

import os

import modal  # type: ignore[import-not-found]

app = modal.App("shipcode-vsasv-train-smoke")
volume = modal.Volume.from_name(os.environ.get("VSASV_VOLUME_NAME", "shipcode-vsasv-smoke"))
image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("torch==2.11.0+cu128", index_url="https://download.pytorch.org/whl/cu128")
    .pip_install("numpy==2.5.5", "safetensors==0.5.3")
    .env({"PYTHONPATH": "/root/backend", "PYTHONDONTWRITEBYTECODE": "1"})
    .add_local_dir(
        "backend/app/modules/voice_scam/benchmarking",
        remote_path="/root/backend/app/modules/voice_scam/benchmarking",
        ignore=["**/__pycache__/**", "**/*.pyc"],
    )
)


@app.function(image=image, volumes={"/data": volume}, gpu="L4", cpu=2, memory=8192, timeout=180)
def smoke(manifest_sha: str, run_id: str) -> dict:
    import json
    import resource
    import time
    from pathlib import Path

    import torch  # type: ignore[import-not-found]

    from app.modules.voice_scam.benchmarking.training import (
        AudioDataset,
        load_artifact,
        load_cohort,
        save_artifact,
        seed_training,
    )

    volume.reload()
    root = Path("/data/vsasv-shared-v1/smoke")
    seed_training(2026)
    entries = load_cohort(root, manifest_sha, smoke=True)

    def features(sample):
        audio = torch.tensor(sample.samples, dtype=torch.float32)
        return torch.stack((audio.abs().mean(), audio.square().mean().sqrt(), audio.abs().max()))

    torch.cuda.reset_peak_memory_stats()
    train = list(AudioDataset(root, entries, "train"))
    inputs = torch.stack([features(sample) for sample in train]).cuda()
    labels = torch.tensor([sample.entry.target for sample in train], dtype=torch.float32).cuda()
    model = torch.nn.Linear(3, 1).cuda()
    optimizer = torch.optim.SGD(model.parameters(), lr=0.1)
    objective = torch.nn.BCEWithLogitsLoss()
    before = model.weight.detach().clone()
    with torch.no_grad():
        model(inputs)
    torch.cuda.synchronize()
    started = time.perf_counter()
    optimizer.zero_grad(set_to_none=True)
    loss = objective(model(inputs).squeeze(-1), labels)
    loss.backward()
    optimizer.step()
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - started
    if not torch.isfinite(loss).item() or torch.equal(before, model.weight):
        raise ValueError("Smoke training did not produce a finite update")
    artifact = root / "training-smoke" / run_id
    info = save_artifact(
        artifact,
        model.state_dict(),
        {
            "model_id": "tiny-linear-smoke",
            "model_revision": "fixture-v1",
            "adapter_revision": "fixture-v1",
            "manifest_sha256": manifest_sha,
            "preprocessing": "mean absolute value, RMS and peak of native waveform",
            "purpose": "SMOKE_ONLY",
            "torch_version": str(torch.__version__),
        },
    )
    restored = torch.nn.Linear(3, 1).cuda()
    restored.load_state_dict(load_artifact(artifact, info["checkpoint_sha256"]), strict=True)
    restored.eval()
    model.eval()
    evaluation = AudioDataset(root, entries, "test")
    eval_inputs = torch.stack([features(evaluation[i]) for i in range(len(evaluation))]).cuda()
    with torch.inference_mode():
        expected = model(eval_inputs)
        actual = restored(eval_inputs)
        if not torch.isfinite(actual).all().item() or not torch.equal(expected, actual):
            raise ValueError("Reloaded smoke model differs from exported model")
    result = {
        "status": "GPU_SMOKE_VERIFIED",
        "device": torch.cuda.get_device_name(),
        "train_samples": len(train),
        "inference_samples": len(evaluation),
        "loss": loss.item(),
        "step_seconds": elapsed,
        "samples_per_second": len(train) / elapsed,
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
        "manifest_sha256": manifest_sha,
        "checkpoint_sha256": info["checkpoint_sha256"],
        "artifact": str(artifact.relative_to("/data")),
    }
    (artifact / "smoke_report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    volume.commit()
    return result


@app.local_entrypoint()
def main(manifest_sha: str):
    import json
    from uuid import uuid4

    result = smoke.remote(manifest_sha, uuid4().hex)
    print(json.dumps(result, indent=2))
