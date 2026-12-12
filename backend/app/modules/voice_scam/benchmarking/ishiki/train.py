"""Fit and export a small CPU/CUDA head over frozen Ishiki Compact features."""

import csv
import io
import json
import re
import time
from collections.abc import Callable, Iterable
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import numpy as np
import torch
from numpy.typing import NDArray
from safetensors import safe_open
from safetensors.torch import save

from ..manifest import Entry
from ..metrics import ranking_metrics
from ..score_manifest import evaluate, load_shared_manifest, score_targets
from ..training import SCORE_DIRECTION, load_artifact, save_artifact
from .adapter import (
    CHECKPOINT_SHA256,
    CONFIG_SHA256,
    FEATURE_COUNT,
    MODEL_REVISION,
    PREPROCESSING_ID,
    SAMPLE_RATE,
    WINDOW_SAMPLES,
)
from .pipeline import sha256

MODEL_ID = "ishiki-labs/ishiki-deepfake-0.5+vsasv-head"
ADAPTER_REVISION = "frozen-compact-linear-v1"
SEED = 2026
EPOCHS = 2
BATCH_SIZE = 128
LEARNING_RATE = 0.01
CHECKPOINT_INTERVAL = 16
HEAD_KEYS = {"weight", "bias", "mean", "scale"}
LATENCY_SCOPE = "warm batched inference on preprocessed audio; excludes decode and resample"


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(content)
            stream.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def _write_json(path: Path, payload: Any) -> None:
    _write(path, (json.dumps(payload, indent=2, allow_nan=False) + "\n").encode("utf-8"))


def _run_manifest(run_dir: Path, filename: str) -> Path:
    if not isinstance(filename, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.(?:csv|jsonl)", filename
    ):
        raise ValueError("Training manifest filename must be a safe CSV/JSONL basename")
    path = run_dir / filename
    if path.is_symlink() or path.resolve().parent != run_dir.resolve():
        raise ValueError("Training manifest must stay inside its run directory")
    return path


def _read_cache(
    path: Path, entries: list[Entry]
) -> tuple[
    dict[tuple[str, str], int], torch.Tensor, NDArray[np.floating[Any]], NDArray[np.floating[Any]]
]:
    expected = {(entry.id, "raw") for entry in entries}
    expected.update((entry.id, condition) for entry, condition in score_targets(entries))
    with np.load(path, allow_pickle=False) as cache:
        ids, conditions = cache["ids"], cache["conditions"]
        features, baseline, latency = cache["features"], cache["baseline"], cache["latency_ms"]
    n_rows = len(expected)
    if (
        ids.shape != (n_rows,)
        or conditions.shape != (n_rows,)
        or ids.dtype.kind != "U"
        or conditions.dtype.kind != "U"
        or features.shape != (n_rows, FEATURE_COUNT)
        or features.dtype != np.float32
        or baseline.shape != (n_rows,)
        or baseline.dtype.kind != "f"
        or latency.shape != (n_rows,)
        or latency.dtype.kind != "f"
    ):
        raise ValueError("Feature cache shape or dtype differs from the cohort contract")
    index = {pair: i for i, pair in enumerate(zip(ids.tolist(), conditions.tolist(), strict=True))}
    if index.keys() != expected:
        raise ValueError("Feature cache has missing, duplicate, or foreign sample / condition rows")
    if (
        not all(np.isfinite(values).all() for values in (features, baseline, latency))
        or (latency < 0).any()
        or (abs(baseline) > 1_000_000).any()
    ):
        raise ValueError("Feature cache contains invalid scores, features or latency")
    return index, torch.from_numpy(features), baseline, latency


def _head_state(
    model: torch.nn.Linear, mean: torch.Tensor, scale: torch.Tensor
) -> dict[str, torch.Tensor]:
    return {
        **{key: value.detach().cpu().clone() for key, value in model.state_dict().items()},
        "mean": mean,
        "scale": scale,
    }


def _score(state: dict[str, torch.Tensor], features: torch.Tensor) -> torch.Tensor:
    return torch.nn.functional.linear(
        (features - state["mean"]) / state["scale"], state["weight"], state["bias"]
    ).flatten()


