"""Synthetic, offline checks for the shared Voice comparison protocol."""

import csv
import hashlib
import json
import math
import shutil
import sys
import wave
from array import array
from pathlib import Path

import pytest

from app.modules.voice_scam.benchmarking import score_manifest
from app.modules.voice_scam.benchmarking.manifest import REQUIRED


def write_manifest(path: Path, rows: list[dict[str, str]]) -> str:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=sorted(REQUIRED))
        writer.writeheader()
        writer.writerows(rows)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_scores(path, header, rows):
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in [header, *rows]),
        encoding="utf-8",
    )


@pytest.fixture()
def comparison(tmp_path):
    manifest = tmp_path / "manifest.csv"
    score_file = tmp_path / "scores.jsonl"
    entries = []
    for split, count in (("train", 2), ("validation", 2), ("calibration", 2), ("test", 4)):
        for index in range(count):
            sample_id = f"{split}-{index}"
            entries.append(
                {
                    "id": sample_id,
                    "path": f"audio/{sample_id}.wav",
                    "label": "bonafide" if index % 2 == 0 else "spoof",
                    "split": split,
                    "speaker_id": f"speaker-{sample_id}",
                    "origin_id": f"source-{sample_id}",
                    "sha256": hashlib.sha256(sample_id.encode()).hexdigest(),
                    "dataset": "synthetic/fixture",
                    "revision": "test-fixtures",
                }
            )
    header = {
        "type": "metadata",
        "schema_version": 1,
        "manifest_sha256": write_manifest(manifest, entries),
        "model_id": "synthetic-model",
        "model_revision": "fixture-r1",
        "checkpoint_sha256": "a" * 64,
        "score_direction": "higher_is_spoof",
        "latency_scope": "warm_end_to_end",
    }
    scores = [
        {"id": "calibration-0", "condition": "raw", "score": 0.2, "latency_ms": 5},
        {"id": "calibration-1", "condition": "raw", "score": 0.8, "latency_ms": 5},
    ]
    for condition, values in (
        ("raw", [0.85, 0.85, 0.1, 0.7]),
        ("telephone", [0.05, 0.9, 0.1, 0.95]),
        ("mp3_64k", [0.05, 0.75, 0.1, None]),
    ):
        for index, value in enumerate(values):
            scores.append(
                {
                    "id": f"test-{index}",
                    "condition": condition,
                    "score": value,
                    "latency_ms": (index + 1) * 10 if value is not None else None,
                }
            )
    write_scores(score_file, header, scores)
    return manifest, score_file, entries, header, scores


def test_metrics_share_one_raw_calibration_threshold(comparison):
    manifest, score_file, _, _, _ = comparison
    report = score_manifest.evaluate(manifest, score_file)
    assert report["threshold_source"] == "calibration/raw only"
    assert report["threshold"] == 0.8
    assert report["calibration_false_alarm_target"] == 0.15
    assert report["calibration_raw"]["false_positive_rate"] == 0
    raw, telephone, mp3 = (report["test"][condition] for condition in score_manifest.CONDITIONS)

    assert raw["coverage"] == 1
    assert raw["precision"] == raw["recall"] == raw["f1"] == raw["false_positive_rate"] == 0.5
    assert raw["accuracy"] == raw["false_negative_rate"] == raw["miss_rate"] == 0.5
    assert raw["roc_auc"] == 0.625
    assert raw["eer"] == 0.5
    assert raw["latency_ms"] == {"p50": 25, "p95": 40, "successful_measurements": 4}
    assert telephone["f1"] == 1
    assert telephone["false_positive_rate"] == 0
    assert telephone["accuracy"] == 1 and telephone["false_negative_rate"] == 0
    assert mp3["coverage"] == 0.75
    assert mp3["coverage_by_class"]["spoof"] == {"expected": 2, "scored": 1}
    assert mp3["f1"] == mp3["recall"] == 0
    assert mp3["precision"] is None
    assert mp3["latency_ms"]["successful_measurements"] == 3
    assert raw["by_attack_type"]["replay"]["coverage_by_class"]["spoof"]["expected"] == 0
    assert raw["by_attack_type"]["replay"]["recall"] is None
    assert raw["by_attack_type"]["replay"]["false_negative_rate"] is None


