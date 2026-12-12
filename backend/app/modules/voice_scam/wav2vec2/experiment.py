"""Bounded smoke and pilot training using the shared dataset and evaluator."""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import time
from collections import Counter
from pathlib import Path

import torch
from torch.utils.data import DataLoader

from ..benchmarking.evaluate import peak_rss_bytes, transform
from ..benchmarking.manifest import Entry, load_manifest, read_audio_bytes, read_float_wav
from ..benchmarking.score_manifest import evaluate, score_targets
from ..benchmarking.training import (
    AudioDataset,
    AudioSample,
    load_cohort,
    save_artifact,
    seed_training,
)
from .adapter import Wav2Vec2Adapter, margin, resample
from .spec import ADAPTER_REVISION, MODEL_ID, PREPROCESSING, WEIGHTS_SHA256

H100_USD_PER_SECOND = 0.001192


class SmokeDataset:
    def __init__(self, directory: Path, entries: list[Entry]):
        self.directory = directory
        self.entries = entries

    def __len__(self) -> int:
        return len(self.entries)

    def __getitem__(self, index: int) -> AudioSample:
        return read_sample(self.directory, self.entries[index])


def read_sample(root: Path, entry: Entry) -> AudioSample:
    samples, rate = read_float_wav(read_audio_bytes(root, entry))
    return AudioSample(entry, samples, rate)


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def fit_epoch(adapter: Wav2Vec2Adapter, loader, optimizer, trainable, accumulation: int) -> dict:
    torch.cuda.synchronize()
    started = time.perf_counter()
    loss_sum, seen, pending, steps, grad_max = 0.0, 0, 0, 0, 0.0
    optimizer.zero_grad(set_to_none=True)
    for index, samples in enumerate(loader, 1):
        loss = adapter.loss(samples, reduction="sum")
        loss_value = float(loss.detach())
        if not math.isfinite(loss_value):
            raise RuntimeError("Nonfinite training loss")
        loss.backward()
        pending += len(samples)
        seen += len(samples)
        loss_sum += loss_value
        if index % accumulation == 0 or index == len(loader):
            for parameter in trainable:
                if parameter.grad is None:
                    raise RuntimeError("Classifier parameter received no gradient")
                parameter.grad.div_(pending)
            norm = float(torch.nn.utils.clip_grad_norm_(trainable, 1.0, error_if_nonfinite=True))
            grad_max = max(grad_max, norm)
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
            pending = 0
            steps += 1
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - started
    if grad_max <= 0 or steps < 1:
        raise RuntimeError("No optimizer update with nonzero gradients")
    return {
        "loss": loss_sum / seen,
        "samples": seen,
        "optimizer_steps": steps,
        "max_grad_norm": grad_max,
        "seconds": elapsed,
        "samples_per_second": seen / elapsed,
    }


def score_cohort(
    adapter: Wav2Vec2Adapter,
    data: Path,
    entries: list[Entry],
    digest: str,
    out: Path,
    checkpoint: str,
    tag: str,
    notify=None,
) -> dict:
    targets = list(score_targets(entries))
    adapter.spoof_score(read_sample(data, targets[0][0]))  # Warm up once outside timing.
    torch.cuda.reset_peak_memory_stats()
    output_rows, failures = [], Counter()
    started = time.perf_counter()
    for index, (entry, condition) in enumerate(targets, 1):
        value = latency = None
        try:
            start_decode = time.perf_counter()
            sample = read_sample(data, entry)
            wave = resample(sample.samples, sample.sample_rate)
            decoding = time.perf_counter() - start_decode
            wave = transform(wave, condition)
            start_score = time.perf_counter()
            value = adapter.score_wave(wave)
            latency = (decoding + time.perf_counter() - start_score) * 1000
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
            failures[type(error).__name__] += 1
        output_rows.append(
            {"id": entry.id, "condition": condition, "score": value, "latency_ms": latency}
        )
        if notify is not None and index % 20 == 0:
            notify(index, len(targets), time.perf_counter() - started)
    meta = {
        "type": "metadata",
        "schema_version": 2,
        "manifest_sha256": digest,
        "model_id": "wav2vec2-mo-thecreator",
        "model_revision": adapter.revision,
        "checkpoint_sha256": checkpoint,
        "score_direction": "higher_is_spoof",
        "latency_scope": "warm_end_to_end",
        "hardware": torch.cuda.get_device_name(),
        "memory_scope": "RSS process high-water and CUDA allocation peak during warm scoring",
        "peak_rss_bytes": peak_rss_bytes(),
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
    }
    predictions = out / f"{tag}-predictions.jsonl"
    with predictions.open("w", encoding="utf-8") as stream:
        for record in [meta, *output_rows]:
            stream.write(json.dumps(record, allow_nan=False) + "\n")
    report = evaluate(data / "dataset_manifest.jsonl", predictions)
    report["experiment"] = {
        "adapter_revision": ADAPTER_REVISION,
        "preprocessing": PREPROCESSING,
        "bf16": adapter.bf16,
        "failed_scores_by_exception": dict(failures),
        "elapsed_seconds": time.perf_counter() - started,
    }
    write_json(out / f"{tag}-metrics.json", report)
    return report


