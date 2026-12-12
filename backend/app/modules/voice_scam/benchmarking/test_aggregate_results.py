"""Offline protocol, coverage and report tests; no model/GPU dependencies."""

import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

from . import aggregate_results as aggregator
from .manifest import REQUIRED


@pytest.fixture()
def cohort(tmp_path):
    manifest = tmp_path / "manifest.csv"
    rows = []
    for split in ("train", "validation", "calibration", "test"):
        for label in ("bonafide", "spoof"):
            sample_id = f"{split}-{label}"
            rows.append({
                "id": sample_id, "path": sample_id + ".wav", "label": label,
                "split": split, "speaker_id": sample_id, "origin_id": sample_id,
                "sha256": hashlib.sha256(sample_id.encode()).hexdigest(),
                "dataset": "synthetic/fixture", "revision": "fixture-v1",
                "attack_type": "voice_conversion" if label == "spoof" else "bonafide",
            })
    with manifest.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=sorted(REQUIRED | {"attack_type"}))
        writer.writeheader()
        writer.writerows(rows)
    header = {
        "type": "metadata", "schema_version": 2,
        "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "model_id": "fixture", "model_revision": "fixture-v1",
        "checkpoint_sha256": "a" * 64, "score_direction": "higher_is_spoof",
        "latency_scope": "warm_end_to_end",
    }
    predictions = []
    for row in rows:
        conditions = ("raw",) if row["split"] == "calibration" else (
            ("raw", "mp3_64k", "telephone") if row["split"] == "test" else ()
        )
        for condition in conditions:
            predictions.append({
                "id": row["id"], "condition": condition,
                "score": 0.9 if row["label"] == "spoof" else 0.1, "latency_ms": 3,
            })
    return manifest, header, predictions


def scores(path: Path, header, predictions):
    path.write_text("".join(json.dumps(row) + "\n" for row in [header, *predictions]),
                    encoding="utf-8")
    return path


def test_recomputed_metrics_missing_models_and_three_outputs(cohort, tmp_path):
    manifest, header, predictions = cohort
    source = scores(tmp_path / "ishiki.jsonl", header, predictions)
    report = aggregator.aggregate(manifest, {"ishiki": source})
    measured = report["models"]["ishiki"]["summary"]
    assert measured["voice_conversion_recall"] == measured["recall"] == measured["f1"] == 1
    assert measured["false_positive_rate"] == 0
    assert measured["model_size_bytes"] is None
    assert measured["cpu_latency_ms"] is None
    assert report["models"]["df_arena"] == {"status": "NOT_AVAILABLE"}
    assert report["dataset_revisions"] == ["fixture-v1"]
    assert report["evaluation_scope"] == "UNSPECIFIED"
    assert report["models"]["ishiki"]["evaluation"]["evaluation_scope"] == "UNSPECIFIED"
    output = tmp_path / "comparison"
    aggregator.write_comparison(report, output)
    assert {path.name for path in output.iterdir()} == {
        "comparison.csv", "comparison.json", "comparison_report.md",
    }
    assert json.loads((output / "comparison.json").read_text()) == report
    markdown = (output / "comparison_report.md").read_text(encoding="utf-8")
    assert "EER | AUC" in markdown and "MP3 recall / coverage" in markdown
    with pytest.raises(ValueError, match="already exists"):
        aggregator.write_comparison(report, output)


def test_failures_preserve_coverage_and_missing_rows_rejected(cohort, tmp_path):
    manifest, header, predictions = cohort
    predictions[-1].update(score=None, latency_ms=None)
    path = scores(tmp_path / "scores.jsonl", header, predictions)
    result = aggregator.aggregate(manifest, {"ishiki": path})["models"]["ishiki"]
    assert result["summary"]["telephone_coverage"] == 0.5
    assert result["evaluation"]["test"]["telephone"]["coverage_by_class"]["spoof"] == {
        "expected": 1, "scored": 0,
    }
    scores(path, header, predictions[:-1])
    with pytest.raises(ValueError, match="Missing score rows"):
        aggregator.aggregate(manifest, {"ishiki": path})


@pytest.mark.parametrize("change,match", [
    ("hash", "different manifest"), ("id", "Unexpected score sample"),
])
def test_foreign_cohort_rejected(cohort, tmp_path, change, match):
    manifest, header, predictions = cohort
    if change == "hash":
        header["manifest_sha256"] = "b" * 64
    else:
        predictions[-1]["id"] = "other-cohort-id"
    source = scores(tmp_path / "scores.jsonl", header, predictions)
    with pytest.raises(ValueError, match=match):
        aggregator.aggregate(manifest, {"ishiki": source})


def test_different_latency_scope_preserved_without_cpu_gpu_guess(cohort, tmp_path):
    manifest, header, predictions = cohort
    first = scores(tmp_path / "one.jsonl", header, predictions)
    header["latency_scope"] = "warm_preprocessed_batch"
    second = scores(tmp_path / "two.jsonl", header, predictions)
    report = aggregator.aggregate(manifest, {"ishiki": first, "df_arena": second})
    assert any("Different latency scopes" in warning for warning in report["warnings"])
    assert report["models"]["df_arena"]["summary"]["cpu_latency_ms"] is None


def test_different_score_direction_rejected(cohort, tmp_path):
    manifest, header, predictions = cohort
    first = scores(tmp_path / "one.jsonl", header, predictions)
    header.update(schema_version=1, score_direction="lower_is_spoof")
    for row in predictions:
        row["score"] *= -1
    second = scores(tmp_path / "two.jsonl", header, predictions)
    with pytest.raises(ValueError, match="Incomparable score directions"):
        aggregator.aggregate(manifest, {"ishiki": first, "df_arena": second})


def test_optional_measurement_requires_evidence(cohort, tmp_path):
    manifest, header, predictions = cohort
    source = scores(tmp_path / "one.jsonl", header, predictions)
    details = tmp_path / "details.json"
    measurement = {"value": 1.25, "evidence": "Modal run fixture, billed USD snapshot"}
    details.write_text(json.dumps({"training_cost_usd": measurement}))
    report = aggregator.aggregate(manifest, {"ishiki": source}, {"ishiki": details})
    assert report["models"]["ishiki"]["summary"]["training_cost_usd"] == measurement
    details.write_text(json.dumps({"training_cost_usd": {"value": 1.25}}))
    with pytest.raises(ValueError, match="measurement fields"):
        aggregator.aggregate(manifest, {"ishiki": source}, {"ishiki": details})


def test_cli_empty_model_slots_are_not_available(cohort, tmp_path, monkeypatch):
    manifest, _, _ = cohort
    output = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["aggregate_results", "--manifest", str(manifest),
                                    "--output-dir", str(output)])
    assert aggregator.main() == 0
    report = json.loads((output / "comparison.json").read_text())
    assert all(model["status"] == "NOT_AVAILABLE" for model in report["models"].values())


def test_scope_requires_explicit_declaration_and_does_not_optimize_final(cohort):
    report = aggregator.aggregate(cohort[0], {}, evaluation_scope="pilot_development")
    assert report["evaluation_scope"] == "pilot_development"
    with pytest.raises(ValueError, match="final-test selection is prohibited"):
        aggregator.aggregate(cohort[0], {}, evaluation_scope="final_test")


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.1, 1.1])
def test_invalid_calibration_target(cohort, value):
    with pytest.raises(ValueError, match="False alarm target"):
        aggregator.aggregate(cohort[0], {}, max_false_alarm=value)
