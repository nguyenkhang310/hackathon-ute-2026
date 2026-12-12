"""CPU integration checks for the real head trainer with synthetic frozen features."""

import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict

import numpy as np
import pytest
import torch

from app.modules.voice_scam.benchmarking import score_manifest
from app.modules.voice_scam.benchmarking.ishiki import train
from app.modules.voice_scam.benchmarking.training import load_artifact


@pytest.fixture()
def cohort(tmp_path):
    root = tmp_path / "run"
    root.mkdir()
    rows = []
    for partition, count in (
        ("train", 4),
        ("validation", 2),
        ("calibration", 2),
        ("evaluation", 2),
    ):
        for offset in range(count):
            index = len(rows)
            speaker = f"speaker-{index}"
            source_file = f"{speaker}/recording.wav"
            revision = "1" * 40
            sample_id = hashlib.sha256(
                f"synthetic/fixture@{revision}:{source_file}".encode()
            ).hexdigest()[:24]
            spoof = offset % 2 == 1
            rows.append(
                {
                    "protocol_version": "shipcode-vsasv-v2",
                    "dataset": "synthetic/fixture",
                    "dataset_revision": revision,
                    "source_shard": "data/fixture.parquet",
                    "source_sha256": "a" * 64,
                    "row_id": index,
                    "source_file": source_file,
                    "sample_id": sample_id,
                    "speaker_id": speaker,
                    "utt_type": "voice_conversion" if spoof else "bonafide",
                    "binary_label": "spoof" if spoof else "bonafide",
                    "partition": "validation" if partition == "evaluation" else partition,
                    "pilot_partition": partition,
                    "path": f"audio/{sample_id}.wav",
                    "audio_sha256": hashlib.sha256(source_file.encode()).hexdigest(),
                    "status": "VERIFIED",
                }
            )
    manifest = root / "dataset_manifest.jsonl"
    manifest.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    entries, digest = score_manifest.load_shared_manifest(manifest)
    targets = {(entry.id, "raw"): entry for entry in entries}
    targets.update(
        {(entry.id, condition): entry for entry, condition in score_manifest.score_targets(entries)}
    )
    features = np.array(
        [
            [
                (1 if entry.target else -1) * (1 + column / 20)
                for column in range(train.FEATURE_COUNT)
            ]
            for entry in targets.values()
        ],
        dtype=np.float32,
    )
    np.savez(
        root / "features.npz",
        ids=np.array([identity for identity, _ in targets]),
        conditions=np.array([condition for _, condition in targets]),
        features=features,
        baseline=np.array([float(entry.target) for entry in targets.values()], dtype=np.float32),
        latency_ms=np.ones(len(targets), dtype=np.float32),
    )
    return root, entries, digest


def test_train_exports_real_head_and_fresh_process_verifies_it(cohort):
    root, entries, digest = cohort
    commits = []
    result = train.train_head(root, entries, digest, lambda: commits.append(True))

    assert result["epoch"] == train.EPOCHS
    assert result["global_step"] == train.EPOCHS
    assert result["coverage_complete"] is True
    assert commits
    state = load_artifact(root / "best_checkpoint", result["checkpoint_sha256"])
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(train.SEED)
        initial = torch.nn.Linear(train.FEATURE_COUNT, 1)
    assert not torch.equal(state["weight"], initial.weight)
    with np.load(root / "features.npz", allow_pickle=False) as cache:
        expected_mean = torch.from_numpy(cache["features"][:4]).mean(dim=0)
    assert torch.equal(state["mean"], expected_mean)
    metrics = json.loads((root / "metrics.json").read_text())
    assert metrics["head"]["evaluation_scope"] == "pilot_development"
    assert metrics["head"]["full_test"]["status"] == "NOT_EVALUATED"
    assert all(item["coverage"] == 1 for item in metrics["head"]["test"].values())
    completed = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            "import json,sys; from pathlib import Path; "
            "from app.modules.voice_scam.benchmarking.ishiki.train import verify_head; "
            "print(json.dumps(verify_head(Path(sys.argv[1]))))",
            str(root),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        env=os.environ.copy(),
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    verification = json.loads(completed.stdout)
    assert verification == {
        "status": "PASS",
        "checkpoint_sha256": result["checkpoint_sha256"],
        "probe_rows": 2,
    }


def test_verify_head_rejects_corrupted_checkpoint(cohort):
    root, entries, digest = cohort
    train.train_head(root, entries, digest, lambda: None)
    checkpoint = root / "best_checkpoint" / "model.safetensors"
    data = bytearray(checkpoint.read_bytes())
    data[-1] ^= 1
    checkpoint.write_bytes(data)

    with pytest.raises(ValueError, match="checkpoint SHA-256 mismatch"):
        train.verify_head(root)