def test_default_calibration_allows_fpr_up_to_15_percent(comparison):
    manifest, score_file, entries, header, scores = comparison
    template = next(row for row in entries if row["id"] == "calibration-0")
    for index in range(2, 9):
        sample_id = f"calibration-{index}"
        entries.append(
            {
                **template,
                "id": sample_id,
                "path": f"audio/{sample_id}.wav",
                "speaker_id": f"speaker-{sample_id}",
                "origin_id": f"source-{sample_id}",
                "sha256": hashlib.sha256(sample_id.encode()).hexdigest(),
            }
        )
        scores.append(
            {
                "id": sample_id,
                "condition": "raw",
                "score": 0.9 if index == 2 else 0.1,
                "latency_ms": 5,
            }
        )
    header["manifest_sha256"] = write_manifest(manifest, entries)
    write_scores(score_file, header, scores)

    default = score_manifest.evaluate(manifest, score_file)
    strict = score_manifest.evaluate(manifest, score_file, max_false_alarm=0.05)

    assert default["threshold"] == 0.8
    assert default["calibration_raw"]["false_positive_rate"] == 0.125
    assert default["calibration_raw"]["recall"] == 1
    assert default["test"]["raw"]["false_positive_rate"] == 0.5
    assert strict["threshold"] > 0.9
    assert strict["calibration_raw"]["false_positive_rate"] == 0


def test_lower_direction_is_declared_and_not_fit_to_test_labels(comparison):
    manifest, score_file, _, header, scores = comparison
    baseline = score_manifest.evaluate(manifest, score_file)
    for row in scores:
        if row["score"] is not None:
            row["score"] *= -1
    header["score_direction"] = "lower_is_spoof"
    write_scores(score_file, header, scores)
    assert score_manifest.evaluate(manifest, score_file)["test"] == baseline["test"]

    for row in scores:
        if row["id"].startswith("test-") and row["score"] is not None:
            row["score"] *= -1
    write_scores(score_file, header, scores)
    reversed_tests = score_manifest.evaluate(manifest, score_file)
    assert reversed_tests["threshold"] == baseline["threshold"]
    assert reversed_tests["test"]["telephone"]["roc_auc"] == 0
    assert reversed_tests["test"]["telephone"]["score_orientation_warning"] is True


def test_v2_requires_canonical_direction(comparison):
    manifest, score_file, _, header, scores = comparison
    header.update(schema_version=2, score_direction="lower_is_spoof")
    write_scores(score_file, header, scores)

    with pytest.raises(ValueError, match="v2 requires higher_is_spoof"):
        score_manifest.evaluate(manifest, score_file)


@pytest.mark.parametrize("version", [1, 2])
def test_optional_memory_metadata_is_reported_without_estimates(comparison, version):
    manifest, score_file, _, header, scores = comparison
    fields = {
        "peak_rss_bytes": 1_073_741_824,
        "peak_vram_bytes": None,
        "hardware": "Windows CPU",
        "memory_scope": "Process RSS during score export",
    }
    assert set(score_manifest.evaluate(manifest, score_file)["runtime"].values()) == {None}
    header.update(schema_version=version, **fields)
    write_scores(score_file, header, scores)

    report = score_manifest.evaluate(manifest, score_file)

    assert report["runtime"] == fields
    assert {field: report["provenance"][field] for field in fields} == fields


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("peak_rss_bytes", True, "Invalid peak memory bytes"),
        ("peak_vram_bytes", -1, "Invalid peak memory bytes"),
        ("peak_vram_bytes", 0.5, "Invalid peak memory bytes"),
        ("peak_vram_bytes", 2**53, "Invalid peak memory bytes"),
        ("hardware", "", "Invalid score hardware"),
        ("memory_scope", "process\nRSS", "Invalid score hardware"),
        ("estimated_memory", 20, "Invalid score metadata"),
    ],
)
def test_invalid_runtime_metadata_is_rejected(comparison, field, value, error):
    manifest, score_file, _, header, scores = comparison
    header.update(schema_version=2, **{field: value})
    write_scores(score_file, header, scores)

    with pytest.raises(ValueError, match=error):
        score_manifest.evaluate(manifest, score_file)


