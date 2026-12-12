"""Recompute four-model comparisons offline from canonical manifests and score exports.

No model loading or final-test selection. Optional details describe measured deployment
costs; every value needs provenance. Missing measurements remain unknown.
"""

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any

from .score_manifest import DEFAULT_MAX_FALSE_ALARM, evaluate, load_shared_manifest

MODELS = ("ishiki", "df_arena", "tamarillo", "wav2vec2")
SCALARS = ("model_size_bytes", "peak_ram_bytes", "peak_vram_bytes", "training_cost_usd")
LATENCIES = ("cpu_latency_ms", "gpu_latency_ms")
SUMMARY_FIELDS = (
    "voice_conversion_recall", "recall", "false_positive_rate", "f1", "eer", "roc_auc",
    "coverage", "mp3_recall", "mp3_coverage", "telephone_recall", "telephone_coverage",
    "latency_scope", "hardware", "latency_p50_ms", "latency_p95_ms",
    *SCALARS, *LATENCIES,
)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate details key")
        value[key] = item
    return value


def _text(value: Any) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 500 and value.isprintable()


def _nonnegative(value: Any) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value) and value >= 0
    except OverflowError:
        return False


def load_details(path: Path) -> dict[str, Any]:
    """Optional measurements are claims with evidence, never inferred estimates."""
    if path.stat().st_size > 32_768:
        raise ValueError("Details exceed size limit")
    value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(value, dict) or set(value) - set((*SCALARS, *LATENCIES)):
        raise ValueError("Unknown details measurement")
    for key, measurement in value.items():
        fields = {"value", "evidence"} if key in SCALARS else {
            "p50", "p95", "scope", "hardware", "evidence",
        }
        if not isinstance(measurement, dict) or set(measurement) != fields:
            raise ValueError("Invalid measurement fields")
        if not _text(measurement["evidence"]):
            raise ValueError("Measurement requires provenance evidence")
        if key in SCALARS:
            if not _nonnegative(measurement["value"]):
                raise ValueError("Measurement must be finite and nonnegative")
        elif (
            not _nonnegative(measurement["p50"])
            or not _nonnegative(measurement["p95"])
            or measurement["p95"] < measurement["p50"]
            or not _text(measurement["scope"])
            or not _text(measurement["hardware"])
        ):
            raise ValueError("Latency requires measured percentiles, hardware and scope")
    return value


def aggregate(
    manifest: Path,
    models: dict[str, Path],
    details: dict[str, Path] | None = None,
    max_false_alarm: float = DEFAULT_MAX_FALSE_ALARM,
    evaluation_scope: str = "UNSPECIFIED",
) -> dict[str, Any]:
    details = details or {}
    if set(models) - set(MODELS) or set(details) - set(models):
        raise ValueError("Unknown model slot or details without scores")
    if not _nonnegative(max_false_alarm) or max_false_alarm > 1:
        raise ValueError("False alarm target must be between zero and one")
    if evaluation_scope not in {"UNSPECIFIED", "pilot_development", "manifest_test"}:
        raise ValueError("Unsupported evaluation scope; final-test selection is prohibited")
    entries, manifest_hash = load_shared_manifest(manifest)
    results: dict[str, Any] = {}
    directions: set[str] = set()
    latency_groups: set[tuple[str, str | None]] = set()
    for name in MODELS:
        if name not in models:
            results[name] = {"status": "NOT_AVAILABLE"}
            continue
        report = evaluate(manifest, models[name], max_false_alarm)
        # A filename extension alone does not establish the evaluation protocol.
        report["evaluation_scope"] = evaluation_scope
        metadata = report["provenance"]
        directions.add(metadata["score_direction"])
        latency_groups.add((metadata["latency_scope"], report["runtime"]["hardware"]))
        raw, mp3, telephone = (report["test"][c] for c in ("raw", "mp3_64k", "telephone"))
        measurements = load_details(details[name]) if name in details else {}
        summary = {
            "voice_conversion_recall": raw["by_attack_type"]["voice_conversion"]["recall"],
            **{key: raw[key] for key in (
                "recall", "false_positive_rate", "f1", "eer", "roc_auc", "coverage",
            )},
            "mp3_recall": mp3["recall"], "mp3_coverage": mp3["coverage"],
            "telephone_recall": telephone["recall"],
            "telephone_coverage": telephone["coverage"],
            "latency_scope": metadata["latency_scope"],
            "hardware": report["runtime"]["hardware"],
            "latency_p50_ms": raw["latency_ms"]["p50"],
            "latency_p95_ms": raw["latency_ms"]["p95"],
            **{key: measurements.get(key) for key in (*SCALARS, *LATENCIES)},
        }
        results[name] = {"status": "EVALUATED", "summary": summary, "evaluation": report}
    if len(directions) > 1:
        raise ValueError("Incomparable score directions; re-export one canonical orientation")
    warnings = [
        "No automatic model selection. Final test must not be used for tuning.",
        "Metrics use successful predictions; compare coverage and per-class coverage too.",
        "Optional deployment measurements are exporter claims with evidence, not remeasured.",
        "Latency is comparable only with identical measurement scope and hardware.",
    ]
    if len(latency_groups) > 1:
        warnings.append("Different latency scopes/hardware: do not rank latency directly.")
    if evaluation_scope == "UNSPECIFIED":
        warnings.append("Evaluation scope UNSPECIFIED: confirm cohort protocol before comparison.")
    return {
        "protocol": "shipcode-four-model-comparison-v1",
        "manifest_sha256": manifest_hash,
        "dataset_revisions": sorted({entry.revision for entry in entries}),
        "evaluation_scope": evaluation_scope,
        "evaluation_scope_source": "explicit caller declaration; not inferred from extension",
        "calibration_protocol": "calibration/raw only",
        "calibration_false_alarm_target": max_false_alarm,
        "models": results,
        "warnings": warnings,
    }