def _validate_head(state: dict[str, torch.Tensor]) -> None:
    expected_shapes = {
        "weight": (1, FEATURE_COUNT),
        "bias": (1,),
        "mean": (FEATURE_COUNT,),
        "scale": (FEATURE_COUNT,),
    }
    if (
        state.keys() != HEAD_KEYS
        or any(
            value.shape != expected_shapes[key]
            or value.dtype != torch.float32
            or not torch.isfinite(value).all()
            for key, value in state.items()
        )
        or (state["scale"] <= 0).any()
    ):
        raise ValueError("Invalid Ishiki head tensors")


def _save_resume(
    path: Path,
    config: dict[str, Any],
    progress: dict[str, Any],
    model: torch.nn.Linear,
    optimizer: torch.optim.Adam,
    best: dict[str, torch.Tensor],
    generator: torch.Generator,
) -> None:
    tensors = {
        key: value.detach().cpu().contiguous().clone() for key, value in model.state_dict().items()
    }
    tensors.update(
        {f"best.{key}": value.detach().contiguous().clone() for key, value in best.items()}
    )
    tensors["shuffle_rng"] = generator.get_state()
    for name, parameter in model.named_parameters():
        tensors.update(
            {
                f"adam.{name}.{key}": value.detach().cpu().contiguous().clone()
                for key, value in optimizer.state[parameter].items()
            }
        )
    metadata = json.dumps({"config": config, "progress": progress}, allow_nan=False)
    _write(path, save(tensors, {"training": metadata}))


def _restore_resume(
    path: Path,
    config: dict[str, Any],
    model: torch.nn.Linear,
    optimizer: torch.optim.Adam,
    generator: torch.Generator,
) -> tuple[dict[str, Any], dict[str, torch.Tensor]]:
    with safe_open(path, framework="pt", device="cpu") as snapshot:
        metadata = json.loads((snapshot.metadata() or {})["training"])
        if metadata["config"] != config:
            raise ValueError("Ishiki resume checkpoint belongs to a different run")
        tensors = {name: snapshot.get_tensor(name) for name in snapshot.keys()}
    progress = metadata["progress"]
    if not (
        0 <= progress["epoch"] <= config["epochs"]
        and 0 <= progress["next_batch"] < config["batches"]
    ):
        raise ValueError("Invalid Ishiki resume cursor")
    if progress["global_step"] != progress["epoch"] * config["batches"] + progress["next_batch"]:
        raise ValueError("Inconsistent Ishiki resume cursor")
    best = {name[5:]: tensor for name, tensor in tensors.items() if name.startswith("best.")}
    if best:
        _validate_head(best)
    model.load_state_dict({name: tensors[name] for name in ("weight", "bias")}, strict=True)
    generator.set_state(tensors["shuffle_rng"])
    for name, parameter in model.named_parameters():
        prefix = f"adam.{name}."
        state = {
            key[len(prefix) :]: tensor for key, tensor in tensors.items() if key.startswith(prefix)
        }
        if set(state) != {"step", "exp_avg", "exp_avg_sq"} or any(
            not torch.isfinite(value).all() for value in state.values()
        ):
            raise ValueError("Invalid Ishiki Adam state in checkpoint")
        optimizer.state[parameter] = {
            key: value.to(parameter.device) if key != "step" else value
            for key, value in state.items()
        }
    return progress, best


def _training_progress(
    run_dir: Path, epoch: int, snapshot: dict[str, Any], processed: int, total: int, loss: float
) -> None:
    throughput = processed / max(snapshot["seconds"], 1e-9)
    payload = {
        "model": MODEL_ID,
        "stage": "PILOT_TRAINING",
        "status": "RUNNING",
        "epoch": epoch,
        "global_step": snapshot["global_step"],
        "samples_processed": processed,
        "total_samples": total,
        "loss": loss,
        "samples_per_second": throughput,
        "gpu_memory_gb": None,
        "eta_minutes": (total - processed) / throughput / 60,
        "estimated_cost_usd": None,
        "updated_at_unix": time.time(),
    }
    _write_json(run_dir / "progress.json", payload)
    print(json.dumps(payload, allow_nan=False), flush=True)