@pytest.mark.parametrize(
    "mode,error",
    [
        ("missing", "Missing score rows"),
        ("duplicate", "Duplicate score sample"),
        ("unknown-id", "Unexpected score sample"),
        ("train-id", "Unexpected score sample"),
        ("wrong-condition", "Unexpected score sample"),
        ("input-label", "Invalid score record"),
        ("nan", "Invalid numeric observation"),
        ("bool", "requires a numeric"),
        ("no-latency", "requires measured latency"),
    ],
)
def test_invalid_export_is_rejected(comparison, mode, error):
    manifest, score_file, _, header, scores = comparison
    if mode == "missing":
        scores.pop()
    elif mode == "duplicate":
        scores.append(dict(scores[-1]))
    elif mode == "unknown-id":
        scores[-1]["id"] = "unknown-row"
    elif mode == "train-id":
        scores[-1]["id"] = "train-0"
    elif mode == "wrong-condition":
        scores[0]["condition"] = "telephone"
    elif mode == "input-label":
        scores[-1]["label"] = "spoof"
    elif mode == "nan":
        scores[0]["score"] = float("nan")
    elif mode == "bool":
        scores[0]["score"] = True
    else:
        scores[0]["latency_ms"] = None
    write_scores(score_file, header, scores)
    with pytest.raises(ValueError, match=error):
        score_manifest.evaluate(manifest, score_file)


@pytest.mark.parametrize(
    "field,bad,error",
    [
        ("manifest_sha256", "b" * 64, "different manifest"),
        ("checkpoint_sha256", "missing", "Invalid score model metadata"),
        ("model_revision", "unversioned / latest", "Invalid score model metadata"),
        ("score_direction", "auto", "Invalid score model metadata"),
        ("schema_version", True, "Invalid score metadata"),
        ("latency_scope", "inference_only", "Invalid score metadata"),
    ],
)
def test_pinned_provenance_is_required(comparison, field, bad, error):
    manifest, score_file, _, header, scores = comparison
    header[field] = bad
    write_scores(score_file, header, scores)
    with pytest.raises(ValueError, match=error):
        score_manifest.evaluate(manifest, score_file)


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("scope", ["warm_end_to_end", "warm_preprocessed_batch"])
def test_load_scores_preserves_declared_latency_scope(comparison, version, scope):
    manifest, score_file, _, header, scores = comparison
    header.update(schema_version=version, latency_scope=scope)
    write_scores(score_file, header, scores)
    entries, manifest_hash = score_manifest.load_shared_manifest(manifest)

    metadata, observations, scores_hash = score_manifest.load_scores(
        score_file, entries, manifest_hash
    )

    assert metadata["latency_scope"] == scope
    assert observations["test-0", "raw"].latency_ms == 10
    assert scores_hash == hashlib.sha256(score_file.read_bytes()).hexdigest()


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize(
    "scope", ["inference_only", "", "WARM_END_TO_END", [], {}, True, False, None]
)
def test_load_scores_rejects_invalid_latency_scope(comparison, version, scope):
    manifest, score_file, _, header, scores = comparison
    header.update(schema_version=version, latency_scope=scope)
    write_scores(score_file, header, scores)
    entries, manifest_hash = score_manifest.load_shared_manifest(manifest)

    with pytest.raises(ValueError, match="Invalid score metadata"):
        score_manifest.load_scores(score_file, entries, manifest_hash)


