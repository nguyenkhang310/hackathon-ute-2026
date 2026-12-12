"""Offline speaker-disjoint pilot; unchanged raw audio is the primary condition."""

import argparse
import hashlib
import json
import math
import platform
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from ..summary import AGGREGATION
from .manifest import load_manifest, resolve_audio
from .metrics import calibrate, operating_metrics, ranking_metrics
from .report import markdown

PROTOCOL = "shipcode-voice-pilot-v1"
PAPER_SHA256 = "868ef341d5e00b3ae487caf6f042fdbe371697a01758318500f745a19985b29d"


def peak_rss_bytes() -> int | None:
    if sys.platform == "win32":
        # resource is Unix-only. An absent measurement must stay null.
        return None
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )


def group_report(rows: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    scored = [r for r in rows if r["score"] is not None]
    labels, scores = [r["target"] for r in scored], [r["score"] for r in scored]
    result: dict[str, Any] = {
        "attempted": len(rows),
        "scored": len(scored),
        "coverage": len(scored) / len(rows),
        "errors": dict(Counter(r["error"] for r in rows if r["error"])),
        "coverage_by_class": {
            label: {
                "attempted": sum(r["label"] == label for r in rows),
                "scored": sum(r["label"] == label for r in scored),
            }
            for label in ("bonafide", "spoof")
        },
        "small_sample_warning": len(scored) < 100,
    }
    if set(labels) == {0, 1}:
        result.update(operating_metrics(labels, scores, threshold))
        result.update(ranking_metrics(labels, scores))
    else:
        result["metrics_unavailable"] = "Need both classes among successfully scored files"
    return result


def strata(rows: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    reports: dict[str, Any] = {}
    reports["macro_eer"] = {}
    for field in ("dialect", "code_switching", "channel"):
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            groups[row[field] or "unknown"].append(row)
        reports[field] = {name: group_report(group, threshold) for name, group in groups.items()}
        known = {
            name: result["eer"]
            for name, result in reports[field].items()
            if name != "unknown" and isinstance(result.get("eer"), (int, float))
        }
        reports["macro_eer"][field] = {
            "eer": statistics.mean(known.values()) if known else None,
            "groups": sorted(known),
            "n_groups": len(known),
            "excluded_groups": sorted(set(reports[field]) - set(known)),
            "note": "Equal weight per known scoreable group; diagnostic only. "
            "This is not a fairness guarantee.",
        }
    bona = [r for r in rows if r["target"] == 0]
    # Each generator comparison uses a unique bonafide reference pool, not a spoof-only EER.
    reports["generator"] = {}
    for generator in sorted({r["generator"] for r in rows if r["target"] == 1}):
        spoofs = [r for r in rows if r["target"] == 1 and r["generator"] == generator]
        bona_pairs = {(r["dataset"], r["pair_id"]) for r in bona if r["pair_id"]}
        matched_spoofs = [r for r in spoofs if (r["dataset"], r["pair_id"]) in bona_pairs]
        used_pairs = {(r["dataset"], r["pair_id"]) for r in matched_spoofs}
        matched_bona = [r for r in bona if (r["dataset"], r["pair_id"]) in used_pairs]
        reports["generator"][generator] = {
            "all_reference_pool": group_report(bona + spoofs, threshold),
            "matched_subset": group_report(matched_bona + matched_spoofs, threshold)
            if matched_spoofs
            else None,
            "matched_spoof_files": len(matched_spoofs),
        }
    reports["attack_type"] = {
        attack: group_report(
            bona
            + [r for r in rows if r["target"] == 1 and r.get("attack_type", "unknown") == attack],
            threshold,
        )
        for attack in sorted({r.get("attack_type", "unknown") for r in rows if r["target"] == 1})
    }
    bins = {
        "0.0-0.5": (0, 0.5),
        "0.5-0.6": (0.5, 0.6),
        "0.6-0.7": (0.6, 0.7),
        "0.7-0.8": (0.7, 0.8),
        "0.8-0.9": (0.8, 0.9),
        "0.9-1.0": (0.9, 1.000001),
    }
    reports["speaker_similarity"] = {}
    for name, (low, high) in bins.items():
        group = [
            r
            for r in rows
            if r["target"] == 1
            and r["similarity"] not in {"unknown", ""}
            and low <= float(r["similarity"]) < high
        ]
        if group:
            reports["speaker_similarity"][name] = group_report(bona + group, threshold)
    return reports


def pair_report(rows: list[dict[str, Any]]) -> dict[str, Any]:
    pairs: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row["pair_id"]:
            pairs[(row["dataset"], row["pair_id"])].append(row)
    comparisons: list[float] = []
    for group in pairs.values():
        bona = [r for r in group if r["target"] == 0 and r["score"] is not None]
        spoof = [r for r in group if r["target"] == 1 and r["score"] is not None]
        if len(bona) == 1:
            comparisons.extend(s["score"] - bona[0]["score"] for s in spoof)
    return {
        "matched_comparisons": len(comparisons),
        "spoof_ranked_higher_fraction": (
            sum(d > 0 for d in comparisons) / len(comparisons) if comparisons else None
        ),
        "note": "Only verified pair_id metadata; no inferred transcript or identity match",
    }


def same_speaker_report(rows: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    def key(row: dict[str, Any]) -> tuple[str, str]:
        return row["dataset"], row.get("speaker_id", "")

    bona = {key(r) for r in rows if r["target"] == 0 and r.get("speaker_id")}
    spoof = {key(r) for r in rows if r["target"] == 1 and r.get("speaker_id")}
    shared = bona & spoof
    selected = [r for r in rows if key(r) in shared]
    return {
        "shared_speaker_count": len(shared),
        "metrics": group_report(selected, threshold) if selected else None,
        "note": "Same dataset speaker labels only; transcript/source matching is not verified",
    }


def transform(samples: Any, condition: str) -> Any:
    if condition == "raw":
        return samples
    import numpy as np  # type: ignore[import-not-found]  # Optional worker dependency.

    filters = {
        "telephone": ["-af", "highpass=f=300,lowpass=f=3400,aresample=8000,aresample=16000"],
        "mp3_64k": ["-c:a", "libmp3lame", "-b:a", "64k", "-f", "mp3"],
    }
    base = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-threads",
        "1",
        "-protocol_whitelist",
        "pipe",
        "-f",
        "f32le",
        "-ar",
        "16000",
        "-ac",
        "1",
        "-i",
        "pipe:0",
    ]
    output = subprocess.run(
        base
        + filters[condition]
        + ([] if condition == "mp3_64k" else ["-f", "f32le"])
        + ["pipe:1"],
        input=samples.astype("<f4").tobytes(),
        capture_output=True,
        check=True,
        timeout=15,
    ).stdout
    if condition == "mp3_64k":
        output = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-threads",
                "1",
                "-protocol_whitelist",
                "pipe",
                "-f",
                "mp3",
                "-i",
                "pipe:0",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "f32le",
                "pipe:1",
            ],
            input=output,
            capture_output=True,
            check=True,
            timeout=15,
        ).stdout
    result = np.frombuffer(output, dtype="<f4").copy()[: len(samples)]
    if not len(result) or not np.isfinite(result).all():
        raise ValueError("Invalid stress transformation")
    return result


