"""Verified VSASV schema importer with a 256 MiB on-disk budget and speaker splits.

No full dataset materialization, denoising, outcome-based selection or inferred pair labels.
Only this script's downloaded temporary shard is deleted; originals are never overwritten.
"""

import argparse
import csv
import gc
import hashlib
import json
import re
import struct
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any

import httpx

from ..assets import ROOT
from .manifest import Entry, load_manifest
from .vsasv import REPO, credential, download_file

DISK_BUDGET = 256 * 1024 * 1024
SHARD_CAP = 160 * 1024 * 1024
AUDIO_CAP = 64 * 1024 * 1024
SEED = "shipcode-vsasv-v1"
VERIFIED_REVISION = "92de668616780ed4f3d7f58a82262f82b56b4557"
# Chosen using schema/type/size probes only, before model scores. Never add a shard to improve EER.
PILOT_SHARDS = (200, 384, 0, 80, 256, 352, 416, 424)
# The full pinned 432-shard survey also contains 760 replay attack examples.
TYPE_MAP = {
    "bonafide": "bonafide",
    "voice_conversion": "spoof",
    "adversarial_attack": "spoof",
    "replay": "spoof",
}


def split_for(speaker: str) -> str:
    value = int(hashlib.sha256(f"{SEED}:{speaker}".encode()).hexdigest()[:8], 16)
    return "calibration" if value % 2 == 0 else "evaluation"


def disk_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink())


def source_identity(row: dict[str, Any]) -> tuple[str, str, str]:
    speaker, kind = row["label"], row["utt_type"]
    if not re.fullmatch(r"id[0-9]{5}", speaker) or kind not in TYPE_MAP:
        raise ValueError("UNVERIFIED_LABEL_MAPPING")
    if row["file"].split("/")[0] != speaker:
        raise ValueError("SPEAKER_METADATA_MISMATCH")
    return speaker, TYPE_MAP[kind], kind


def float_wav(samples: Any, rate: int) -> bytes:
    """IEEE float32 WAV preserves the model input without clipping or int16 quantization."""
    data = bytes(samples.astype("<f4").tobytes())
    fmt = struct.pack("<HHIIHH", 3, 1, rate, rate * 4, 4, 32)
    chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt
    chunks += b"fact" + struct.pack("<II", 4, len(samples))
    chunks += b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(chunks) + 4) + b"WAVE" + chunks


