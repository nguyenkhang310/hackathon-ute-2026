"""Recoverable pilot with cached frozen features and the team's shared evaluator."""

import csv
import hashlib
import math
import shutil
import time
from pathlib import Path

import torch
import torch.nn.functional as F

from ..benchmarking.evaluate import transform
from ..benchmarking.metrics import ranking_metrics
from ..benchmarking.training import load_artifact, load_cohort, save_artifact
from .experiment import read_sample, score_cohort
from .frozen import FEATURE_REVISION, FrozenEncoder, cache_batches
from .run_state import GPU_COMPUTE_RATE, Progress, atomic_json, read_json
from .spec import ADAPTER_REVISION, MODEL_ID, PREPROCESSING, WEIGHTS_SHA256

SEED = 2026


class DeadlineReached(RuntimeError):
    pass


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validation(head, features, labels):
    with torch.no_grad():
        logits = head(features)
        loss = float(F.cross_entropy(logits, labels))
        scores = (logits[:, 0] - logits[:, 1]).tolist()
    if not math.isfinite(loss):
        raise RuntimeError("Nonfinite validation loss")
    return {"loss": loss, **ranking_metrics((labels == 0).long().tolist(), scores)}


def load_snapshot(folder, config):
    marker = folder / "latest.json"
    if not marker.is_file():
        return None
    receipt = read_json(marker)
    state_path = folder / receipt["file"]
    if state_path.parent != folder or digest(state_path) != receipt["sha256"]:
        raise RuntimeError("Recovery checkpoint checksum mismatch")
    state = torch.load(state_path, weights_only=True, map_location="cpu")
    if state["config"] != config:
        raise ValueError("Recovery config or dataset changed")
    return state


def save_snapshot(folder, state, commit):
    name = f"epoch-{state['epoch']:02d}-step-{state['step']:06d}.pt"
    path = folder / name
    temporary = path.with_suffix(".tmp")
    torch.save(state, temporary)
    temporary.replace(path)
    atomic_json(folder / "latest.json", {"file": name, "sha256": digest(path)})
    commit()


