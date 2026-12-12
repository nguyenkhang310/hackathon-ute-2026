"""Warm-start the frozen head on the verified full train partition."""

import json
import math
import time

import torch

from ..benchmarking.metrics import calibrate, operating_metrics, ranking_metrics
from ..benchmarking.score_manifest import DEFAULT_MAX_FALSE_ALARM
from .experiment import read_sample
from .frozen import FEATURE_REVISION, FrozenEncoder, cache_batches
from .full_cohort import load_full_cohort
from .pilot_cached import DeadlineReached, artifact, fit, validation
from .run_state import GPU_COMPUTE_RATE, Progress, atomic_json, read_json
from .spec import ADAPTER_REVISION, MODEL_ID, PREPROCESSING


@torch.no_grad()
def scores(head, x, native_labels):
    logits = head(x)
    return (native_labels == 0).long().tolist(), (logits[:, 0] - logits[:, 1]).tolist()


def metrics(y, score, threshold):
    result = operating_metrics(y, score, threshold)
    tp, fp, fn = (result[key] for key in ("true_positive", "false_positive", "false_negative"))
    return {
        **result,
        **ranking_metrics(y, score),
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn),
        "f1": 2 * tp / (2 * tp + fp + fn),
        "coverage": 1.0,
    }


def train_full(root, output, sha, pilot_id, cutoff, epochs, commit):
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable for full training")
    if epochs not in (1, 2, 3):
        raise ValueError("Full training supports up to three epochs")
    torch.set_num_threads(2)
    started = time.perf_counter()

    def check_time():
        if time.time() >= cutoff:
            raise DeadlineReached("Full GPU stage exceeded its authorized wall time")

    data_manifest = root / "vsasv-full-v1" / sha
    rows, pilot_ids, receipt = load_full_cohort(data_manifest, sha)
    pilot_parent = receipt.get("parent_manifest_sha256", sha)
    audio_root = receipt.get("audio_root_manifest_sha256", sha)
    if audio_root != pilot_parent or (
        pilot_parent != sha
        and read_json(data_manifest / "dataset_info.json").get("parent_manifest_sha256")
        != pilot_parent
    ):
        raise ValueError("Audio root differs from the verified parent manifest")
    data = root / "vsasv-full-v1" / audio_root
    pilot_root = root / "vsasv-shared-v1"
    pilot_artifact = root / "wav2vec2/artifacts/wav2vec2" / pilot_id / "best_checkpoint"
    source = read_json(pilot_artifact / "artifact.json")
    if source["manifest_sha256"] != pilot_parent or source["feature_revision"] != FEATURE_REVISION:
        raise ValueError("Pilot warm-start provenance differs from the planned full run")
    output.mkdir(parents=True, exist_ok=True)
    config = {
        "model_revision": source["model_revision"],
        "source_manifest_sha256": sha,
        "audio_receipt_sha256": receipt["audio_receipt_sha256"],
        "feature_revision": FEATURE_REVISION,
        "epochs": epochs,
        "effective_batch": 32,
        "feature_microbatch": 8,
        "learning_rate": 3e-4,
        "warm_start_sha256": source["checkpoint_sha256"],
    }
    config_path = output / "run_config.json"
    if config_path.exists() and read_json(config_path) != config:
        raise ValueError("Recovery run was configured for different data or training parameters")
    atomic_json(config_path, config)
    atomic_json(output / "preprocessing.json", PREPROCESSING)
    gpu = torch.cuda.get_device_name()
    progress = Progress(output / "progress.json", commit, {"manifest_sha256": sha, "device": gpu})
    progress.emit("FULL_PREFLIGHT", total_samples=50000)
    adapter = FrozenEncoder(root / "wav2vec2/upstream", "cuda", bf16=torch.cuda.is_bf16_supported())
    adapter.restore(pilot_artifact, source["checkpoint_sha256"])
    adapter.freeze_backbone()
    head = torch.nn.Sequential(adapter.model.projector, adapter.model.classifier)
    validation_rows = [row for row in rows if row.split == "validation"]
    probes = [read_sample(data, row) for row in validation_rows[:4]]
    parity = adapter.check_parity(probes)
    banks, timings, cohort_order = {}, {}, {}

    for split in ("train", "validation", "calibration"):
        check_time()
        selection = [row for row in rows if row.split == split]
        already = [row for row in selection if row.id in pilot_ids]
        extra = [row for row in selection if row.id not in pilot_ids]
        progress.emit(f"FULL_FEATURES_{split.upper()}", total_samples=len(selection))
        outputs, stats = [], []

        for section, audio_root in ((already, pilot_root), (extra, data)):
            if not section:
                continue

            def notify(done, total, seconds, name=split):
                check_time()
                progress.emit(
                    f"FULL_FEATURES_{name.upper()}",
                    force=False,
                    samples_processed=done,
                    total_samples=total,
                    samples_per_second=done / seconds,
                )

            features, targets, stats_one = cache_batches(
                adapter,
                audio_root,
                section,
                root / "wav2vec2/features",
                8,
                commit,
                notify,
            )
            outputs.append((features, targets))
            stats.append(stats_one)
        banks[split] = tuple(
            torch.cat(group).to(adapter.device) for group in zip(*outputs, strict=True)
        )
        timings[split] = stats
        cohort_order[split] = already + extra

    baseline = validation(head, *banks["validation"])
    state = fit(
        head,
        *banks["train"],
        *banks["validation"],
        config,
        output / "recovery",
        progress,
        commit,
        check_time,
        training_stage="FULL_TRAINING",
    )
    metadata = {
        "model_id": MODEL_ID,
        "model_revision": adapter.revision,
        "adapter_revision": ADAPTER_REVISION,
        "manifest_sha256": sha,
        "audio_receipt_sha256": receipt["audio_receipt_sha256"],
        "preprocessing": "../preprocessing.json",
        "purpose": "FULL_DEVELOPMENT",
        "feature_revision": FEATURE_REVISION,
        "status": "unvalidated",
    }
    latest = artifact(adapter, output / "latest_checkpoint", {**metadata, "epoch": state["epoch"]})
    head.load_state_dict(state["best_head"])
    best = artifact(
        adapter, output / "best_checkpoint", {**metadata, "epoch": state["best"]["epoch"]}
    )
    reference = [adapter.spoof_score(sample) for sample in probes]
    adapter.restore(output / "best_checkpoint", best["checkpoint_sha256"])
    reloaded = [adapter.spoof_score(sample) for sample in probes]
    if any(
        not math.isclose(a, b, rel_tol=1e-5, abs_tol=1e-5)
        for a, b in zip(reference, reloaded, strict=True)
    ):
        raise RuntimeError("Full checkpoint changed scores after reload")
    progress.emit("FULL_CALIBRATION")
    y_cal, s_cal = scores(head, *banks["calibration"])
    threshold = calibrate(y_cal, s_cal, DEFAULT_MAX_FALSE_ALARM)
    threshold_info = {
        "threshold": threshold,
        "score_direction": "higher_is_spoof",
        "source": "full/calibration/raw",
        "checkpoint_sha256": best["checkpoint_sha256"],
        "manifest_sha256": sha,
        "audio_receipt_sha256": receipt["audio_receipt_sha256"],
    }
    atomic_json(output / "threshold.json", threshold_info)
    y_dev, s_dev = scores(head, *banks["validation"])
    attack_report = {}
    for attack in ("voice_conversion", "adversarial_attack", "replay"):
        subset = [
            (target, score)
            for row, target, score in zip(cohort_order["validation"], y_dev, s_dev, strict=True)
            if target == 0 or row.attack_type == attack
        ]
        targets, values = zip(*subset, strict=True)
        if set(targets) == {0, 1}:
            attack_report[attack] = metrics(list(targets), list(values), threshold)
    with (output / "development-predictions.jsonl").open("w", encoding="utf-8") as stream:
        for split, margins in (("validation", s_dev), ("calibration", s_cal)):
            for row, margin in zip(cohort_order[split], margins, strict=True):
                stream.write(json.dumps({"id": row.id, "split": split, "score": margin}) + "\n")
    seconds = time.perf_counter() - started
    report = {
        "status": "COMPLETED_FULL_TRAINING",
        "gpu": gpu,
        "gpu_function_seconds": seconds,
        "estimated_compute_usd": seconds * GPU_COMPUTE_RATE,
        "audio_integrity": receipt,
        "best_checkpoint": best,
        "latest_checkpoint": latest,
        "threshold": threshold_info,
        "training_epochs": state["logs"],
        "warm_start_validation": baseline,
        "validation": state["best"],
        "validation_raw": metrics(y_dev, s_dev, threshold),
        "validation_by_attack": attack_report,
        "calibration_raw": metrics(y_cal, s_cal, threshold),
        "feature_profile": timings,
        "parity": parity,
        "strict_reload_probes": len(reference),
        "final_test": {"status": "HELD_OUT", "integrity_verified": 7500, "scored": 0},
    }
    atomic_json(output / "metrics.json", report)
    progress.emit(
        "FINISHED",
        report["status"],
        commit_epoch=state["best"]["epoch"],
        estimated_cost_usd=report["estimated_compute_usd"],
    )
    return {"status": report["status"], "artifact_path": str(output.relative_to(root))}
