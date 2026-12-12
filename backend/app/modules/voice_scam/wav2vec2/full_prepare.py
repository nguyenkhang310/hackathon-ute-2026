"""Materialize every row from the frozen full candidate in a separate private root."""

import json
import shutil
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from ..benchmarking.import_vsasv import VERIFIED_REVISION
from ..benchmarking.score_manifest import load_shared_manifest
from ..benchmarking.shared_data import _pilot_materialize, _read_protocol, file_hash
from .full_cohort import FULL_COUNTS, FULL_SIZE
from .run_state import Progress, atomic_json, read_json


def locked_rows(protocol, expected_sha):
    _, actual = load_shared_manifest(protocol / "dataset_manifest.jsonl")
    if actual != expected_sha:
        raise ValueError("Input differs from the owner's frozen candidate SHA-256")
    records, info = _read_protocol(protocol)
    counts = Counter(f"{row['partition']}/{row['binary_label']}" for row in records)
    if len(records) != FULL_SIZE or counts != FULL_COUNTS or counts != info["full_counts"]:
        raise ValueError("Frozen full sample count or split quota changed")
    return records


def copy_pilot_audio(pilot_root, full_root, records, commit, progress):
    """Copy verified WAVs on the same Volume to keep the official pilot directory immutable."""
    pilot = [row for row in records if row["status"] == "VERIFIED"]
    if len(pilot) != 8000:
        raise ValueError("Expected 8,000 inputs with pre-existing verified WAVs")
    (full_root / "audio").mkdir(parents=True, exist_ok=True)
    receipt = full_root / "pilot-audio-receipts.json"
    cached = read_json(receipt) if receipt.exists() else {}

    def copy(row):
        source = pilot_root / row["path"]
        target = full_root / row["path"]
        if source.is_symlink() or target.is_symlink():
            raise ValueError("Audio cache symlink forbidden")
        if not target.exists():
            temporary = target.with_suffix(".copy")
            shutil.copyfile(source, temporary)
            if file_hash(temporary) != row["audio_sha256"]:
                raise ValueError("Official pilot WAV checksum mismatch")
            temporary.replace(target)
        elif file_hash(target) != row["audio_sha256"]:
            raise ValueError("Existing full WAV differs from the frozen pilot WAV")
        return row["sample_id"], {
            "id": row["sample_id"],
            "path": row["path"],
            "sha256": row["audio_sha256"],
            "dataset": row["dataset"],
            "revision": row["dataset_revision"],
            "sample_rate_hz": row["sample_rate_hz"],
            "duration_seconds": row["duration_seconds"],
        }

    with ThreadPoolExecutor(max_workers=12) as pool:
        for offset in range(0, len(pilot), 512):
            cached.update(pool.map(copy, pilot[offset : offset + 512]))
            atomic_json(receipt, cached)
            commit()
            progress.emit(
                "REUSE_PILOT_AUDIO",
                force=False,
                samples_processed=min(offset + 512, len(pilot)),
                total_samples=len(pilot),
            )


def publish(root, records, hashes, rejections, source_hash, downloaded, seconds, commit):
    """Publish only verification metadata for the unchanged candidate, including all failures."""
    seen = set()
    failed = Counter()
    valid_by_split = Counter()
    duplicates = 0
    pilot_hashes = {
        row["audio_sha256"]: row["sample_id"]
        for row in records
        if row.get("pilot_partition") and row.get("audio_sha256")
    }
    temporary = root / "verified_audio.tmp"
    with temporary.open("w", encoding="utf-8") as stream:
        for row in records:
            audio = hashes.get(row["sample_id"])
            failure = rejections.get(row["source_file"])
            if not failure and audio is None:
                failure = "missing_audio"
            if not failure and (
                audio["sha256"] in seen
                or pilot_hashes.get(audio["sha256"], row["sample_id"]) != row["sample_id"]
            ):
                repeats_digest = "duplicate_audio_sha256"
                duplicates += 1
                failure = repeats_digest
            if failure:
                failed[f"{row['partition']}/{row['binary_label']}/{failure}"] += 1
            else:
                seen.add(audio["sha256"])
                valid_by_split[row["partition"]] += 1
            stream.write(
                json.dumps(
                    {
                        "sample_id": row["sample_id"],
                        "partition": row["partition"],
                        "binary_label": row["binary_label"],
                        "utt_type": row["utt_type"],
                        "audio_sha256": audio["sha256"] if audio else None,
                        "sample_rate_hz": audio["sample_rate_hz"] if audio else None,
                        "duration_seconds": audio["duration_seconds"] if audio else None,
                        "status": "REJECTED" if failure else "VERIFIED",
                        "reason": failure,
                    },
                    separators=(",", ":"),
                    allow_nan=False,
                )
                + "\n"
            )
    receipt = root / "verified_audio.jsonl"
    temporary.replace(receipt)
    result = {
        "status": "FULL_AUDIO_VERIFIED" if not failed else "BLOCKED_DATA",
        "source_manifest_sha256": source_hash,
        "audio_receipt_sha256": file_hash(receipt),
        "dataset_revision": VERIFIED_REVISION,
        "checked": len(records),
        "verified": sum(valid_by_split.values()),
        "verified_by_split": dict(valid_by_split),
        "rejected": sum(failed.values()),
        "rejections": dict(failed),
        "duplicate_audio": duplicates,
        "bytes_downloaded_this_call": downloaded,
        "seconds": seconds,
    }
    atomic_json(root / "full_integrity.json", result)
    commit()
    return result