def fit(
    head,
    features,
    targets,
    valid_x,
    valid_y,
    config,
    folder,
    progress,
    commit,
    check_time,
    *,
    training_stage="PILOT_TRAINING",
):
    optimizer = torch.optim.AdamW(head.parameters(), lr=config["learning_rate"], weight_decay=0.01)
    folder.mkdir(exist_ok=True)
    previous = load_snapshot(folder, config)
    state = previous or {
        "config": config,
        "epoch": 0,
        "offset": 0,
        "step": 0,
        "epoch_complete": True,
        "logs": [],
        "loss_sum": 0.0,
        "best": None,
        "best_head": None,
        "early_stopped": False,
    }
    if previous:
        head.load_state_dict(state["head"])
        optimizer.load_state_dict(state["optimizer"])
    epoch = state["epoch"] + int(state["epoch_complete"])
    while epoch <= config["epochs"] and not state["early_stopped"]:
        start = time.perf_counter()
        order = torch.randperm(len(targets), generator=torch.Generator().manual_seed(SEED + epoch))
        total = state["loss_sum"] if state["epoch"] == epoch else 0.0
        offset = state["offset"] if state["epoch"] == epoch else 0
        if state["epoch"] != epoch:
            state["epoch_seconds"] = 0.0
        for cursor in range(offset, len(targets), config["effective_batch"]):
            check_time()
            indices = order[cursor : cursor + config["effective_batch"]].to(features.device)
            optimizer.zero_grad(set_to_none=True)
            loss = F.cross_entropy(head(features[indices]), targets[indices])
            if not torch.isfinite(loss):
                raise RuntimeError("Nonfinite training loss")
            loss.backward()
            norm = torch.nn.utils.clip_grad_norm_(head.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            state["max_grad_norm"] = max(state.get("max_grad_norm", 0.0), float(norm))
            state["step"] += 1
            seen = cursor + len(indices)
            total += float(loss.detach()) * len(indices)
            elapsed = time.perf_counter() - start
            progress.emit(
                training_stage,
                force=False,
                epoch=epoch,
                global_step=state["step"],
                samples_processed=seen,
                total_samples=len(targets),
                loss=total / seen,
            )
            if elapsed >= 60:
                state.update(
                    epoch=epoch,
                    offset=seen,
                    loss_sum=total,
                    epoch_complete=False,
                    epoch_seconds=state["epoch_seconds"] + elapsed,
                    head=head.state_dict(),
                    optimizer=optimizer.state_dict(),
                )
                save_snapshot(folder, state, commit)
                start = time.perf_counter()
        train_s = state["epoch_seconds"] + (time.perf_counter() - start)
        progress.emit("VALIDATION", epoch=epoch, global_step=state["step"])
        val_start = time.perf_counter()
        current = validation(head, valid_x, valid_y)
        better = state["best"] is None or current["loss"] < state["best"]["loss"] - 1e-4
        if better:
            state["best"] = {**current, "epoch": epoch}
            state["best_head"] = {
                key: value.detach().cpu().clone() for key, value in head.state_dict().items()
            }
        state["logs"].append(
            {
                "epoch": epoch,
                "global_step": state["step"],
                "train_loss": total / len(targets),
                "validation_loss": current["loss"],
                "validation_roc_auc": current["roc_auc"],
                "training_seconds": train_s,
                "validation_seconds": time.perf_counter() - val_start,
                "head_samples_per_second": len(targets) / train_s,
            }
        )
        state.update(
            epoch=epoch,
            offset=0,
            loss_sum=0.0,
            epoch_complete=True,
            early_stopped=not better,
            head=head.state_dict(),
            optimizer=optimizer.state_dict(),
        )
        save_snapshot(folder, state, commit)
        epoch += 1
    return state


def artifact(adapter, directory, metadata):
    if directory.is_dir():
        info = read_json(directory / "artifact.json")
        if any(info.get(key) != value for key, value in metadata.items()):
            raise RuntimeError("Completed artifact provenance changed")
        load_artifact(directory, info["checkpoint_sha256"])
        return info
    return save_artifact(directory, adapter.model.state_dict(), metadata)


def benchmark(adapter, data, entries, sha, output, checkpoint, tag, progress, check_time):
    tag_files = [output / f"{tag}-{suffix}" for suffix in ("metrics.json", "predictions.jsonl")]
    if all(path.is_file() for path in tag_files):
        try:
            report = read_json(tag_files[0])
        except ValueError:
            report = {}
        provenance = report.get("provenance", {})
        if (
            provenance.get("checkpoint_sha256") == checkpoint
            and provenance.get("manifest_sha256") == sha
            and provenance.get("score_file_sha256") == digest(tag_files[1])
        ):
            return report
    stage = "PRETRAINED_BASELINE" if tag == "pretrained" else "DEVELOPMENT_BENCHMARK"
    progress.emit(stage)

    def notify(done, total, elapsed):
        check_time()
        progress.emit(
            stage,
            force=False,
            samples_processed=done,
            total_samples=total,
            samples_per_second=done / elapsed,
            eta_minutes=(total - done) * elapsed / done / 60,
        )

    report = score_cohort(adapter, data, entries, sha, output, checkpoint, tag, notify)
    progress.commit()
    return report


def run_pilot(root, output, sha, deadline, epochs, commit):
    started = time.perf_counter()
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable")
    torch.set_num_threads(2)
    output.mkdir(parents=True, exist_ok=True)
    details = {"manifest_sha256": sha, "device": torch.cuda.get_device_name()}
    progress = Progress(output / "progress.json", commit, details)
    if (output / "gpu_result.json").exists():
        return read_json(output / "gpu_result.json")

    def check_time():
        if time.time() >= deadline:
            raise DeadlineReached("GPU function reached its reserved cutoff")

    data = root / "vsasv-shared-v1"
    entries = load_cohort(data, sha)
    if len(entries) != 8000:
        raise ValueError("Expected exactly the locked 8,000 samples")
    config = {
        "model_revision": read_json(root / "wav2vec2/upstream/provenance.json")["revision"],
        "manifest_sha256": sha,
        "feature_revision": FEATURE_REVISION,
        "seed": SEED,
        "epochs": epochs,
        "effective_batch": 32,
        "feature_microbatch": 8,
        "learning_rate": 3e-4,
    }
    if (output / "run_config.json").exists() and read_json(output / "run_config.json") != config:
        raise ValueError("Cannot change configuration under an existing run ID")
    atomic_json(output / "run_config.json", config)
    atomic_json(output / "preprocessing.json", PREPROCESSING)
    progress.emit("PREFLIGHT")
    adapter = FrozenEncoder(root / "wav2vec2/upstream", "cuda", bf16=torch.cuda.is_bf16_supported())
    adapter.freeze_backbone()
    head = torch.nn.Sequential(adapter.model.projector, adapter.model.classifier)
    subsets = {
        split: [row for row in entries if row.split == split] for split in ("train", "validation")
    }
    probes = [read_sample(data, row) for row in subsets["validation"][:4]]
    parity = adapter.check_parity(probes)
    baseline = benchmark(
        adapter, data, entries, sha, output, WEIGHTS_SHA256, "pretrained", progress, check_time
    )
    banks = {}
    feature_report = {}
    for split, cohort in subsets.items():
        stage = f"FEATURE_EXTRACTION_{split.upper()}"
        progress.emit(stage, total_samples=len(cohort))

        def notify(done, total, elapsed, stage=stage):
            check_time()
            progress.emit(
                stage,
                force=False,
                samples_processed=done,
                total_samples=total,
                samples_per_second=done / elapsed,
            )

        x, y, times = cache_batches(
            adapter,
            data,
            cohort,
            root / "wav2vec2/features",
            8,
            commit,
            notify,
        )
        banks[split] = (x.to(adapter.device), y.to(adapter.device))
        feature_report[split] = times
    base_val = validation(head, *banks["validation"])
    state = fit(
        head,
        *banks["train"],
        *banks["validation"],
        config,
        output / "recovery",
        progress,
        commit,
        check_time,
    )
    metadata = {
        "model_id": MODEL_ID,
        "model_revision": adapter.revision,
        "adapter_revision": ADAPTER_REVISION,
        "manifest_sha256": sha,
        "preprocessing": "../preprocessing.json",
        "purpose": "PILOT_DEVELOPMENT",
        "feature_revision": FEATURE_REVISION,
        "status": "unvalidated",
    }
    latest = artifact(adapter, output / "latest_checkpoint", {**metadata, "epoch": state["epoch"]})
    head.load_state_dict(state["best_head"])
    best = artifact(
        adapter, output / "best_checkpoint", {**metadata, "epoch": state["best"]["epoch"]}
    )
    expected = [adapter.spoof_score(probe) for probe in probes]
    adapter.restore(output / "best_checkpoint", best["checkpoint_sha256"])
    observed = [adapter.spoof_score(probe) for probe in probes]
    if any(not math.isclose(a, b, abs_tol=1e-5) for a, b in zip(expected, observed, strict=True)):
        raise RuntimeError("Best checkpoint reload changed scores")
    commit()
    progress.emit("CALIBRATION")
    result = benchmark(
        adapter,
        data,
        entries,
        sha,
        output,
        best["checkpoint_sha256"],
        "fine-tuned",
        progress,
        check_time,
    )
    atomic_json(
        output / "threshold.json",
        {
            "threshold": result["threshold"],
            "source": "calibration/raw only",
            "checkpoint_sha256": best["checkpoint_sha256"],
            "manifest_sha256": sha,
            "score_direction": "higher_is_spoof",
            "status": "pilot_development_only",
        },
    )
    shutil.copyfile(output / "fine-tuned-predictions.jsonl", output / "predictions.jsonl")
    with (output / "training_log.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(state["logs"][0]))
        writer.writeheader()
        writer.writerows(state["logs"])
    extraction_rate = feature_report["train"]["extracted_samples_per_second"]
    report = {
        "status": "PILOT_GPU_COMPLETE",
        "best": best,
        "latest": latest,
        "baseline": baseline,
        "fine_tuned": result,
        "baseline_validation": base_val,
        "best_validation": state["best"],
        "training": state["logs"],
        "feature_profile": feature_report,
        "fp32_parity": parity,
        "gpu_device": details["device"],
        "strict_reload_probes": len(probes),
        "peak_vram_bytes": torch.cuda.max_memory_allocated(),
        "gpu_function_seconds": time.perf_counter() - started,
        "manifest_sha256": sha,
        "full_35000_train_extraction_eta_seconds": 35000 / extraction_rate
        if extraction_rate
        else None,
    }
    report["estimated_gpu_compute_usd"] = report["gpu_function_seconds"] * GPU_COMPUTE_RATE
    atomic_json(output / "gpu_result.json", report)
    commit()
    return report


def cpu_diagnostics(root: Path, output: Path, sha: str):
    """Reload the pilot artifact in a separate CPU process and measure the codec paths."""
    import statistics

    torch.set_num_threads(2)
    data = root / "vsasv-shared-v1"
    entries = [row for row in load_cohort(data, sha) if row.split == "test"]
    selected = [
        row
        for label in ("bonafide", "spoof")
        for row in [e for e in entries if e.label == label][:6]
    ]
    started = time.perf_counter()
    adapter = FrozenEncoder(root / "wav2vec2/upstream")
    checkpoint = read_json(output / "best_checkpoint/artifact.json")
    adapter.restore(output / "best_checkpoint", checkpoint["checkpoint_sha256"])
    load_ms = (time.perf_counter() - started) * 1000
    adapter.spoof_score(read_sample(data, selected[0]))
    results = {}
    for condition in ("raw", "telephone", "mp3_64k"):
        times = []
        for entry in selected:
            started = time.perf_counter()
            sample = read_sample(data, entry)
            from .adapter import resample

            wave = resample(sample.samples, sample.sample_rate)
            read_s = time.perf_counter() - started
            wave = transform(wave, condition)
            started = time.perf_counter()
            adapter.score_wave(wave)
            times.append((read_s + time.perf_counter() - started) * 1000)
        results[condition] = {
            "samples": len(times),
            "p50_ms": statistics.median(times),
            "p95_ms": sorted(times)[math.ceil(0.95 * len(times)) - 1],
        }
    return {
        "checkpoint_reload": "PASS",
        "load_ms": load_ms,
        "cpu_threads": 2,
        "warm_latency": results,
    }