@pytest.mark.parametrize("version", [1, 2])
def test_load_scores_requires_latency_scope(comparison, version):
    manifest, score_file, _, header, scores = comparison
    header["schema_version"] = version
    del header["latency_scope"]
    write_scores(score_file, header, scores)
    entries, manifest_hash = score_manifest.load_shared_manifest(manifest)

    with pytest.raises(ValueError, match="Invalid score metadata"):
        score_manifest.load_scores(score_file, entries, manifest_hash)


@pytest.mark.parametrize(
    "field,error",
    [("speaker_id", "Split leakage through speaker_id"), ("sha256", "Duplicate sha256")],
)
def test_manifest_rejects_cross_split_leakage(comparison, field, error):
    manifest, score_file, entries, header, scores = comparison
    entries[-1][field] = entries[0][field]
    header["manifest_sha256"] = write_manifest(manifest, entries)
    write_scores(score_file, header, scores)
    with pytest.raises(ValueError, match=error):
        score_manifest.evaluate(manifest, score_file)


def _dataset_row(entry, index, pilot_partition):
    revision = "1" * 40
    source_file = f"{entry['speaker_id']}/{index}.wav"
    identity = f"{entry['dataset']}@{revision}:{source_file}"
    sample_id = hashlib.sha256(identity.encode()).hexdigest()[:24]
    return {
        "protocol_version": "shipcode-vsasv-v2",
        "sample_id": sample_id,
        "path": f"audio/{sample_id}.wav",
        "audio_sha256": entry["sha256"] if pilot_partition else None,
        "speaker_id": entry["speaker_id"],
        "utt_type": entry.get("attack_type", "bonafide"),
        "binary_label": entry["label"],
        "partition": "validation" if pilot_partition == "evaluation" else entry["split"],
        "pilot_partition": pilot_partition,
        "dataset_revision": revision,
        "source_shard": "data/train-00000.parquet",
        "row_id": index,
        "source_file": source_file,
        "source_sha256": "e" * 64,
        "source_bytes": 64 * 1024**2,
        "status": "VERIFIED" if pilot_partition else "PROVISIONAL",
        "dataset": entry["dataset"],
        "origin_scope": "speaker_proxy",
    }