def run(
    root: Path,
    out: Path,
    mode: str,
    manifest_sha: str,
    epochs: int,
    microbatch: int,
    accumulation: int,
    commit,
) -> dict:
    started = time.perf_counter()
    if not 1 <= microbatch <= 16 or not 1 <= accumulation <= 16 or epochs not in (1, 2):
        raise ValueError("Run supports 1–2 epochs, microbatch 1–16 and accumulation 1–16")
    if mode == "smoke":
        data = root / "wav2vec2/engineering-smoke"
        path = data / "manifest.csv"
        manifest_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        entries = load_manifest(path)
        if not 128 <= len(entries) <= 500:
            raise ValueError("Engineering smoke expects 128–500 genuine VSASV samples")
        # Engineering only. Start pilot from untouched upstream and use none of these weights.
        selected = [
            entry
            for label in ("bonafide", "spoof")
            for entry in [row for row in entries if row.label == label][:64]
        ]
        hold = [entry for entry in entries if entry not in selected][:4]
        if len(selected) != 128 or len(hold) != 4:
            raise ValueError("Engineering smoke requires both classes plus reload probes")
        training = SmokeDataset(data, selected)
    elif mode == "pilot":
        data = root / "vsasv-shared-v1"
        entries = load_cohort(data, manifest_sha)
        if len(entries) != 8000:
            raise ValueError("The pilot requires exactly 8,000 verified samples")
        training = AudioDataset(data, entries, "train")
        validation = AudioDataset(data, entries, "validation")
        hold = list(validation.entries[:4])
    else:
        raise ValueError("Choose smoke or pilot")
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "preprocessing.json", PREPROCESSING)
    generator = seed_training(2026)
    torch.set_num_threads(2)
    torch.cuda.reset_peak_memory_stats()
    upstream = root / "wav2vec2/upstream"
    adapter = Wav2Vec2Adapter(upstream, "cuda", bf16=torch.cuda.is_bf16_supported())
    initial_vram = torch.cuda.max_memory_allocated()
    if mode == "pilot":
        pre = score_cohort(adapter, data, entries, manifest_sha, out, WEIGHTS_SHA256, "pretrained")
        print(
            json.dumps(
                {
                    "stage": "pretrained_evaluation_done",
                    "seconds": pre["experiment"]["elapsed_seconds"],
                }
            ),
            flush=True,
        )
        commit()
    trainable = adapter.freeze_backbone()
    with torch.inference_mode():
        assert margin(torch.tensor([[2.0, 1.0], [1.0, 2.0]])).tolist() == [1.0, -1.0]
    backbone_probe = next(adapter.model.wav2vec2.parameters()).detach().clone()
    classifier_probe = [param.detach().clone() for param in trainable]
    optimizer = torch.optim.AdamW(trainable, lr=3e-4, weight_decay=0.01)
    loader = DataLoader(
        training,
        batch_size=microbatch,
        shuffle=True,
        generator=generator,
        collate_fn=list,
        num_workers=0,
    )
    torch.cuda.reset_peak_memory_stats()
    best_loss = math.inf
    best_head = None
    best_epoch = 1
    logs = []
    for epoch in range(1, (1 if mode == "smoke" else epochs) + 1):
        result = {"epoch": epoch, **fit_epoch(adapter, loader, optimizer, trainable, accumulation)}
        if mode == "pilot":
            validation_loader = DataLoader(validation, batch_size=microbatch, collate_fn=list)
            with torch.inference_mode():
                val_loss = sum(
                    float(adapter.loss(batch, reduction="sum")) for batch in validation_loader
                ) / len(validation)
            if not math.isfinite(val_loss):
                raise RuntimeError("Nonfinite validation loss")
            result["validation_loss"] = val_loss
            if val_loss < best_loss - 1e-4:
                best_loss = val_loss
                best_epoch = epoch
                best_head = [param.detach().clone() for param in trainable]
        logs.append(result)
        print(json.dumps(result), flush=True)
        write_json(
            out / "training.json",
            {
                "epochs": logs,
                "best_epoch": best_epoch,
                "microbatch": microbatch,
                "accumulation": accumulation,
                "seed": 2026,
            },
        )
        if mode == "pilot" and epoch > best_epoch:
            break
    if not any(
        not torch.equal(before, current)
        for before, current in zip(classifier_probe, trainable, strict=True)
    ):
        raise RuntimeError("Classifier did not change after training")
    if any(
        p.grad is not None or p.requires_grad for p in adapter.model.wav2vec2.parameters()
    ) or not torch.equal(backbone_probe, next(adapter.model.wav2vec2.parameters())):
        raise RuntimeError("Frozen backbone changed during training")
    if best_head is not None:
        with torch.no_grad():
            for param, best in zip(trainable, best_head, strict=True):
                param.copy_(best)
    training_vram = torch.cuda.max_memory_allocated()
    artifact = out / "checkpoint"
    info = save_artifact(
        artifact,
        adapter.model.state_dict(),
        {
            "model_id": MODEL_ID,
            "model_revision": adapter.revision,
            "adapter_revision": ADAPTER_REVISION,
            "manifest_sha256": manifest_sha,
            "preprocessing": "preprocessing.json (sibling of checkpoint)",
            "purpose": "ENGINEERING_SMOKE_ONLY" if mode == "smoke" else "PILOT_DEVELOPMENT",
            "torch_version": str(torch.__version__),
            "status": "unvalidated",
        },
    )
    probes = [read_sample(data, entry) for entry in hold]
    expected = [adapter.spoof_score(sample) for sample in probes]
    restored = Wav2Vec2Adapter(upstream, "cuda", bf16=adapter.bf16)
    restored.restore(artifact, info["checkpoint_sha256"])
    observed = [restored.spoof_score(sample) for sample in probes]
    if any(
        not math.isclose(before, after, rel_tol=1e-5, abs_tol=1e-5)
        for before, after in zip(expected, observed, strict=True)
    ):
        raise RuntimeError("Checkpoint reload changed logits")
    del adapter, trainable, optimizer, backbone_probe, classifier_probe, best_head
    commit()
    summary = {
        "status": "GPU_SMOKE_VERIFIED" if mode == "smoke" else "PILOT_COMPLETE",
        "device": torch.cuda.get_device_name(),
        "bf16": restored.bf16,
        "model_revision": restored.revision,
        "manifest_sha256": manifest_sha,
        "checkpoint_sha256": info["checkpoint_sha256"],
        "checkpoint_bytes": info["checkpoint_bytes"],
        "epochs": logs,
        "best_epoch": best_epoch,
        "frozen_backbone": True,
        "strict_reload_probes": len(probes),
        "class_mapping_verified": True,
        "trainable_parameters": sum(
            param.numel()
            for name, param in restored.model.named_parameters()
            if name.startswith(("projector.", "classifier."))
        ),
        "peak_model_load_allocated_bytes": initial_vram,
        "peak_train_allocated_bytes": training_vram,
    }
    if mode == "pilot":
        post = score_cohort(
            restored, data, entries, manifest_sha, out, info["checkpoint_sha256"], "fine-tuned"
        )
        summary["thresholds"] = {"pretrained": pre["threshold"], "fine_tuned": post["threshold"]}
        write_json(
            out / "threshold.json",
            {
                "threshold": post["threshold"],
                "source": "calibration/raw only",
                "score_direction": "higher_is_spoof",
                "manifest_sha256": manifest_sha,
                "checkpoint_sha256": info["checkpoint_sha256"],
                "status": "pilot_development_only",
            },
        )
        full_rate = sum(row["samples"] for row in logs) / sum(row["seconds"] for row in logs)
        full_seconds = 35_000 * 2 / full_rate
        summary["full_50k_projection"] = {
            "train_samples": 35_000,
            "epochs": 2,
            "training_only_seconds": full_seconds,
            "h100_training_only_usd": full_seconds * H100_USD_PER_SECOND,
        }
    summary["peak_rss_bytes"] = peak_rss_bytes()
    summary["gpu_function_seconds"] = time.perf_counter() - started
    summary["gpu_compute_cost_usd_estimate"] = summary["gpu_function_seconds"] * H100_USD_PER_SECOND
    write_json(out / "summary.json", summary)
    commit()
    return summary