def build_report(
    rows: list[dict[str, Any]], *, max_false_alarm: float, provenance: dict[str, Any]
) -> dict[str, Any]:
    calibration = [
        r
        for r in rows
        if r["split"] == "calibration" and r["condition"] == "raw" and r["score"] is not None
    ]
    if {r["target"] for r in calibration} != {0, 1}:
        raise ValueError("Calibration requires successfully scored files of both classes")
    threshold = calibrate(
        [r["target"] for r in calibration], [r["score"] for r in calibration], max_false_alarm
    )
    evaluated = [r for r in rows if r["split"] == "evaluation"]
    if not evaluated:
        raise ValueError("Missing held-out evaluation data")
    conditions = sorted({r["condition"] for r in evaluated})
    return {
        "protocol": PROTOCOL,
        "created_at": datetime.now(UTC).isoformat(),
        "status": "PILOT_NOT_PRODUCTION_VALIDATION",
        "provenance": provenance,
        "aggregation": AGGREGATION,
        "score_direction": "higher means spoof",
        "threshold": threshold,
        "threshold_source": "calibration/raw only",
        "calibration_false_alarm_target": max_false_alarm,
        "calibration_raw": group_report(
            [r for r in rows if r["split"] == "calibration" and r["condition"] == "raw"], threshold
        ),
        "evaluation": {
            condition: {
                **group_report([r for r in evaluated if r["condition"] == condition], threshold),
                "strata": strata([r for r in evaluated if r["condition"] == condition], threshold),
                "pairs": pair_report([r for r in evaluated if r["condition"] == condition]),
                "same_speaker_subset": same_speaker_report(
                    [r for r in evaluated if r["condition"] == condition], threshold
                ),
            }
            for condition in conditions
        },
        "limitations": [
            "Pilot only; does not change production UNKNOWN or certify Vietnamese performance.",
            "Unknown dialect/code-switch/similarity are metadata gaps, never inferred labels.",
            "Stratum EER/AUC are diagnostics; "
            "the deployment threshold is not retuned per test group.",
            "Generator comparisons reuse a reference pool and may reflect recording composition.",
            "Coverage and failures are reported separately from metrics on scoreable files.",
        ],
    }


