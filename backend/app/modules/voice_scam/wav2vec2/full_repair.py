"""Deterministic, same-group replacements for explicitly approved Full candidates."""

import hashlib
import json
import math
import shutil
import time
from collections import Counter, defaultdict
from pathlib import Path

from ..benchmarking.import_vsasv import TYPE_MAP, VERIFIED_REVISION, source_identity
from ..benchmarking.score_manifest import DATASET_PROTOCOL, load_shared_manifest
from ..benchmarking.shared_data import _pilot_materialize, file_hash
from ..benchmarking.shared_plan import SEED, speaker_split
from .full_cohort import load_full_cohort
from .full_prepare import locked_rows, publish
from .run_state import Progress, atomic_json, read_json


def group(row):
    return row["partition"], row["binary_label"], row["utt_type"]


def pool_for_deficits(records, inventory_dir, metadata, failed_groups):
    """Keep existing full speakers in their original partition and pin source provenance."""
    original_sources = {row["source_file"] for row in records}
    original_shards = {row["source_shard"] for row in records}
    speaker_partitions = {row["speaker_id"]: row["partition"] for row in records}
    pools = defaultdict(list)
    seen = set(original_sources)
    for member in metadata["files"]:
        shard = member["path"]
        if not shard.endswith(".parquet"):
            continue
        item = read_json(inventory_dir / "metadata" / (Path(shard).stem + ".json"))
        if item["revision"] != VERIFIED_REVISION or item["source"] != member:
            raise ValueError("Reserve inventory provenance differs from the pinned dataset")
        for locator, row in enumerate(item["rows"]):
            source = row["file"]
            speaker, attack = row["label"], row["utt_type"]
            if speaker not in speaker_partitions or source in seen:
                continue
            split = speaker_partitions[speaker]
            if speaker_split(speaker) != split:
                raise ValueError("Reserve speaker disagrees with the frozen split")
            label = TYPE_MAP[attack]
            key = split, label, attack
            if key not in failed_groups:
                continue
            source_identity(row)
            identity = hashlib.sha256(
                f"{metadata['dataset']}@{VERIFIED_REVISION}:{source}".encode()
            ).hexdigest()[:24]
            seen.add(source)
            pools[key].append(
                {
                    "protocol_version": DATASET_PROTOCOL,
                    "dataset": metadata["dataset"],
                    "dataset_revision": VERIFIED_REVISION,
                    "source_shard": shard,
                    "source_sha256": member["lfs"]["sha256"],
                    "source_bytes": member["size"],
                    "row_id": locator,
                    "source_file": source,
                    "sample_id": identity,
                    "speaker_id": speaker,
                    "utt_type": attack,
                    "binary_label": label,
                    "partition": split,
                    "pilot_partition": None,
                    "path": f"audio/{identity}.wav",
                    "audio_sha256": None,
                    "sample_rate_hz": None,
                    "duration_seconds": None,
                    "status": "PROVISIONAL",
                    "origin_scope": "speaker_proxy",
                }
            )
    for rows in pools.values():
        rows.sort(
            key=lambda row: (
                row["source_shard"] not in original_shards,
                row["source_bytes"],
                row["source_shard"],
                hashlib.sha256(f"{SEED}:full-repair:{row['source_file']}".encode()).digest(),
            )
        )
    return pools


def read_outcomes(parent, records, proof):
    receipt = parent / "verified_audio.jsonl"
    if file_hash(receipt) != proof["audio_receipt_sha256"]:
        raise ValueError("Original Full audio receipt checksum changed")
    failed = defaultdict(list)
    known = {}
    with receipt.open(encoding="utf-8") as stream:
        for index, (row, line) in enumerate(zip(records, stream, strict=True)):
            outcome = json.loads(line)
            if any(
                outcome[k] != row[k] for k in ("sample_id", "partition", "binary_label", "utt_type")
            ):
                raise ValueError("Audio receipt row differs from the original list")
            if outcome["status"] == "VERIFIED":
                known[row["sample_id"]] = {
                    "sha256": outcome["audio_sha256"],
                    "sample_rate_hz": outcome["sample_rate_hz"],
                    "duration_seconds": outcome["duration_seconds"],
                }
            elif row["pilot_partition"] is not None:
                raise RuntimeError("A verified pilot row may not be replaced")
            else:
                failed[group(row)].append(index)
    return known, failed