def _fit(
    run_dir: Path,
    config: dict[str, Any],
    train_x: torch.Tensor,
    train_y: torch.Tensor,
    val_x: torch.Tensor,
    val_y: list[int],
    commit: Callable[[], None],
) -> tuple[dict[str, torch.Tensor], dict[str, Any]]:
    device = config.get("device", "cpu")
    epochs = config["epochs"]
    patience = config.get("early_stopping_patience")
    mean = train_x.mean(dim=0)
    scale = train_x.std(dim=0, unbiased=False).clamp_min(1e-6)
    train_x = (train_x - mean) / scale
    if not torch.isfinite(train_x).all():
        raise ValueError("Training feature standardization is nonfinite")
    generator = torch.Generator().manual_seed(SEED)
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(SEED)
        model = torch.nn.Linear(FEATURE_COUNT, 1).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    latest = run_dir / "latest_checkpoint" / "state.safetensors"
    progress: dict[str, Any] = {
        "epoch": 0,
        "global_step": 0,
        "next_batch": 0,
        "epoch_loss_sum": 0.0,
        "history": [],
        "best_validation": None,
        "seconds": 0.0,
        "epochs_without_improvement": 0,
    }
    best: dict[str, torch.Tensor] = {}
    if latest.exists():
        progress, best = _restore_resume(latest, config, model, optimizer, generator)

    started = time.perf_counter()
    previous_seconds = progress["seconds"]
    for epoch in range(progress["epoch"], epochs):
        if progress.get("stopping_reason") == "early_stopping_validation_auc":
            break
        # The epoch seed reconstructs exactly the same batch order after a restart.
        generator.manual_seed(SEED + epoch)
        permutation = torch.randperm(len(train_x), generator=generator)
        batches = torch.split(permutation, BATCH_SIZE)
        for batch_index, rows in enumerate(batches):
            if batch_index < progress["next_batch"]:
                continue
            optimizer.zero_grad(set_to_none=True)
            logits = model(train_x[rows].to(device)).flatten()
            loss = torch.nn.functional.binary_cross_entropy_with_logits(
                logits, train_y[rows].to(device)
            )
            if not torch.isfinite(loss):
                raise ValueError("Nonfinite Ishiki training loss")
            torch.autograd.backward(loss)
            if any(p.grad is None or not torch.isfinite(p.grad).all() for p in model.parameters()):
                raise ValueError("Missing or nonfinite Ishiki gradient")
            before = model.weight.detach().clone() if progress["global_step"] == 0 else None
            optimizer.step()
            if any(not torch.isfinite(p).all() for p in model.parameters()):
                raise ValueError("Nonfinite Ishiki head parameters")
            if before is not None and torch.equal(before, model.weight):
                raise ValueError("Ishiki optimizer did not update head weights")
            progress["global_step"] += 1
            progress["epoch_loss_sum"] += float(loss.detach()) * len(rows)
            if (batch_index + 1) % CHECKPOINT_INTERVAL == 0 and batch_index + 1 < len(batches):
                # Publish a resume cursor together with its matching optimizer state.
                saved = {
                    **progress,
                    "next_batch": batch_index + 1,
                    "seconds": previous_seconds + time.perf_counter() - started,
                }
                _save_resume(latest, config, saved, model, optimizer, best, generator)
                _training_progress(
                    run_dir,
                    epoch + 1,
                    saved,
                    epoch * len(train_x) + (batch_index + 1) * BATCH_SIZE,
                    epochs * len(train_x),
                    float(loss.detach()),
                )
                commit()

        candidate = _head_state(model, mean, scale)
        validation = ranking_metrics(val_y, _score(candidate, val_x).tolist())
        progress["history"].append(
            {
                "epoch": epoch + 1,
                "global_step": progress["global_step"],
                "loss": progress["epoch_loss_sum"] / len(train_x),
                "validation_roc_auc": validation["roc_auc"],
                "validation_eer": validation["eer"],
            }
        )
        if not best or validation["roc_auc"] > progress["best_validation"]["roc_auc"]:
            best = candidate
            progress["best_validation"] = {"epoch": epoch + 1, **validation}
            progress["epochs_without_improvement"] = 0
        else:
            progress["epochs_without_improvement"] = (
                progress.get("epochs_without_improvement", 0) + 1
            )
        if patience is not None and progress["epochs_without_improvement"] >= patience:
            progress["stopping_reason"] = "early_stopping_validation_auc"
        elif epoch + 1 == epochs:
            progress["stopping_reason"] = "max_epochs"
        progress.update(
            epoch=epoch + 1,
            next_batch=0,
            epoch_loss_sum=0.0,
            seconds=previous_seconds + time.perf_counter() - started,
        )
        _save_resume(latest, config, progress, model, optimizer, best, generator)
        _training_progress(
            run_dir,
            epoch + 1,
            progress,
            (epoch + 1) * len(train_x),
            epochs * len(train_x),
            progress["history"][-1]["loss"],
        )
        commit()

    _validate_head(best)
    return best, progress