def test_mid_epoch_resume_matches_continuous_training(cohort, monkeypatch):
    root, entries, digest = cohort
    resumed_root = root.with_name("resumed")
    shutil.copytree(root, resumed_root)
    monkeypatch.setattr(train, "BATCH_SIZE", 2)
    monkeypatch.setattr(train, "CHECKPOINT_INTERVAL", 1)
    continuous = train.train_head(root, entries, digest, lambda: None)

    def interrupt_after_checkpoint():
        raise RuntimeError("simulated interruption after committed checkpoint")

    with pytest.raises(RuntimeError, match="simulated interruption"):
        train.train_head(resumed_root, entries, digest, interrupt_after_checkpoint)
    assert (resumed_root / "latest_checkpoint" / "state.safetensors").exists()
    assert not (resumed_root / "best_checkpoint").exists()
    resumed = train.train_head(resumed_root, entries, digest, lambda: None)

    assert continuous["global_step"] == resumed["global_step"] == 4
    assert continuous["checkpoint_sha256"] == resumed["checkpoint_sha256"]
    assert continuous["head_validation"] == resumed["head_validation"]
    assert train.verify_head(resumed_root)["checkpoint_sha256"] == resumed["checkpoint_sha256"]


@pytest.mark.parametrize("epochs", [1, 3])
def test_configured_epoch_count_is_used_and_bound_to_resume(cohort, epochs):
    root, entries, digest = cohort
    result = train.train_head(root, entries, digest, lambda: None, epochs=epochs)
    assert result["epoch"] == result["actual_epochs"] == epochs
    assert result["global_step"] == epochs
    assert result["training_device"] == "cpu"
    assert result["stopping_reason"] == "max_epochs"
    assert train.verify_head(root)["checkpoint_sha256"] == result["checkpoint_sha256"]
    with pytest.raises(ValueError, match="different run"):
        train.train_head(root, entries, digest, lambda: None, epochs=2)


@pytest.mark.parametrize(
    "options, message",
    [
        ({"epochs": 0}, "epochs"),
        ({"epochs": 4}, "epochs"),
        ({"epochs": True}, "epochs"),
        ({"epochs": 1.5}, "epochs"),
        ({"early_stopping_patience": 0}, "patience"),
        ({"early_stopping_patience": True}, "patience"),
        ({"device": "mps"}, "device"),
    ],
)
def test_invalid_training_options_are_rejected_before_writing(cohort, options, message):
    root, entries, digest = cohort
    with pytest.raises(ValueError, match=message):
        train.train_head(root, entries, digest, lambda: None, **options)
    assert not (root / "run_config.json").exists()


def test_requested_cuda_has_no_silent_cpu_fallback(cohort, monkeypatch):
    root, entries, digest = cohort
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(RuntimeError, match="refusing CPU fallback"):
        train.train_head(root, entries, digest, lambda: None, device="cuda")
    assert not (root / "run_config.json").exists()


def test_early_stopping_uses_validation_and_remains_stopped_on_resume(cohort, monkeypatch):
    root, entries, digest = cohort
    real_ranking_metrics = train.ranking_metrics

    def constant_validation_auc(labels, scores):
        return {**real_ranking_metrics(labels, scores), "roc_auc": 0.5}

    monkeypatch.setattr(train, "ranking_metrics", constant_validation_auc)
    options = {"epochs": 3, "early_stopping_patience": 1}
    result = train.train_head(root, entries, digest, lambda: None, **options)
    assert result["epoch"] == result["global_step"] == 2
    assert result["stopping_reason"] == "early_stopping_validation_auc"
    resumed = train.train_head(root, entries, digest, lambda: None, **options)
    assert resumed["epoch"] == resumed["global_step"] == 2
    assert resumed["checkpoint_sha256"] == result["checkpoint_sha256"]
    with pytest.raises(ValueError, match="different run"):
        train.train_head(root, entries, digest, lambda: None, epochs=3)


def test_derived_csv_manifest_is_bound_to_checkpoint_reload_and_report(cohort):
    root, entries, _ = cohort
    manifest = root / "full_manifest.csv"
    rows = [asdict(entry) for entry in entries]
    with manifest.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    derived_entries, digest = score_manifest.load_shared_manifest(manifest)
    assert derived_entries == entries
    result = train.train_head(
        root, entries, digest, lambda: None, epochs=1, manifest_path=manifest
    )
    info = json.loads((root / "best_checkpoint/artifact.json").read_text())
    assert info["manifest_filename"] == "full_manifest.csv"
    assert info["manifest_sha256"] == digest
    assert train.verify_head(root)["checkpoint_sha256"] == result["checkpoint_sha256"]
    metrics = json.loads((root / "metrics.json").read_text())
    assert metrics["head"]["evaluation_scope"] == "manifest_test"
    report = (root / "benchmark_report.md").read_text(encoding="utf-8")
    assert "Manifest test" in report
    assert "Final test chung chưa chạy" not in report
    manifest.write_bytes(manifest.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="provenance do not match"):
        train.verify_head(root)


def test_manifest_outside_run_directory_is_refused(cohort):
    root, entries, digest = cohort
    outside = root.parent / "full_manifest.csv"
    shutil.copyfile(root / "dataset_manifest.jsonl", outside)
    with pytest.raises(ValueError, match="inside its run directory"):
        train.train_head(root, entries, digest, lambda: None, manifest_path=outside)
    assert not (root / "run_config.json").exists()


def test_reload_refuses_manifest_path_escape_in_artifact_metadata(cohort):
    root, entries, digest = cohort
    train.train_head(root, entries, digest, lambda: None, epochs=1)
    artifact = root / "best_checkpoint/artifact.json"
    info = json.loads(artifact.read_text())
    info["manifest_filename"] = "../dataset_manifest.jsonl"
    artifact.write_text(json.dumps(info), encoding="utf-8")
    with pytest.raises(ValueError, match="safe CSV/JSONL basename"):
        train.verify_head(root)