def prepare_full(client, metadata, pilot_root, root, protocol, expected_sha, commit, deadline):
    start = time.perf_counter()
    root.mkdir(parents=True, exist_ok=True)
    progress = Progress(root / "progress.json", commit, {"manifest_sha256": expected_sha})
    result_path = root / "full_integrity.json"
    if result_path.is_file():
        result = read_json(result_path)
        if result["source_manifest_sha256"] != expected_sha:
            raise ValueError("Full cache contains a different source manifest")
        return result
    records = locked_rows(protocol, expected_sha)
    if metadata["revision"] != VERIFIED_REVISION or metadata["dataset"] != records[0]["dataset"]:
        raise ValueError("Hugging Face inventory differs from the frozen manifest")
    for filename in ("dataset_manifest.jsonl", "dataset_info.json"):
        target = root / filename
        if not target.exists():
            temporary = target.with_suffix(".copy")
            shutil.copyfile(protocol / filename, temporary)
            temporary.replace(target)
        elif file_hash(protocol / filename) != file_hash(target):
            raise ValueError("Full cache is linked to a different original manifest")
    progress.emit("REUSE_PILOT_AUDIO", total_samples=8000)
    marker = root / "pilot_reused.json"
    if not marker.exists():
        copy_pilot_audio(pilot_root, root, records, commit, progress)
        atomic_json(marker, {"samples": 8000, "manifest_sha256": expected_sha})
        commit()
    # The exporter computes each hash before writing and commits the WAV with its receipt.
    # Resume from those receipts instead of rereading all previously checked audio.
    known = read_json(root / "pilot-audio-receipts.json")
    expected = {row["sample_id"]: row for row in records}
    for identity, cached in known.items():
        row = expected.get(identity)
        if (
            row is None
            or cached["id"] != identity
            or cached["path"] != row["path"]
            or cached["dataset"] != row["dataset"]
            or cached["revision"] != row["dataset_revision"]
            or (row["audio_sha256"] is not None and row["audio_sha256"] != cached["sha256"])
        ):
            raise ValueError("Committed audio receipt differs from the frozen sample")
    rejected_path = root / "pilot-rejections.json"
    rejected = read_json(rejected_path) if rejected_path.exists() else {}

    def checkpoint():
        if time.time() > deadline - 120:
            commit()
            raise TimeoutError("Stopped CPU preparation before the training deadline")
        progress.emit(
            "VERIFY_FULL_AUDIO",
            force=False,
            samples_processed=len(known) + len(rejected),
            total_samples=FULL_SIZE,
        )
        commit()

    # The shared reader treats a truthy pilot_partition as an export selector.
    # This transient view includes every row while leaving all stored membership untouched.
    selected = [{**row, "pilot_partition": row["partition"]} for row in records]
    progress.emit(
        "VERIFY_FULL_AUDIO", samples_processed=len(known) + len(rejected), total_samples=FULL_SIZE
    )
    downloaded = _pilot_materialize(client, metadata, root, selected, known, rejected, checkpoint)
    result = publish(
        root,
        records,
        known,
        rejected,
        expected_sha,
        downloaded,
        time.perf_counter() - start,
        commit,
    )
    progress.emit(
        "FULL_AUDIO_CHECK",
        result["status"],
        samples_processed=FULL_SIZE,
        total_samples=FULL_SIZE,
        verified=result["verified"],
        rejected=result["rejected"],
    )
    return result