def write_comparison(report: dict[str, Any], output_dir: Path) -> None:
    paths = [output_dir / name for name in (
        "comparison.csv", "comparison.json", "comparison_report.md",
    )]
    if any(path.exists() for path in paths):
        raise ValueError("Comparison output already exists; choose a new output directory")
    output_dir.mkdir(parents=True, exist_ok=True)
    with paths[0].open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("model", "status", *SUMMARY_FIELDS))
        writer.writeheader()
        for name, model in report["models"].items():
            summary = {
                key: json.dumps(value, allow_nan=False) if isinstance(value, dict) else value
                for key, value in model.get("summary", {}).items()
            }
            writer.writerow({"model": name, "status": model["status"], **summary})
    with paths[1].open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, allow_nan=False, indent=2) + "\n")
    lines = [
        "# So sánh DeepVoice", "",
        f"Manifest SHA-256: `{report['manifest_sha256']}`", "",
        f"Phạm vi: `{report['evaluation_scope']}`; threshold chỉ lấy từ calibration/raw.", "",
        "| Model | VC recall | Recall | FPR | F1 | EER | AUC | Coverage |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, model in report["models"].items():
        if model["status"] != "EVALUATED":
            lines.append(f"| {name} | NOT_AVAILABLE | | | | | | |")
            continue
        values = [model["summary"][key] for key in (
            "voice_conversion_recall", "recall", "false_positive_rate", "f1",
            "eer", "roc_auc", "coverage",
        )]
        formatted = ["unknown" if value is None else f"{value:.4f}" for value in values]
        lines.append(f"| {name} | " + " | ".join(formatted) + " |")
    lines.extend([
        "", "| Model | MP3 recall / coverage | Telephone recall / coverage | "
        "Latency p50 / p95 (ms) | Scope | Hardware |",
        "|---|---|---|---|---|---|",
    ])
    for name, model in report["models"].items():
        if model["status"] != "EVALUATED":
            continue
        row = model["summary"]
        values = [row[key] for key in (
            "mp3_recall", "mp3_coverage", "telephone_recall", "telephone_coverage",
            "latency_p50_ms", "latency_p95_ms",
        )]
        shown = ["unknown" if value is None else f"{value:.4f}" for value in values]
        hardware = (row["hardware"] or "unknown").replace("|", "/")
        lines.append(
            f"| {name} | {shown[0]} / {shown[1]} | {shown[2]} / {shown[3]} | "
            f"{shown[4]} / {shown[5]} | {row['latency_scope']} | {hardware} |"
        )
    lines.extend(["", "Thiếu phép đo được giữ null/unknown; không suy diễn độ tin cậy.", ""])
    lines.extend(f"- {warning}" for warning in report["warnings"])
    with paths[2].open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")


def _assignments(values: list[str]) -> dict[str, Path]:
    result = {}
    for value in values:
        name, separator, path = value.partition("=")
        if not separator or not path or name not in MODELS or name in result:
            raise ValueError("Expected unique MODEL=PATH assignment")
        result[name] = Path(path)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--model", action="append", default=[], metavar="MODEL=SCORES_JSONL")
    parser.add_argument("--details", action="append", default=[], metavar="MODEL=DETAILS_JSON")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--max-false-alarm", type=float, default=DEFAULT_MAX_FALSE_ALARM)
    parser.add_argument("--evaluation-scope", default="UNSPECIFIED",
                        choices=("UNSPECIFIED", "pilot_development", "manifest_test"))
    args = parser.parse_args()
    try:
        report = aggregate(args.manifest, _assignments(args.model), _assignments(args.details),
                           args.max_false_alarm, args.evaluation_scope)
        write_comparison(report, args.output_dir)
    except (ValueError, OSError, UnicodeError, csv.Error) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