def export(snapshot_path: Path, output: Path, per_class: int = 48) -> dict[str, Any]:
    import numpy as np  # type: ignore[import-not-found]
    import pyarrow as pa  # type: ignore[import-not-found,import-untyped]
    import pyarrow.parquet as pq  # type: ignore[import-not-found,import-untyped]

    token = credential()
    if not token:
        raise ValueError("AUTH_REQUIRED")
    metadata = json.loads(snapshot_path.read_text())
    if metadata.get("revision") != VERIFIED_REVISION or metadata.get("dataset") != REPO:
        raise ValueError("SCHEMA_REVISION_NOT_REVIEWED")
    if output.exists():
        raise ValueError("USE_FRESH_OUTPUT")
    if not 1 <= per_class <= 64:
        raise ValueError("PILOT_SAMPLE_LIMIT")
    output.mkdir(parents=True, mode=0o700)
    audio_dir, cache = output / "audio", output / "temporary-shard"
    audio_dir.mkdir(mode=0o700)
    cache.mkdir(mode=0o700)
    entries: list[Entry] = []
    selected: list[dict[str, Any]] = []
    audit: list[dict[str, Any]] = []
    counts: Counter[tuple[str, str]] = Counter()
    speakers: Counter[tuple[str, str, str]] = Counter()
    peak_disk, transferred = disk_bytes(output), 0
    source_files = {item["path"]: item for item in metadata["files"]}
    with httpx.Client(
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
        follow_redirects=True,
        max_redirects=5,
    ) as client:
        for number in PILOT_SHARDS:
            name = f"data/train-{number:05d}-of-00432.parquet"
            source = source_files[name]
            remaining = DISK_BUDGET - disk_bytes(output) - 1024 * 1024
            cap = min(SHARD_CAP, remaining)
            if source["size"] > cap:
                audit.append({"shard": name, "status": "SKIPPED_DISK_BUDGET"})
                continue
            receipt = download_file(client, metadata, name, cache, cap)
            if receipt["status"] != "DOWNLOADED_NOT_EVALUATED":
                raise ValueError(receipt["status"])
            transferred += receipt["bytes"]
            local = cache / Path(name).name
            peak_disk = max(peak_disk, disk_bytes(output))
            try:
                parquet = pq.ParquetFile(local, memory_map=True, pre_buffer=False)
                if set(parquet.schema_arrow.names) != {"file", "audio", "label", "utt_type"}:
                    raise ValueError("SCHEMA_CHANGED")
                rows = parquet.read(
                    columns=["file", "label", "utt_type"], use_threads=False
                ).to_pylist()
                candidates = []
                for index, row in enumerate(rows):
                    speaker, normalized_label, kind = source_identity(row)
                    candidates.append(
                        (
                            hashlib.sha256((SEED + row["file"]).encode()).hexdigest(),
                            index,
                            split_for(speaker),
                            normalized_label,
                            row,
                        )
                    )
                # Order is fixed using IDs only; selection never reads model scores.
                candidates.sort()
                wanted = {}
                provisional: Counter[tuple[str, ...]] = Counter()
                for _, index, split, label, row in candidates:
                    key, person = (split, label), (split, label, row["label"])
                    limit = 8 if label == "bonafide" else 12
                    if counts[key] + provisional[key] >= per_class:
                        continue
                    if speakers[person] + provisional[person] >= limit:
                        continue
                    wanted[index] = (split, label, row)
                    provisional[key] += 1
                    provisional[person] += 1
                rejected: Counter[str] = Counter()
                cursor = 0
                # Arrow batches avoid decoding the 215 GB corpus into memory.
                for batch in parquet.iter_batches(
                    batch_size=1, columns=["audio"], use_threads=False
                ):
                    if cursor in wanted:
                        split, label, row = wanted[cursor]
                        observation = batch.column(0)[0].as_py()
                        rate = observation["sampling_rate"]
                        samples = np.asarray(observation["array"], dtype=np.float32)
                        if (
                            type(rate) is not int
                            or not 8000 <= rate <= 192000
                            or samples.ndim != 1
                            or not np.isfinite(samples).all()
                        ):
                            rejected["INVALID_ARRAY"] += 1
                        elif not 2 <= len(samples) / rate <= 15:
                            rejected["OUTSIDE_DECLARED_2_TO_15_SECONDS"] += 1
                        else:
                            data = float_wav(samples, rate)
                            if (
                                disk_bytes(audio_dir) + len(data) > AUDIO_CAP
                                or disk_bytes(output) + len(data) > DISK_BUDGET - 1024 * 1024
                            ):
                                rejected["DISK_BUDGET"] += 1
                            else:
                                identity = hashlib.sha256(
                                    f"{REPO}@{VERIFIED_REVISION}:{row['file']}".encode()
                                ).hexdigest()[:24]
                                path = audio_dir / f"{identity}.wav"
                                if path.exists():
                                    raise ValueError("DUPLICATE_SOURCE_ID")
                                path.write_bytes(data)
                                speaker, kind = row["label"], row["utt_type"]
                                entries.append(
                                    Entry(
                                        id=identity,
                                        path=f"audio/{identity}.wav",
                                        label=label,
                                        split=split,
                                        speaker_id=speaker,
                                        origin_id=f"speaker:{speaker}",
                                        sha256=hashlib.sha256(data).hexdigest(),
                                        dataset=REPO,
                                        revision=VERIFIED_REVISION,
                                        official_split="train",
                                        attack_type=kind,
                                        origin_scope="speaker_proxy",
                                    )
                                )
                                selected.append(
                                    {
                                        "id": identity,
                                        "shard": name,
                                        "row": cursor,
                                        "source_file": row["file"],
                                        "speaker": speaker,
                                        "utt_type": kind,
                                        "seconds": len(samples) / rate,
                                        "sampling_rate": rate,
                                    }
                                )
                                counts[(split, label)] += 1
                                speakers[(split, label, speaker)] += 1
                                peak_disk = max(peak_disk, disk_bytes(output))
                    cursor += 1
                    if wanted and cursor > max(wanted):
                        break
                audit.append(
                    {
                        "shard": name,
                        "source_sha256": receipt["sha256"],
                        "download_bytes": receipt["bytes"],
                        "candidates": len(wanted),
                        "rejected_before_scoring": dict(rejected),
                    }
                )
                del parquet, rows
                gc.collect()
                pa.default_memory_pool().release_unused()
            finally:
                # This is only the temporary shard created above, never user files or samples.
                local.unlink(missing_ok=True)
            print(
                json.dumps(
                    {
                        "shard": number,
                        "selected": len(entries),
                        "retained_mib": round(disk_bytes(output) / 1024**2, 2),
                        "peak_mib": round(peak_disk / 1024**2, 2),
                    }
                ),
                flush=True,
            )
    manifest = output / "manifest.csv"
    with manifest.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(
                asdict(
                    Entry(
                        id="",
                        path="",
                        label="",
                        split="",
                        speaker_id="",
                        origin_id="",
                        sha256="",
                        dataset="",
                        revision="",
                    )
                )
            ),
        )
        writer.writeheader()
        writer.writerows(asdict(e) for e in entries)
    load_manifest(manifest)  # Reject any accidental speaker/identity/hash split leakage.
    report = {
        "dataset": REPO,
        "revision": VERIFIED_REVISION,
        "seed": SEED,
        "selected": len(entries),
        "requested_per_class_per_split": per_class,
        "counts": {f"{split}/{label}": n for (split, label), n in counts.items()},
        "speakers": len({e.speaker_id for e in entries}),
        "peak_data_disk_bytes": peak_disk,
        "retained_data_bytes": disk_bytes(output),
        "disk_budget_bytes": DISK_BUDGET,
        "network_bytes_total": transferred,
        "schema": {"speaker": "label", "authenticity": "utt_type"},
        "label_map": TYPE_MAP,
        "audit": audit,
        "limitations": [
            "Pilot of selected affordable shards, not a full benchmark.",
            "Speaker-disjoint custom split of the original train release.",
            "Original video/recording groups unavailable; origin uses speaker proxy.",
            "Dialect/code-switch/generator/similarity and matched pairs unavailable.",
            "Only complete utterances 2–15s; float64 arrays stored as float32 WAV.",
        ],
    }
    (output / "source_receipt.json").write_text(json.dumps(report, indent=2) + "\n")
    (output / "source_rows.json").write_text(json.dumps(selected, indent=2) + "\n")
    if disk_bytes(output) > DISK_BUDGET:
        raise ValueError("DISK_BUDGET_EXCEEDED")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Small VSASV pilot; 256 MiB disk cap")
    parser.add_argument(
        "--snapshot", type=Path, default=ROOT / "benchmark-data/vsasv_snapshot.json"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--per-class", type=int, default=48)
    args = parser.parse_args()
    try:
        result = export(args.snapshot, args.output, args.per_class)
        print(json.dumps({k: v for k, v in result.items() if k != "audit"}))
        return 0
    except (ValueError, OSError, ImportError, httpx.HTTPError) as exc:
        print(json.dumps({"status": "IMPORT_FAILED", "type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