def run(
    manifest: Path, root: Path, output: Path, max_false_alarm: float, stress: bool
) -> dict[str, Any]:
    from ..assets import MANIFEST
    from ..local import LocalAasist, VoiceError, decode_audio

    entries = load_manifest(manifest)
    if not 0 <= max_false_alarm < 1:
        raise ValueError("Invalid false-alarm target")
    if any((output / name).exists() for name in ("scores.json", "report.json", "report.md")):
        raise ValueError("Use a fresh output directory to preserve previous runs")
    # Verify the complete manifest before loading a model or scoring any test data.
    paths = {e.id: resolve_audio(root, e) for e in entries}
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    started = time.perf_counter()
    model = LocalAasist("cpu")
    load_seconds = time.perf_counter() - started
    rows: list[dict[str, Any]] = []
    decoded_hashes: set[str] = set()
    integrity_failure = False
    conditions = ["raw", "telephone", "mp3_64k"] if stress else ["raw"]
    for index, entry in enumerate(entries):
        try:
            samples = decode_audio(paths[entry.id])
            decode_error = None
            pcm_hash = hashlib.sha256(samples.astype("<f4").tobytes()).hexdigest()
            if pcm_hash in decoded_hashes:
                samples, decode_error, integrity_failure = None, "DUPLICATE_PCM", True
            decoded_hashes.add(pcm_hash)
        except VoiceError as exc:
            samples, decode_error = None, str(exc)
        for condition in conditions:
            start = time.perf_counter()
            row = {
                **asdict(entry),
                "target": entry.target,
                "condition": condition,
                "score": None,
                "error": decode_error,
            }
            row.pop("path")  # Reports should not copy local file paths.
            if samples is not None:
                try:
                    result = model.assess_samples(transform(samples, condition))
                    row["error"] = result.error_code
                    row["score"] = (
                        result.acoustic_summary.spoof_margin if result.acoustic_summary else None
                    )
                except (VoiceError, ValueError, RuntimeError, subprocess.SubprocessError):
                    row["error"] = "SCORING_FAILED"
            row["seconds"] = round(time.perf_counter() - start, 6)
            rows.append(row)
        print(f"Scored {index + 1}/{len(entries)} files", file=sys.stderr)
    provenance = {
        "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "datasets": sorted({(e.dataset, e.revision) for e in entries}),
        "model": "AASIST-L",
        "weights_sha256": MANIFEST["assets"][".models/AASIST-L.pth"]["sha256"],
        "model_revision": MANIFEST["revision"],
        "paper_sha256": PAPER_SHA256,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "origin_scopes": sorted({entry.origin_scope for entry in entries}),
        "package_versions": {},
        "implementation_sha256": {
            name: hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ("evaluate.py", "manifest.py", "metrics.py", "../local.py", "../summary.py")
        },
        "model_load_seconds": round(load_seconds, 6),
        "peak_rss_bytes": peak_rss_bytes(),
    }
    for package in ("torch", "numpy"):
        try:
            provenance["package_versions"][package] = version(package)
        except PackageNotFoundError:
            provenance["package_versions"][package] = None
    (output / "scores.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    try:
        if integrity_failure:
            raise ValueError("Duplicate decoded audio")
        artifact = build_report(rows, max_false_alarm=max_false_alarm, provenance=provenance)
    except ValueError:
        artifact = {
            "protocol": PROTOCOL,
            "status": "INTEGRITY_FAILED" if integrity_failure else "INCOMPLETE_DATA",
            "provenance": provenance,
            "reason": "Duplicate decoded audio"
            if integrity_failure
            else ("Missing held-out data or both scoreable calibration classes"),
            "attempted": len(rows),
            "scored": sum(r["score"] is not None for r in rows),
            "errors": dict(Counter(r["error"] for r in rows if r["error"])),
            "evaluation": {},
        }
    latency = sorted(r["seconds"] for r in rows if r["condition"] == "raw")
    artifact["latency_warm_scoring_seconds"] = {
        "p50": statistics.median(latency),
        "p95": latency[math.ceil(0.95 * len(latency)) - 1],
        "note": "Excludes file decode and initial model load; do not call this HTTP latency",
    }
    for name, value in [("scores.json", rows), ("report.json", artifact)]:
        (output / name).write_text(
            json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
    (output / "report.md").write_text(markdown(artifact), encoding="utf-8")
    return artifact


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Offline AASIST-L pilot; no production auto-tuning"
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--audio-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-false-alarm", type=float, default=0.05)
    parser.add_argument("--stress", action="store_true")
    args = parser.parse_args()
    try:
        report = run(args.manifest, args.audio_root, args.output, args.max_false_alarm, args.stress)
        print(
            json.dumps(
                {"status": report["status"], "evaluation": report["evaluation"]},
                ensure_ascii=False,
                allow_nan=False,
            )
        )
        return 0 if report["status"] == "PILOT_NOT_PRODUCTION_VALIDATION" else 2
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        # CLI manifests are researcher-owned; raw file paths and tokens are never printed.
        print(json.dumps({"status": "BENCHMARK_FAILED", "reason": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