def _prediction_file(
    path: Path,
    entries: list[Entry],
    index: dict[tuple[str, str], int],
    scores: Iterable[float],
    latency: NDArray[np.floating[Any]],
    manifest_sha: str,
    checkpoint_sha: str,
    *,
    adapted: bool,
    gpu_report: dict[str, Any],
) -> None:
    score_values = list(scores)
    metadata = {
        "type": "metadata",
        "schema_version": 2,
        "manifest_sha256": manifest_sha,
        "model_id": "ishiki-deepfake-0.5-compact" + (":vsasv-head" if adapted else ""),
        "model_revision": MODEL_REVISION,
        "checkpoint_sha256": checkpoint_sha,
        "score_direction": SCORE_DIRECTION,
        "latency_scope": "warm_preprocessed_batch",
    }
    if gpu_report:
        metadata.update(
            {
                "hardware": gpu_report["device"] + (" + CPU linear head" if adapted else ""),
                "peak_vram_bytes": gpu_report["peak_vram_bytes"],
                "memory_scope": "PyTorch allocated peak during GPU feature extraction",
            }
        )
    rows = [metadata]
    for entry, condition in score_targets(entries):
        offset = index[entry.id, condition]
        rows.append(
            {
                "id": entry.id,
                "condition": condition,
                "score": float(score_values[offset]),
                "latency_ms": float(latency[offset]),
            }
        )
    _write(path, "".join(json.dumps(row, allow_nan=False) + "\n" for row in rows).encode("utf-8"))