@pytest.fixture()
def v2_comparison(comparison):
    csv_manifest, score_file, entries, header, scores = comparison
    manifest = csv_manifest.with_name("dataset_manifest.jsonl")
    entries += [
        {
            **entries[-1],
            "id": "test-4",
            "speaker_id": "speaker-replay",
            "sha256": hashlib.sha256(b"replay test clip").hexdigest(),
        }
    ]
    attack_by_id = {"test-3": "adversarial_attack", "test-4": "replay"}
    rows = []
    for index, entry in enumerate(entries):
        attack = attack_by_id.get(entry["id"], "voice_conversion")
        entry["attack_type"] = attack if entry["label"] == "spoof" else "bonafide"
        pilot_partition = "evaluation" if entry["split"] == "test" else entry["split"]
        rows.append(_dataset_row(entry, index, pilot_partition))
    rows.append(_dataset_row({**entries[-1], "speaker_id": "speaker-full-test"}, len(rows), None))
    ids = {entry["id"]: row["sample_id"] for entry, row in zip(entries, rows[:-1], strict=True)}
    scores += [
        {"id": "test-4", "condition": condition, "score": 0.82, "latency_ms": 12}
        for condition in score_manifest.CONDITIONS
    ]
    for score in scores:
        score["id"] = ids[score["id"]]
    write_scores(manifest, rows[0], rows[1:])
    header["manifest_sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
    write_scores(score_file, header, scores)
    return manifest, score_file, rows, header, scores


def test_v2_scores_verified_pilot_only_and_groups_attack_types(v2_comparison):
    manifest, score_file, rows, _, _ = v2_comparison
    entries, manifest_hash = score_manifest.load_shared_manifest(manifest)
    assert {entry.id for entry in entries} == {row["sample_id"] for row in rows[:-1]}
    assert {entry.id for entry in entries if entry.split == "test"} == {
        row["sample_id"] for row in rows if row["pilot_partition"] == "evaluation"
    }
    report = score_manifest.evaluate(manifest, score_file)
    assert report["manifest_protocol"] == "shipcode-vsasv-v2"
    assert report["evaluation_scope"] == "pilot_development"
    assert report["full_test"]["status"] == "NOT_EVALUATED"
    assert report["provenance"]["manifest_sha256"] == manifest_hash
    assert report["threshold"] == 0.8
    raw = report["test"]["raw"]
    assert raw["expected"] == 5
    by_attack = raw["by_attack_type"]
    assert set(by_attack) == {"adversarial_attack", "voice_conversion", "replay"}
    assert by_attack["voice_conversion"]["recall"] == 1
    assert by_attack["adversarial_attack"]["recall"] == 0
    assert by_attack["replay"]["recall"] == 1
    assert by_attack["replay"]["roc_auc"] == 0.5
    for group in by_attack.values():
        assert group["coverage_by_class"]["bonafide"] == {"expected": 2, "scored": 2}
        assert group["false_positive_rate"] == 0.5

    unavailable = report["test"]["mp3_64k"]["by_attack_type"]["adversarial_attack"]
    assert unavailable["coverage_by_class"]["spoof"] == {"expected": 1, "scored": 0}
    assert unavailable["coverage"] == pytest.approx(2 / 3)
    assert unavailable["eer"] is unavailable["recall"] is None


def test_v2_refuses_scores_for_full_test_cohort(v2_comparison):
    manifest, score_file, rows, header, scores = v2_comparison
    scores.append({**scores[-1], "id": rows[-1]["sample_id"]})
    write_scores(score_file, header, scores)
    with pytest.raises(ValueError, match="Unexpected score sample"):
        score_manifest.evaluate(manifest, score_file)


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("protocol_version", "other-protocol", "provenance, split or taxonomy"),
        ("row_id", True, "provenance, split or taxonomy"),
        ("source_sha256", None, "manifest record fields"),
        ("audio_sha256", None, "Invalid audio checksum"),
        ("path", "../escape.wav", "audio path differs from provenance"),
        ("pilot_partition", [], "provenance, split or taxonomy"),
        ("binary_label", "bonafide", "provenance, split or taxonomy"),
        ("utt_type", "tts", "provenance, split or taxonomy"),
        ("partition", "test", "incompatible with full dataset split"),
    ],
)
def test_v2_rejects_invalid_protocol_record(v2_comparison, field, value, error):
    manifest, _, rows, _, _ = v2_comparison
    [replay] = (row for row in rows if row["utt_type"] == "replay" and row["pilot_partition"])
    replay[field] = value
    write_scores(manifest, rows[0], rows[1:])
    with pytest.raises(ValueError, match=error):
        score_manifest.load_shared_manifest(manifest)


@pytest.mark.parametrize(
    ("mode", "error"),
    [
        ("missing-field", "manifest record fields"),
        ("provisional-pilot", "All pilot samples must be VERIFIED"),
        ("duplicate-source", "Duplicate dataset source file or row"),
        ("duplicate-audio", "Duplicate dataset audio checksum"),
        ("full-leakage", "Full dataset split leakage through speaker_id"),
        ("pilot-leakage", "Split leakage through speaker_id"),
    ],
)
def test_v2_refuses_invalid_pilot_inventory(v2_comparison, mode, error):
    manifest, _, rows, _, _ = v2_comparison
    if mode == "missing-field":
        del rows[-1]["audio_sha256"]
    elif mode == "provisional-pilot":
        rows[0].update(status="PROVISIONAL", audio_sha256=None)
    elif mode == "duplicate-source":
        rows.append(dict(rows[0]))
    elif mode == "duplicate-audio":
        rows[2]["audio_sha256"] = rows[0]["audio_sha256"]
    elif mode == "full-leakage":
        rows[-1]["speaker_id"] = rows[0]["speaker_id"]
    else:
        validation = next(row for row in rows if row["pilot_partition"] == "validation")
        evaluation = next(row for row in rows if row["pilot_partition"] == "evaluation")
        evaluation["speaker_id"] = validation["speaker_id"]
    write_scores(manifest, rows[0], rows[1:])
    with pytest.raises(ValueError, match=error):
        score_manifest.load_shared_manifest(manifest)


