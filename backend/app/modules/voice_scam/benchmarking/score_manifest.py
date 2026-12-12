"""Compare offline model scores on one pinned, speaker-disjoint Voice manifest.

New training exports use score metadata schema v2 with higher-is-spoof margins.
Legacy v1 exports keep their declared orientation. Both may include measured
peak_rss_bytes and peak_vram_bytes, with hardware and memory_scope context.
"""

import argparse
import csv
import hashlib
import io
import json
import math
import re
import subprocess
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from .manifest import IDENTIFIER, OPTIONAL, REQUIRED, Entry, resolve_audio, validate_groups
from .metrics import calibrate, operating_metrics, ranking_metrics

CONDITIONS = ("raw", "telephone", "mp3_64k")
SPLITS = {"train", "validation", "calibration", "test"}
ATTACK_TYPES = ("voice_conversion", "adversarial_attack", "replay")
DATASET_PROTOCOL = "shipcode-vsasv-v2"
PILOT_FULL_PARTITION = {
    "train": "train",
    "validation": "validation",
    "calibration": "calibration",
    "evaluation": "validation",
}
SCORE_DIRECTIONS = {"higher_is_spoof", "lower_is_spoof"}
DEFAULT_MAX_FALSE_ALARM = 0.15
SHA256 = re.compile(r"[a-f0-9]{64}")
DATASET_RECORD_FIELDS = {
    "protocol_version",
    "sample_id",
    "path",
    "audio_sha256",
    "speaker_id",
    "utt_type",
    "binary_label",
    "partition",
    "pilot_partition",
    "dataset_revision",
    "source_shard",
    "row_id",
    "source_file",
    "source_sha256",
    "status",
    "dataset",
}
METADATA_FIELDS = {
    "type",
    "schema_version",
    "manifest_sha256",
    "model_id",
    "model_revision",
    "checkpoint_sha256",
    "score_direction",
    "latency_scope",
}
MEMORY_FIELDS = ("peak_rss_bytes", "peak_vram_bytes")
RUNTIME_DESCRIPTION_FIELDS = ("hardware", "memory_scope")
RUNTIME_FIELDS = (*MEMORY_FIELDS, *RUNTIME_DESCRIPTION_FIELDS)
SCORE_FIELDS = {"id", "condition", "score", "latency_ms"}


@dataclass(frozen=True)
class Observation:
    score: float | None
    latency_ms: float | None


def _read_bounded(path: Path, max_bytes: int) -> bytes:
    with path.open("rb") as stream:
        data = stream.read(max_bytes + 1)
    if not data or len(data) > max_bytes:
        raise ValueError("Input is empty or exceeds its size limit")
    return data


def _csv_entries(data: bytes) -> list[Entry]:
    reader = csv.DictReader(io.StringIO(data.decode("utf-8"), newline=""))
    fields = reader.fieldnames or []
    if (
        len(set(fields)) != len(fields)
        or not REQUIRED <= set(fields)
        or set(fields) - REQUIRED - OPTIONAL
    ):
        raise ValueError("Invalid shared manifest fields")
    entries: list[Entry] = []
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Malformed shared manifest row")
        entry = Entry(**{key: value.strip() for key, value in row.items()})
        if (
            entry.split not in SPLITS
            or entry.label not in {"bonafide", "spoof"}
            or not entry.path
            or not SHA256.fullmatch(entry.sha256)
        ):
            raise ValueError("Invalid shared manifest split, label, path or hash")
        for identity in (entry.id, entry.speaker_id, entry.origin_id, entry.revision):
            if not IDENTIFIER.fullmatch(identity):
                raise ValueError("Invalid shared manifest ID or revision")
        if entry.speaker_id.lower() in {"unknown", "none", "na"}:
            raise ValueError("Shared manifest requires known speaker IDs")
        if not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_.-]+)?", entry.dataset):
            raise ValueError("Invalid shared manifest dataset ID")
        if entry.split != "test" and entry.official_split.lower() in {
            "test",
            "eval",
            "evaluation",
        }:
            raise ValueError("Official test data belongs only in the test split")
        entries.append(entry)
    return entries


