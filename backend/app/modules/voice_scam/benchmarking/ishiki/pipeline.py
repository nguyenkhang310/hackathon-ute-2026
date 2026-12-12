"""Bounded, auditable controls for the private Ishiki pilot (no production imports)."""

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any

MANIFEST_SHA = "970025d1dcbfeb392689dea6b8fd3ec0fd827f2ce24433e351b0fb69fe539093"
MODEL_REVISION = "e318dc00cb9f4595dc688e54b1d276eee927bc79"
MODEL_SHA = "842bec5f849c44709c1937be8b89b243722adbd45409a7246424b44a0db6ece6"
CONFIG_SHA = "647affb7ef7a0818a9e330a278824d6f02b5eb5dc2b1bfdfd70785a379c6f74c"
MODEL_ID = "ishiki-labs/ishiki-deepfake-0.5"
PREPROCESSING = "mono16k-resample-poly-first64600-tile-peakfloor0.15-fp16-v1"


def adapter_preprocessing(directory: Path) -> str:
    """Bind caches to adapter code while allowing Git's CRLF/LF conversion."""
    digest = hashlib.sha256()
    for name in ("_runtime.py", "adapter.py"):
        digest.update((directory / name).read_bytes().replace(b"\r\n", b"\n"))
    return PREPROCESSING + ":" + digest.hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fingerprint(
    manifest_sha: str, model_sha: str, preprocessing: str, items: list[tuple[str, str, str]]
) -> str:
    if len(set((item[0], item[2]) for item in items)) != len(items):
        raise ValueError("Duplicate sample/condition cache keys")
    payload = [manifest_sha, model_sha, preprocessing, items]
    return hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()


def validate_resume(saved: dict, expected: dict) -> None:
    if saved != expected:
        raise ValueError("Resume fingerprint/configuration differs; preserve the existing run")


def gate(
    now: float,
    deadline: float,
    estimated_seconds: float,
    spent_usd: float,
    reserved_job_usd: float,
    budget_usd: float = 30,
    reserve_usd: float = 5,
) -> str:
    values = (
        now,
        deadline,
        estimated_seconds,
        spent_usd,
        reserved_job_usd,
        budget_usd,
        reserve_usd,
    )
    if not all(math.isfinite(value) for value in values) or any(v < 0 for v in values):
        raise ValueError("Budget/deadline inputs must be finite and nonnegative")
    if spent_usd + reserved_job_usd + reserve_usd > budget_usd:
        return "STOPPED_BUDGET"
    if now + estimated_seconds >= deadline:
        return "STOPPED_DEADLINE"
    return "READY"


def full_decision(
    *,
    full_verified: bool,
    pilot_completed: bool,
    reloaded: bool,
    finite: bool,
    coverage: float,
    baseline_auc: float,
    validation_auc: float,
    resources_ready: bool,
) -> dict:
    checks = {
        "full_manifest_and_audio_verified": full_verified,
        "pilot_completed": pilot_completed,
        "checkpoint_reloaded_in_new_process": reloaded,
        "finite_parameters_and_scores": finite,
        "complete_class_coverage": math.isfinite(coverage) and coverage == 1,
        "validation_prospects": (
            math.isfinite(validation_auc)
            and math.isfinite(baseline_auc)
            and 0.5 < validation_auc <= 1
            and 0 <= baseline_auc <= 1
            and validation_auc >= baseline_auc
        ),
        "budget_and_deadline": resources_ready,
    }
    reasons = [name for name, passed in checks.items() if not passed]
    return {"status": "BLOCKED" if reasons else "ELIGIBLE", "reasons": reasons}


def full_training_manifest(root: Path, run_dir: Path, *, expected_samples: int = 50000):
    """Derive the full scoring view without changing the shared JSONL or pilot membership."""
    import csv
    import io

    from ..score_manifest import load_shared_manifest

    source = root / "full-v3"
    info = json.loads((source / "dataset_info.json").read_text(encoding="utf-8"))
    manifest = source / "dataset_manifest.jsonl"
    if (
        info.get("status") != "VERIFIED_FULL"
        or info.get("parent_manifest_sha256") != MANIFEST_SHA
        or info.get("dataset_revision") != "92de668616780ed4f3d7f58a82262f82b56b4557"
        or info.get("manifest_sha256") != sha256(manifest)
        or sha256(root / "dataset_manifest.jsonl") != MANIFEST_SHA
    ):
        raise ValueError("Full v3 protocol is not verified or its parent identity differs")
    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines()]
    if len(rows) != expected_samples or any(row["status"] != "VERIFIED" for row in rows):
        raise ValueError("Full v3 must have the expected number of verified samples")
    fields = (
        "id",
        "path",
        "label",
        "split",
        "speaker_id",
        "origin_id",
        "sha256",
        "dataset",
        "revision",
        "attack_type",
        "origin_scope",
    )
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                "id": row["sample_id"],
                "path": row["path"],
                "label": row["binary_label"],
                "split": row["partition"],
                "speaker_id": row["speaker_id"],
                "origin_id": row["speaker_id"],
                "sha256": row["audio_sha256"],
                "dataset": row["dataset"],
                "revision": row["dataset_revision"],
                "attack_type": row["utt_type"],
                "origin_scope": "speaker_proxy",
            }
        )
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "full_manifest.csv"
    payload = stream.getvalue().encode("utf-8")
    if path.exists() and path.read_bytes() != payload:
        raise ValueError("Existing full training manifest differs; preserve the run")
    path.write_bytes(payload)
    entries, digest = load_shared_manifest(path)
    atomic_json(
        run_dir / "full_provenance.json",
        {
            "source_manifest_sha256": info["manifest_sha256"],
            "parent_manifest_sha256": MANIFEST_SHA,
            "training_manifest_sha256": digest,
            "evaluation_scope": "full_final_test; evaluate once after validation and calibration",
            "source_protocol": "full-v3",
            "samples": len(entries),
        },
    )
    return entries, digest