def test_calibration_needs_both_successful_classes(comparison):
    manifest, score_file, _, header, scores = comparison
    scores[1]["score"] = None
    write_scores(score_file, header, scores)
    with pytest.raises(ValueError, match="calibration requires successful observations"):
        score_manifest.evaluate(manifest, score_file)


def test_test_condition_can_have_no_successful_spoofs(comparison):
    manifest, score_file, _, header, scores = comparison
    for row in scores:
        if row["condition"] == "raw" and row["id"] in {"test-1", "test-3"}:
            row["score"] = None
    write_scores(score_file, header, scores)
    report = score_manifest.evaluate(manifest, score_file)["test"]["raw"]
    assert report["coverage"] == 0.5
    assert report["coverage_by_class"]["spoof"]["scored"] == 0
    assert report["eer"] is None
    assert report["recall"] is None
    assert report["accuracy"] is report["false_negative_rate"] is None


def test_cli_writes_aggregate_report_and_refuses_overwrite(comparison, tmp_path, monkeypatch):
    manifest, score_file, _, _, _ = comparison
    output = tmp_path / "report.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "score_manifest",
            "--manifest",
            str(manifest),
            "--scores",
            str(score_file),
            "--output",
            str(output),
        ],
    )
    assert score_manifest.main() == 0
    original = output.read_bytes()
    report = json.loads(original)
    assert report["calibration_false_alarm_target"] == 0.15
    assert report["provenance"]["manifest_sha256"] == (
        hashlib.sha256(manifest.read_bytes()).hexdigest()
    )
    assert report["provenance"]["score_file_sha256"] == (
        hashlib.sha256(score_file.read_bytes()).hexdigest()
    )
    assert b"test-1" not in original
    with pytest.raises(SystemExit) as caught:
        score_manifest.main()
    assert caught.value.code == 2
    assert output.read_bytes() == original


def test_real_optional_baseline_exports_the_matched_score_matrix(comparison, tmp_path):
    from app.modules.voice_scam.assets import ROOT, WEIGHT_KEY

    pytest.importorskip("numpy")
    pytest.importorskip("torch")
    if not shutil.which("ffmpeg") or not (ROOT / WEIGHT_KEY).is_file():
        pytest.skip("Explicit local AASIST-L checkpoint and FFmpeg are required")
    manifest, score_file, entries, _, _ = comparison
    (tmp_path / "audio").mkdir()
    for index, entry in enumerate(entries):
        if entry["split"] not in {"calibration", "test"}:
            continue
        path = tmp_path / entry["path"]
        pcm = array(
            "h",
            (
                int(3600 * math.sin(2 * math.pi * (400 + index * 20) * sample / 16_000))
                for sample in range(16_000 * 3)
            ),
        )
        if sys.byteorder != "little":
            pcm.byteswap()
        with wave.open(str(path), "wb") as stream:
            stream.setparams((1, 2, 16_000, 0, "NONE", "PCM"))
            stream.writeframes(pcm.tobytes())
        entry["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    write_manifest(manifest, entries)
    header, *rows = score_manifest.baseline_scores(manifest, tmp_path)
    assert header["schema_version"] == 2 and header["score_direction"] == "higher_is_spoof"
    assert len(rows) == 14
    assert all(row["score"] is not None and row["latency_ms"] >= 0 for row in rows)
    write_scores(score_file, header, rows)
    report = score_manifest.evaluate(manifest, score_file)
    assert report["provenance"]["model_id"] == "aasist-l"
    assert all(group["coverage"] == 1 for group in report["test"].values())