def _dataset_record(line: bytes) -> dict[str, Any]:
    record = _read_object(line)
    nullable = {"pilot_partition", "audio_sha256"}
    string_fields = DATASET_RECORD_FIELDS - nullable - {"row_id"}
    if not DATASET_RECORD_FIELDS <= record.keys() or any(
        not isinstance(record[key], str)
        or not record[key]
        or any(ord(char) < 32 for char in record[key])
        for key in string_fields
    ):
        raise ValueError("Invalid dataset manifest record fields")
    pilot = record["pilot_partition"]
    status = record["status"]
    audio_hash = record["audio_sha256"]
    if (
        record["protocol_version"] != DATASET_PROTOCOL
        or not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", record["dataset"])
        or not re.fullmatch(r"[a-f0-9]{40}", record["dataset_revision"])
        or not SHA256.fullmatch(record["source_sha256"])
        or type(record["row_id"]) is not int
        or record["row_id"] < 0
        or not IDENTIFIER.fullmatch(record["speaker_id"])
        or record["speaker_id"].lower() in {"unknown", "none", "na"}
        or record["partition"] not in SPLITS
        or (pilot is not None and (not isinstance(pilot, str) or pilot not in PILOT_FULL_PARTITION))
        or record["utt_type"] not in ("bonafide", *ATTACK_TYPES)
        or record["binary_label"] != ("bonafide" if record["utt_type"] == "bonafide" else "spoof")
    ):
        raise ValueError("Invalid dataset provenance, split or taxonomy")
    if status not in {"VERIFIED", "PROVISIONAL"} or (
        (not isinstance(audio_hash, str) or not SHA256.fullmatch(audio_hash))
        if status == "VERIFIED"
        else audio_hash is not None
    ):
        raise ValueError("Invalid audio checksum for dataset verification status")
    source = f"{record['dataset']}@{record['dataset_revision']}:{record['source_file']}"
    sample_id = hashlib.sha256(source.encode()).hexdigest()[:24]
    if record["sample_id"] != sample_id or record["path"] != f"audio/{sample_id}.wav":
        raise ValueError("Dataset sample identifier or audio path differs from provenance")
    return record


def _pilot_entries(data: bytes) -> list[Entry]:
    entries: list[Entry] = []
    inventory = None
    audio_hashes: set[str] = set()
    source_files: set[str] = set()
    source_rows: set[tuple[str, int]] = set()
    shard_hashes: dict[str, str] = {}
    speakers: dict[str, str] = {}
    for line in io.BytesIO(data):
        row = _dataset_record(line)
        dataset, revision = row["dataset"], row["dataset_revision"]
        source, shard, row_id = row["source_file"], row["source_shard"], row["row_id"]
        speaker, full = row["speaker_id"], row["partition"]
        if inventory is None:
            inventory = (dataset, revision)
        if inventory != (dataset, revision):
            raise ValueError("Dataset manifest mixes source revisions")
        if source in source_files or (shard, row_id) in source_rows:
            raise ValueError("Duplicate dataset source file or row")
        source_files.add(source)
        source_rows.add((shard, row_id))
        if shard_hashes.setdefault(shard, row["source_sha256"]) != row["source_sha256"]:
            raise ValueError("Inconsistent dataset source shard checksum")
        if speakers.setdefault(speaker, full) != full:
            raise ValueError("Full dataset split leakage through speaker_id")
        audio_hash = row["audio_sha256"]
        if audio_hash is not None:
            if audio_hash in audio_hashes:
                raise ValueError("Duplicate dataset audio checksum")
            audio_hashes.add(audio_hash)
        pilot = row["pilot_partition"]
        if pilot is None:
            continue
        if full != PILOT_FULL_PARTITION[pilot]:
            raise ValueError("Pilot partition is incompatible with full dataset split")
        if row["status"] != "VERIFIED":
            raise ValueError("All pilot samples must be VERIFIED before scoring")
        entries.append(
            Entry(
                id=row["sample_id"],
                path=row["path"],
                label=row["binary_label"],
                split="test" if pilot == "evaluation" else pilot,
                speaker_id=speaker,
                origin_id=speaker,
                sha256=audio_hash,
                dataset=dataset,
                revision=revision,
                attack_type=row["utt_type"],
                origin_scope="speaker_proxy",
            )
        )
    return entries