def _report(run_dir: Path, payload: dict[str, Any], history: list[dict[str, Any]]) -> None:
    training_log = io.StringIO(newline="")
    writer = csv.DictWriter(training_log, fieldnames=list(history[0]))
    writer.writeheader()
    writer.writerows(history)
    _write(run_dir / "training_log.csv", training_log.getvalue().encode("utf-8"))
    baseline = payload["baseline_validation"]
    adapted = payload["head_validation"]
    is_pilot = payload["head"]["evaluation_scope"] == "pilot_development"
    evaluation_label = "Pilot test" if is_pilot else "Manifest test"
    report = [
        "# Benchmark Ishiki Compact trên VSASV " + ("pilot" if is_pilot else "full manifest"),
        "",
        "| Validation | ROC-AUC | EER |",
        "| --- | ---: | ---: |",
        f"| Pretrained | {baseline['roc_auc']:.4f} | {baseline['eer']:.4f} |",
        f"| Linear head | {adapted['roc_auc']:.4f} | {adapted['eer']:.4f} |",
        "",
        f"Lựa chọn theo validation: `{payload['selected_model']}`.",
        "Chọn epoch theo ROC-AUC của validation; chọn ngưỡng từ calibration raw.",
        "Chỉ đánh giá test sau khi đã chọn epoch/route bằng validation và ngưỡng bằng calibration.",
        "",
        f"| {evaluation_label} | Điều kiện | Coverage | AUC | EER | F1 | FPR | FNR | VC recall |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, label in (("baseline", "Pretrained"), ("head", "Linear head")):
        for condition, values in payload[key]["test"].items():
            vc_recall = values["by_attack_type"]["voice_conversion"]["recall"]
            vc_display = "—" if vc_recall is None else f"{vc_recall:.4f}"
            report.append(
                f"| {label} | {condition} | {values['coverage']:.1%} | {values['roc_auc']:.4f} | "
                f"{values['eer']:.4f} | {values['f1']:.4f} | {values['false_positive_rate']:.4f} | "
                f"{values['false_negative_rate']:.4f} | "
                f"{vc_display} |"
            )
    report.extend(
        [
            "",
            "Xem `metrics.json` cho precision, recall, accuracy, TP/FP/TN/FN và từng attack.",
            "Latency dùng thời gian batch trên audio đã tiền xử lý chia theo số mẫu trong batch.",
            "Thời gian CPU của head đo riêng; chưa đo latency CPU end-to-end.",
            "Final test chung chưa chạy." if is_pilot else (
                "Kết quả test thuộc đúng manifest đã ghi hash; "
                "không dùng để chọn checkpoint/ngưỡng."
            ),
            "",
        ]
    )
    _write(run_dir / "benchmark_report.md", "\n".join(report).encode("utf-8"))


def train_head(
    run_dir: Path,
    entries: list[Entry],
    manifest_sha: str,
    commit: Callable[[], None],
    *,
    epochs: int = EPOCHS,
    device: str = "cpu",
    early_stopping_patience: int | None = None,
    manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Resume from the frozen-feature cache and export the protocol pilot benchmark."""
    if type(epochs) is not int or not 1 <= epochs <= 3:
        raise ValueError("Ishiki epochs must be an integer from 1 to 3")
    if early_stopping_patience is not None and (
        type(early_stopping_patience) is not int or early_stopping_patience < 1
    ):
        raise ValueError("Early stopping patience must be a positive integer or None")
    if device not in ("cpu", "cuda"):
        raise ValueError("Ishiki training device must be cpu or cuda")
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but is unavailable; refusing CPU fallback")
    if manifest_path is None:
        manifest_path = run_dir / "dataset_manifest.jsonl"
    if manifest_path.resolve().parent != run_dir.resolve():
        raise ValueError("Training manifest must be supplied inside its run directory")
    manifest_path = _run_manifest(run_dir, manifest_path.name)
    manifest_entries, actual_sha = load_shared_manifest(manifest_path)
    if actual_sha != manifest_sha or manifest_entries != entries:
        raise ValueError("Training manifest differs from the verified cohort")
    cache_path = run_dir / "features.npz"
    cache_hash = sha256(cache_path)
    gpu_report_path = run_dir / "gpu_report.json"
    gpu_report = (
        json.loads(gpu_report_path.read_text(encoding="utf-8")) if gpu_report_path.exists() else {}
    )
    if gpu_report and gpu_report.get("features_sha256") != cache_hash:
        raise ValueError("Ishiki feature cache differs from committed GPU extraction")
    index, features, baseline, latency = _read_cache(cache_path, entries)

    train = [entry for entry in entries if entry.split == "train"]
    val = [entry for entry in entries if entry.split == "validation"]
    train_rows = [index[entry.id, "raw"] for entry in train]
    val_rows = [index[entry.id, "raw"] for entry in val]
    val_y = [entry.target for entry in val]
    baseline_validation = ranking_metrics(val_y, baseline[val_rows].tolist())
    config = {
        "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "pretrained_checkpoint_sha256": CHECKPOINT_SHA256,
        "pretrained_config_sha256": CONFIG_SHA256,
        "adapter_revision": ADAPTER_REVISION,
        "preprocessing": PREPROCESSING_ID,
        "manifest_sha256": manifest_sha,
        "feature_cache_sha256": cache_hash,
        "epochs": epochs,
        "batch_size": BATCH_SIZE,
        "learning_rate": LEARNING_RATE,
        "optimizer": "Adam",
        "scheduler": None,
        "seed": SEED,
        "batches": (len(train_rows) + BATCH_SIZE - 1) // BATCH_SIZE,
        "trainable_parameters": FEATURE_COUNT + 1,
    }
    # Preserve identity of existing default pilot resumes; bind all nondefault options.
    if device != "cpu":
        config["device"] = device
    if early_stopping_patience is not None:
        config["early_stopping_patience"] = early_stopping_patience
    if manifest_path.name != "dataset_manifest.jsonl":
        config["manifest_filename"] = manifest_path.name
    _write_json(run_dir / "run_config.json", config)
    best, progress = _fit(
        run_dir,
        config,
        features[train_rows],
        torch.tensor([entry.target for entry in train], dtype=torch.float32),
        features[val_rows],
        val_y,
        commit,
    )
    destination = run_dir / "best_checkpoint"
    if destination.exists():
        artifact = _load_head_info(destination)
        if any(artifact.get(key) != value for key, value in config.items()):
            raise ValueError("Best checkpoint provenance differs from run config")
        reloaded = load_artifact(destination, artifact["checkpoint_sha256"])
        if reloaded.keys() != best.keys() or any(
            not torch.equal(reloaded[key], value) for key, value in best.items()
        ):
            raise ValueError("Best checkpoint does not match the resumed validation winner")
    else:
        probe = torch.stack((best["mean"], best["mean"] + best["scale"]))
        artifact = save_artifact(
            destination,
            best,
            {
                **config,
                "best_validation": progress["best_validation"],
                "reload_probe": {
                    "features": probe.tolist(),
                    "scores": _score(best, probe).tolist(),
                },
            },
        )
    commit()

    _score(best, features[:BATCH_SIZE])  # Warm up the exported CPU head before timing.
    started = time.perf_counter()
    head_scores = _score(best, features).tolist()
    head_ms_per_row = (time.perf_counter() - started) * 1000 / len(features)
    baseline_scores_file = run_dir / "baseline_predictions.jsonl"
    head_scores_file = run_dir / "predictions.jsonl"
    _prediction_file(
        baseline_scores_file,
        entries,
        index,
        baseline,
        latency,
        manifest_sha,
        CHECKPOINT_SHA256,
        adapted=False,
        gpu_report=gpu_report,
    )
    _prediction_file(
        head_scores_file,
        entries,
        index,
        head_scores,
        latency + head_ms_per_row,
        manifest_sha,
        artifact["checkpoint_sha256"],
        adapted=True,
        gpu_report=gpu_report,
    )
    head_validation = progress["best_validation"]
    # Full exact cache coverage is checked first. Only validation rankings assess model promise.
    validation_promising = bool(
        head_validation["roc_auc"] > 0.5 + 1e-9
        and head_validation["roc_auc"] > baseline_validation["roc_auc"] + 1e-9
    )
    selected_model = "linear_head" if validation_promising else "pretrained_baseline"
    reports = {
        "baseline": evaluate(manifest_path, baseline_scores_file),
        "head": evaluate(manifest_path, head_scores_file),
    }
    selected_report = reports["head" if selected_model == "linear_head" else "baseline"]
    metrics = {
        **reports,
        "baseline_validation": baseline_validation,
        "head_validation": head_validation,
        "validation_promising": validation_promising,
        "selected_model": selected_model,
        "coverage_complete": True,
        "head_cpu_batch_ms_per_row": head_ms_per_row,
        "training_seconds": progress["seconds"],
        "training_samples_per_second": len(train) * progress["epoch"]
        / max(progress["seconds"], 1e-9),
        "training_device": device,
        "training_device_name": torch.cuda.get_device_name() if device == "cuda" else "CPU",
        "actual_epochs": progress["epoch"],
        "stopping_reason": progress.get("stopping_reason", "max_epochs"),
        "latency_measurement_scope": LATENCY_SCOPE,
        "gpu_extraction": gpu_report or None,
    }
    _write_json(
        run_dir / "threshold.json",
        {
            "selected_model": selected_model,
            "threshold": selected_report["threshold"],
            "score_direction": SCORE_DIRECTION,
            "source": "calibration/raw only",
            "manifest_sha256": manifest_sha,
            "checkpoint_sha256": selected_report["provenance"]["checkpoint_sha256"],
            "head_checkpoint_sha256": artifact["checkpoint_sha256"],
            "false_alarm_target": selected_report["calibration_false_alarm_target"],
        },
    )
    _write_json(run_dir / "metrics.json", metrics)
    _write_json(
        run_dir / "preprocessing.json",
        {
            "id": PREPROCESSING_ID,
            "sample_rate": SAMPLE_RATE,
            "window_samples": WINDOW_SAMPLES,
            "input": "mono float32 waveform",
            "base_features": FEATURE_COUNT,
            "standardization": "train-only mean and scale in best_checkpoint/model.safetensors",
        },
    )
    requirements = "\n".join(
        f"{package}=={version(package).split('+')[0]}"
        for package in ("numpy", "torch", "safetensors")
    )
    _write(run_dir / "requirements.txt", (requirements + "\n").encode("utf-8"))
    _write(run_dir / "inference.py", _INFERENCE.encode("utf-8"))
    _report(run_dir, metrics, progress["history"])
    commit()
    return {
        "checkpoint_sha256": artifact["checkpoint_sha256"],
        "epoch": progress["epoch"],
        "global_step": progress["global_step"],
        "baseline_validation": baseline_validation,
        "head_validation": head_validation,
        "validation_promising": validation_promising,
        "selected_model": selected_model,
        "coverage_complete": True,
        "training_seconds": progress["seconds"],
        "training_device": device,
        "actual_epochs": progress["epoch"],
        "stopping_reason": progress.get("stopping_reason", "max_epochs"),
    }


def _load_head_info(destination: Path) -> dict[str, Any]:
    with (destination / "artifact.json").open("rb") as stream:
        raw = stream.read(256 * 1024 + 1)
    if len(raw) > 256 * 1024:
        raise ValueError("Ishiki artifact metadata exceeds the size limit")
    info = json.loads(raw)
    if not isinstance(info, dict) or (
        info.get("model_id") != MODEL_ID
        or info.get("model_revision") != MODEL_REVISION
        or info.get("pretrained_checkpoint_sha256") != CHECKPOINT_SHA256
        or info.get("pretrained_config_sha256") != CONFIG_SHA256
        or info.get("adapter_revision") != ADAPTER_REVISION
        or info.get("preprocessing") != PREPROCESSING_ID
    ):
        raise ValueError("Ishiki artifact model or preprocessing differs from the adapter")
    return info


def verify_head(run_dir: Path) -> dict[str, Any]:
    """Load the exported artifact in a fresh process and replay a deterministic score probe."""
    destination = run_dir / "best_checkpoint"
    info = _load_head_info(destination)
    state = load_artifact(destination, info["checkpoint_sha256"])
    _validate_head(state)
    threshold = json.loads((run_dir / "threshold.json").read_text(encoding="utf-8"))
    selected_hashes = {
        "linear_head": info["checkpoint_sha256"],
        "pretrained_baseline": CHECKPOINT_SHA256,
    }
    selected_hash = selected_hashes.get(threshold.get("selected_model"))
    if (
        selected_hash is None
        or threshold.get("checkpoint_sha256") != selected_hash
        or threshold.get("head_checkpoint_sha256") != info["checkpoint_sha256"]
        or threshold.get("manifest_sha256") != info["manifest_sha256"]
        or threshold.get("score_direction") != SCORE_DIRECTION
        or info["manifest_sha256"]
        != sha256(_run_manifest(run_dir, info.get("manifest_filename", "dataset_manifest.jsonl")))
    ):
        raise ValueError("Ishiki threshold, cohort and checkpoint provenance do not match")
    probe = info["reload_probe"]
    features = torch.tensor(probe["features"], dtype=torch.float32)
    expected = torch.tensor(probe["scores"], dtype=torch.float32)
    if (
        features.shape != (2, FEATURE_COUNT)
        or expected.shape != (2,)
        or not torch.allclose(_score(state, features), expected, rtol=1e-6, atol=1e-6)
    ):
        raise ValueError("Ishiki checkpoint reload changed probe scores")
    return {"status": "PASS", "checkpoint_sha256": info["checkpoint_sha256"], "probe_rows": 2}


_INFERENCE = '''"""Score preprocessed input with the validation-selected Ishiki variant."""
import json
from pathlib import Path

import torch

from app.modules.voice_scam.benchmarking.ishiki.adapter import (
    CHECKPOINT_SHA256, load_compact, prepare_waveform,
)
from app.modules.voice_scam.benchmarking.training import load_artifact


def load_scorer(compact_checkpoint: Path, head_sha256: str, *, device: str = "cpu"):
    """Load once and return a scorer for mono 16 kHz audio."""
    root = Path(__file__).resolve().parent
    selected = json.loads((root / "threshold.json").read_text(encoding="utf-8"))
    expected_hashes = {"linear_head": head_sha256, "pretrained_baseline": CHECKPOINT_SHA256}
    mode = selected["selected_model"]
    if mode not in expected_hashes or selected["checkpoint_sha256"] != expected_hashes[mode]:
        raise ValueError("Ishiki selection and checkpoint do not match")
    detector = load_compact(compact_checkpoint, device)
    state = load_artifact(root / "best_checkpoint", head_sha256) if mode == "linear_head" else {}
    state = {name: value.to(device) for name, value in state.items()}

    @torch.inference_mode()
    def score_waveform(waveform_16khz: torch.Tensor) -> float:
        features = detector.features(prepare_waveform(waveform_16khz).unsqueeze(0).to(device))
        if mode == "pretrained_baseline":
            return float(detector.baseline(features).item())
        standardized = (features - state["mean"]) / state["scale"]
        score = torch.nn.functional.linear(standardized, state["weight"], state["bias"])
        return float(score.item())  # Raw higher-is-spoof margin.

    return score_waveform
'''