def availability(pools, deficits):
    return {
        "/".join(key): {"required": len(lost), "available_before_audio_check": len(pools[key])}
        for key, lost in sorted(deficits.items())
        if len(pools[key]) < len(lost)
    }


def propose(pools, deficits, accepted, attempted, speakers, cap):
    selected = []
    reserved = speakers.copy()
    for key, lost in sorted(deficits.items()):
        missing = len(lost) - len(accepted[key])
        if missing <= 0:
            continue
        target = missing + max(24, math.ceil(missing * 0.35))
        queued = 0
        for row in pools[key]:
            speaker_label = (row["speaker_id"], row["binary_label"])
            if row["sample_id"] in attempted or reserved[speaker_label] >= cap:
                continue
            selected.append(row)
            reserved[speaker_label] += 1
            queued += 1
            if queued >= target:
                break
    return selected


def finish(root, parent, records, known, replacements, original_sha, metadata, commit):
    source = parent / "dataset_manifest.jsonl"
    protocol = root / "published"
    protocol.mkdir(exist_ok=True)
    manifest = protocol / "dataset_manifest.jsonl"
    staged = manifest.with_suffix(".tmp")
    mapping = protocol / "replacement_map.jsonl"
    changes = []
    original_pilot, _ = load_shared_manifest(source)
    with staged.open("w", encoding="utf-8") as stream:
        for index, original in enumerate(records):
            row = replacements.get(index, original)
            audio = known[row["sample_id"]]
            verified = {
                **row,
                "audio_sha256": audio["sha256"],
                "status": "VERIFIED",
                "sample_rate_hz": audio["sample_rate_hz"],
                "duration_seconds": audio["duration_seconds"],
            }
            if original["pilot_partition"] and verified != original:
                raise ValueError("Pilot metadata changed during repair")
            if index in replacements:
                if group(original) != group(verified):
                    raise ValueError("Repair changed label, attack type or split")
                changes.append(
                    {
                        "previous": original["sample_id"],
                        "replacement": row["sample_id"],
                        "partition": row["partition"],
                        "binary_label": row["binary_label"],
                        "utt_type": row["utt_type"],
                    }
                )
            records[index] = verified
            stream.write(json.dumps(verified, sort_keys=True, separators=(",", ":")) + "\n")
    staged.replace(manifest)
    repaired_pilot, sha = load_shared_manifest(manifest)
    if original_pilot != repaired_pilot:
        raise ValueError("Repaired manifest changed the official pilot")
    with mapping.open("w", encoding="utf-8") as stream:
        stream.writelines(json.dumps(row, separators=(",", ":")) + "\n" for row in changes)
    full_root = parent.parent / sha
    full_root.mkdir(exist_ok=True)
    shutil.copyfile(manifest, full_root / manifest.name)
    shutil.copyfile(mapping, full_root / mapping.name)
    original_info = read_json(parent / "dataset_info.json")
    info = {
        **original_info,
        "status": "VERIFIED",
        "full_audio_authorized": True,
        "manifest_sha256": sha,
        "parent_manifest_sha256": original_sha,
        "full_speakers": {
            split: len({row["speaker_id"] for row in records if row["partition"] == split})
            for split in ("train", "validation", "calibration", "test")
        },
        "replacement_policy": "same split, binary label and attack type, frozen pilot",
        "replacement_count": len(changes),
    }
    atomic_json(full_root / "dataset_info.json", info)
    result = publish(full_root, records, known, {}, sha, 0, metadata["seconds"], lambda: None)
    result.update(
        parent_manifest_sha256=original_sha,
        replacement_count=len(changes),
        audio_root_manifest_sha256=original_sha,
    )
    atomic_json(full_root / "full_integrity.json", result)
    load_full_cohort(full_root, sha)
    commit()
    return result