def load_shared_manifest(path: Path) -> tuple[list[Entry], str]:
    is_jsonl = path.suffix.lower() == ".jsonl"
    data = _read_bounded(path, (128 if is_jsonl else 16) * 1024 * 1024)
    entries = _pilot_entries(data) if is_jsonl else _csv_entries(data)
    labels_by_split: dict[str, set[str]] = {split: set() for split in SPLITS}
    for entry in entries:
        labels_by_split[entry.split].add(entry.label)
    if any(labels != {"bonafide", "spoof"} for labels in labels_by_split.values()):
        raise ValueError("Each split requires both bonafide and spoof rows")
    validate_groups(entries)
    return entries, hashlib.sha256(data).hexdigest()


def score_targets(entries: list[Entry]) -> Iterator[tuple[Entry, str]]:
    for entry in entries:
        if entry.split == "calibration":
            yield entry, "raw"
        elif entry.split == "test":
            for condition in CONDITIONS:
                yield entry, condition


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for field, value in pairs:
        if field in result:
            raise ValueError("Duplicate JSON field")
        result[field] = value
    return result


def _read_object(line: bytes) -> dict[str, Any]:
    if not line.strip() or len(line) > 4096:
        raise ValueError("Empty or oversized JSONL row")
    value = json.loads(line.decode("utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(value, dict):
        raise ValueError("Each JSONL row must be an object")
    return cast(dict[str, Any], value)


def _number(value: object, *, is_score: bool) -> float | None:
    if value is None:
        return None
    if type(value) not in {int, float}:
        raise ValueError("Observation requires a numeric score/latency or null")
    try:
        number = float(cast(int | float, value))
    except OverflowError:
        raise ValueError("Invalid numeric observation") from None
    if not math.isfinite(number) or (abs(number) > 1_000_000 if is_score else number < 0):
        raise ValueError("Invalid numeric observation")
    return number


def load_scores(
    path: Path,
    entries: list[Entry],
    manifest_hash: str,
) -> tuple[dict[str, Any], dict[tuple[str, str], Observation], str]:
    data = _read_bounded(path, 64 * 1024 * 1024)
    lines = iter(data.splitlines())
    metadata = _read_object(next(lines))
    if (
        not METADATA_FIELDS <= metadata.keys()
        or not metadata.keys() <= METADATA_FIELDS.union(RUNTIME_FIELDS)
        or metadata["type"] != "metadata"
        or type(metadata["schema_version"]) is not int
        or metadata["schema_version"] not in (1, 2)
        or not isinstance(metadata["latency_scope"], str)
        or metadata["latency_scope"] not in {"warm_end_to_end", "warm_preprocessed_batch"}
    ):
        raise ValueError("Invalid score metadata")
    if metadata["manifest_sha256"] != manifest_hash:
        raise ValueError("Score file belongs to a different manifest")
    for field in ("model_id", "model_revision", "checkpoint_sha256", "score_direction"):
        if not isinstance(metadata[field], str):
            raise ValueError("Invalid score model metadata")
    if (
        not IDENTIFIER.fullmatch(metadata["model_id"])
        or not IDENTIFIER.fullmatch(metadata["model_revision"])
        or not SHA256.fullmatch(metadata["checkpoint_sha256"])
        or metadata["score_direction"] not in SCORE_DIRECTIONS
    ):
        raise ValueError("Invalid score model metadata")
    if metadata["schema_version"] == 2 and metadata["score_direction"] != "higher_is_spoof":
        raise ValueError("Score schema v2 requires higher_is_spoof")
    for field in MEMORY_FIELDS:
        value = metadata.get(field)
        if value is not None and (type(value) is not int or not 0 <= value < 2**53):
            raise ValueError("Invalid peak memory bytes")
    for field in RUNTIME_DESCRIPTION_FIELDS:
        value = metadata.get(field)
        if value is not None and (
            not isinstance(value, str)
            or not 1 <= len(value.strip()) <= 160
            or not value.isprintable()
        ):
            raise ValueError("Invalid score hardware or memory scope")
    sign = 1 if metadata["score_direction"] == "higher_is_spoof" else -1
    expected = {(entry.id, condition) for entry, condition in score_targets(entries)}
    observations: dict[tuple[str, str], Observation] = {}
    for line in lines:
        record = _read_object(line)
        if set(record) != SCORE_FIELDS or any(
            not isinstance(record[field], str) for field in ("id", "condition")
        ):
            raise ValueError("Invalid score record")
        key = record["id"], record["condition"]
        if key not in expected:
            raise ValueError("Unexpected score sample or condition")
        if key in observations:
            raise ValueError("Duplicate score sample and condition")
        score = _number(record["score"], is_score=True)
        latency = _number(record["latency_ms"], is_score=False)
        if score is not None and latency is None:
            raise ValueError("A successful score requires measured latency")
        observations[key] = Observation(None if score is None else sign * score, latency)
    if expected != observations.keys():
        raise ValueError("Missing score rows; submit null scores for failed attempts")
    return metadata, observations, hashlib.sha256(data).hexdigest()


def _summarize(
    entries: list[Entry],
    condition: str,
    observations: dict[tuple[str, str], Observation],
    threshold: float,
) -> dict[str, Any]:
    rows = [(entry, observations[entry.id, condition]) for entry in entries]
    labels: list[int] = []
    scores: list[float] = []
    latency: list[float] = []
    coverage_by_class = {label: {"expected": 0, "scored": 0} for label in ("bonafide", "spoof")}
    for entry, observation in rows:
        coverage_by_class[entry.label]["expected"] += 1
        if observation.score is not None:
            coverage_by_class[entry.label]["scored"] += 1
            labels.append(entry.target)
            scores.append(observation.score)
            assert observation.latency_ms is not None
            latency.append(observation.latency_ms)
    latency.sort()
    middle = len(latency) // 2
    p50: float | None
    if len(latency) % 2:
        p50 = latency[middle]
    else:
        # Average without overflowing when both measured values are very large.
        p50 = latency[middle - 1] / 2 + latency[middle] / 2 if latency else None
    result: dict[str, Any] = {
        "expected": len(rows),
        "scored": len(scores),
        "unscored": len(rows) - len(scores),
        "coverage": len(scores) / len(rows),
        "coverage_by_class": coverage_by_class,
        "latency_ms": {
            "successful_measurements": len(latency),
            "p50": p50,
            "p95": latency[math.ceil(0.95 * len(latency)) - 1] if latency else None,
        },
        "precision": None,
        "recall": None,
        "f1": None,
        "accuracy": None,
        "false_positive_rate": None,
        "false_negative_rate": None,
        "eer": None,
        "roc_auc": None,
    }
    if set(labels) == {0, 1}:
        result.update(operating_metrics(labels, scores, threshold))
        result.update(ranking_metrics(labels, scores))
        tp = result["true_positive"]
        fp = result["false_positive"]
        fn = result["false_negative"]
        result.update(
            precision=tp / (tp + fp) if tp + fp else None,
            recall=tp / (tp + fn),
            f1=2 * tp / (2 * tp + fp + fn),
            false_positive_rate=result["false_alarm_rate"],
        )
    else:
        result["metrics_unavailable"] = "Need both classes among successfully scored files"
    return result


def evaluate(
    manifest: Path, scores: Path, max_false_alarm: float = DEFAULT_MAX_FALSE_ALARM
) -> dict[str, Any]:
    entries, manifest_hash = load_shared_manifest(manifest)
    meta, observations, scores_hash = load_scores(scores, entries, manifest_hash)
    calibration = [entry for entry in entries if entry.split == "calibration"]
    test = [entry for entry in entries if entry.split == "test"]
    labels, values = [], []
    for entry in calibration:
        observation = observations[entry.id, "raw"]
        if observation.score is not None:
            labels.append(entry.target)
            values.append(observation.score)
    if set(labels) != {0, 1}:
        raise ValueError("Raw calibration requires successful observations for both classes")
    threshold = calibrate(labels, values, max_false_alarm)
    attack_groups = {
        attack: [
            entry for entry in test if entry.label == "bonafide" or entry.attack_type == attack
        ]
        for attack in ATTACK_TYPES
    }
    is_pilot = manifest.suffix.lower() == ".jsonl"
    report = {
        "protocol": "shipcode-shared-voice-v1",
        "manifest_protocol": DATASET_PROTOCOL if is_pilot else "csv",
        "evaluation_scope": "pilot_development" if is_pilot else "manifest_test",
        "provenance": {**meta, "score_file_sha256": scores_hash},
        "runtime": {field: meta.get(field) for field in RUNTIME_FIELDS},
        "threshold": threshold,
        "threshold_source": "calibration/raw only",
        "threshold_score_direction": "higher_is_spoof",
        "calibration_false_alarm_target": max_false_alarm,
        "calibration_raw": _summarize(calibration, "raw", observations, threshold),
        "test": {
            condition: {
                **_summarize(test, condition, observations, threshold),
                "by_attack_type": {
                    attack: _summarize(group, condition, observations, threshold)
                    for attack, group in attack_groups.items()
                },
            }
            for condition in CONDITIONS
        },
        "limitations": [
            "Performance metrics cover successfully scored observations. Check class coverage.",
            "Latency covers successful warm attempts only; compare equivalent hardware and scope.",
            "Peak memory is exporter-reported; null indicates no measurement reported.",
            "Model metadata and codec transforms must match the agreed export protocol.",
            "Attack types use the same bonafide test set and pooled calibration threshold.",
        ],
    }
    if is_pilot:
        report["full_test"] = {
            "status": "NOT_EVALUATED",
            "reason": "Shared evaluator scores the verified pilot only; final test is held out.",
        }
    return report


def baseline_scores(manifest: Path, audio_root: Path) -> Iterator[dict[str, Any]]:
    """Export AASIST-L calibration/test observations from the local optional environment."""
    from ..assets import BASELINE_MODEL
    from ..local import LocalAasist, VoiceError, decode_audio
    from .evaluate import transform

    entries, manifest_hash = load_shared_manifest(manifest)
    targets = list(score_targets(entries))
    paths = {
        entry.id: resolve_audio(audio_root, entry)
        for entry, condition in targets
        if condition == "raw"
    }
    try:
        model = LocalAasist("cpu")
    except (ImportError, RuntimeError, OSError) as exc:
        raise ValueError("AASIST-L worker dependencies could not be initialized") from exc
    yield {
        "type": "metadata",
        "schema_version": 2,
        "manifest_sha256": manifest_hash,
        "model_id": BASELINE_MODEL.model_id,
        "model_revision": BASELINE_MODEL.revision,
        "checkpoint_sha256": BASELINE_MODEL.weights_sha256,
        "score_direction": "higher_is_spoof",
        "latency_scope": "warm_end_to_end",
    }
    for entry, condition in targets:
        score, latency = None, None
        try:
            started = time.perf_counter()
            samples = decode_audio(paths[entry.id])
            decode_seconds = time.perf_counter() - started
            stressed = transform(samples, condition)
            started = time.perf_counter()
            assessment = model.assess_samples(stressed)
            latency = (decode_seconds + (time.perf_counter() - started)) * 1000
            if assessment.acoustic_summary is not None:
                score = assessment.acoustic_summary.spoof_margin
        except (VoiceError, ValueError, RuntimeError, OSError, subprocess.SubprocessError):
            pass  # Keep the attempted row so failure reduces coverage.
        yield {"id": entry.id, "condition": condition, "score": score, "latency_ms": latency}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--scores", type=Path, help="Evaluate existing scores")
    inputs.add_argument("--baseline-audio-root", type=Path, help="Export local AASIST-L scores")
    parser.add_argument(
        "--max-false-alarm",
        type=float,
        default=DEFAULT_MAX_FALSE_ALARM,
        help="Maximum false-alarm rate on raw calibration (default: %(default)s)",
    )
    parser.add_argument("--output", type=Path, help="Write to a new file instead of stdout")
    args = parser.parse_args()
    if args.baseline_audio_root is not None and args.output is None:
        parser.error("--baseline-audio-root requires --output for private score rows")
    if args.output is not None and args.output.exists():
        parser.error("Output already exists; choose a new file")
    try:
        if args.scores is not None:
            report = evaluate(args.manifest, args.scores, args.max_false_alarm)
            serialized = json.dumps(report, allow_nan=False, indent=2) + "\n"
        else:
            rows = baseline_scores(args.manifest, args.baseline_audio_root)
            serialized = "".join(json.dumps(row, allow_nan=False) + "\n" for row in rows)
        if args.output is None:
            print(serialized, end="")
        else:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(serialized)
    except OSError:
        parser.error("Could not read input or write a new output file")
    except (csv.Error, UnicodeError, json.JSONDecodeError, RecursionError):
        parser.error("Input CSV or JSONL is malformed")
    except ValueError as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