def repair(client, metadata, parent, inventory, original_sha, data_proof, deadline, commit):
    started = time.perf_counter()
    root = parent / "repair"
    root.mkdir(exist_ok=True)
    progress = Progress(root / "progress.json", commit, {"parent_manifest_sha256": original_sha})
    data_proof_from_volume = read_json(parent / "full_integrity.json")
    if data_proof != data_proof_from_volume or data_proof["checked"] != 50000:
        raise ValueError("Original 50,000-row audio check must be completed")
    records = locked_rows(parent, original_sha)
    known, deficits = read_outcomes(parent, records, data_proof)
    pools = pool_for_deficits(records, inventory, metadata, deficits)
    shortages = availability(pools, deficits)
    if shortages:
        progress.emit("REPAIR_CAPACITY", "WARNING", shortages=shortages)
    eligible = {key: slots for key, slots in deficits.items() if len(pools[key]) >= len(slots)}
    existing_speakers = Counter(
        (r["speaker_id"], r["binary_label"]) for r in records if r["sample_id"] in known
    )
    cap = read_json(parent / "dataset_info.json")["full"]["max_rows_per_speaker_per_label"]
    hashes = {row["sha256"] for row in known.values()}
    accepted = defaultdict(list)
    attempted = set()
    cache = root / "reserve_wavs"
    cache.mkdir(exist_ok=True)
    cached_receipt = cache / "pilot-audio-receipts.json"
    cached = read_json(cached_receipt) if cached_receipt.exists() else {}
    rejection_receipt = cache / "pilot-rejections.json"
    rejected = read_json(rejection_receipt) if rejection_receipt.exists() else {}
    needed = sum(len(ids) for ids in deficits.values())

    def checkpoint():
        if time.time() >= deadline - 300:
            commit()
            raise TimeoutError("Reached CPU repair time limit")
        commit()

    for attempt in range(1, 7):
        planned = propose(pools, eligible, accepted, attempted, existing_speakers, cap)
        if not planned:
            break
        progress.emit(
            "REPAIR_WAVS",
            attempt=attempt,
            total_samples=needed,
            samples_processed=sum(map(len, accepted.values())),
        )
        transient = [{**row, "pilot_partition": row["partition"]} for row in planned]
        _pilot_materialize(client, metadata, cache, transient, cached, rejected, checkpoint)
        for row in planned:
            identity, key = row["sample_id"], group(row)
            attempted.add(identity)
            item = cached.get(identity)
            if not item or row["source_file"] in rejected or item["sha256"] in hashes:
                continue
            if len(accepted[key]) >= len(deficits[key]):
                continue
            speaker_label = row["speaker_id"], row["binary_label"]
            if existing_speakers[speaker_label] >= cap:
                continue
            accepted[key].append(row)
            existing_speakers[speaker_label] += 1
            hashes.add(item["sha256"])
        if sum(map(len, accepted.values())) == needed:
            break
    remaining = {
        "/".join(key): len(slots) - len(accepted[key])
        for key, slots in deficits.items()
        if len(accepted[key]) != len(slots)
    }
    if remaining:
        result = {
            "status": "BLOCKED_SAME_GROUP",
            "parent_manifest_sha256": original_sha,
            "original_verified": len(known),
            "verified_replacements_ready": sum(map(len, accepted.values())),
            "requested_replacements": needed,
            "shortages_before_audio_check": shortages,
            "shortages_after_audio_check": remaining,
        }
        atomic_json(
            root / "verified_replacement_candidates.json",
            {
                "/".join(key): [row["sample_id"] for row in choices]
                for key, choices in accepted.items()
            },
        )
        atomic_json(root / "repair_report.json", result)
        progress.emit("REPAIR_CAPACITY", result["status"], shortages=remaining)
        return result
    replacements = {}
    for key, slots in deficits.items():
        for slot, row in zip(slots, accepted[key], strict=True):
            wav = parent / row["path"]
            item = cached[row["sample_id"]]
            if not wav.exists():
                temporary = wav.with_suffix(".repair")
                shutil.copyfile(cache / row["path"], temporary)
                temporary.replace(wav)
            if file_hash(wav) != item["sha256"]:
                raise ValueError("Repaired WAV checksum mismatch")
            replacements[slot] = row
            known[row["sample_id"]] = item
        checkpoint()
    result = finish(
        root,
        parent,
        records,
        known,
        replacements,
        original_sha,
        {"seconds": time.perf_counter() - started},
        commit,
    )
    atomic_json(root / "repair_report.json", result)
    progress.emit(
        "REPAIR_PUBLISHED",
        result["status"],
        new_manifest_sha256=result["source_manifest_sha256"],
        samples_processed=50000,
        total_samples=50000,
    )
    return result
