"""Deterministic VSASV sampling using verified source metadata and private artifacts."""

import hashlib
import io
import json
import shutil
import time
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import httpx

from .import_vsasv import PILOT_SHARDS, VERIFIED_REVISION
from .manifest import read_float_wav
from .vsasv import REPO


def atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


class RangeFile(io.RawIOBase):
    """Bounded HTTP byte ranges let Arrow read only metadata columns."""

    def __init__(self, client, url: str, size: int):
        self.client, self.url, self.size, self.position = client, url, size, 0
        self.transferred = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        if whence not in (0, 1, 2):
            raise ValueError("Invalid seek origin")
        position = (
            offset if whence == 0 else self.position + offset if whence == 1 else self.size + offset
        )
        if position < 0:
            raise ValueError("Invalid range")
        self.position = position
        return position

    def read(self, size=-1):
        size = min(self.size - self.position, size if size >= 0 else self.size)
        if size <= 0:
            return b""
        if size > 8 * 1024 * 1024:
            raise ValueError("Metadata range exceeds cap")
        start, end = self.position, self.position + size - 1
        content = bytearray()
        with self.client.stream(
            "GET", self.url, headers={"Range": f"bytes={start}-{end}"}
        ) as response:
            if (
                response.status_code != 206
                or response.headers.get("content-range") != f"bytes {start}-{end}/{self.size}"
            ):
                raise ValueError("Source did not honor bounded range")
            for chunk in response.iter_bytes(65536):
                content.extend(chunk)
                if len(content) > size:
                    raise ValueError("Range exceeded byte cap")
        if len(content) != size:
            raise ValueError("Truncated range")
        self.position += size
        self.transferred += size
        return bytes(content)


def shard_metadata(client, metadata, item):
    import pyarrow.parquet as pq  # type: ignore[import-not-found,import-untyped]

    url = f"https://huggingface.co/datasets/{REPO}/resolve/{metadata['revision']}/{item['path']}"
    stream = RangeFile(client, url, item["size"])
    parquet = pq.ParquetFile(stream, pre_buffer=False)
    rows = parquet.read(columns=["file", "label", "utt_type"], use_threads=False).to_pylist()
    for row in rows:
        if any(not isinstance(row.get(key), str) for key in ("file", "label", "utt_type")):
            raise ValueError("Source metadata schema changed")
    return rows, stream.transferred


def inspect_source(client, metadata, root: Path):
    if metadata["revision"] != VERIFIED_REVISION:
        raise ValueError("Source revision needs review")
    shards = [f for f in metadata["files"] if f["path"].endswith(".parquet")]
    rows, transferred = shard_metadata(client, metadata, shards[0])
    result = {
        "status": "ACCESS_VERIFIED",
        "dataset": REPO,
        "revision": metadata["revision"],
        "shards": len(shards),
        "metadata_network_bytes": transferred,
        "example_metadata": rows[:5],
        "source_card": (root / "SOURCE_README.md").read_text(),
    }
    (root / "inspection.json").write_text(json.dumps(result, indent=2))
    return result


def survey(client, metadata, root: Path, commit=lambda: None):
    """Read only metadata columns; resume each independently verified shard."""
    if metadata["revision"] != VERIFIED_REVISION or metadata["dataset"] != REPO:
        raise ValueError("Source revision needs review")
    cache = root / "metadata"
    cache.mkdir(exist_ok=True)
    shards = sorted(
        (x for x in metadata["files"] if x["path"].endswith(".parquet")), key=lambda x: x["path"]
    )
    started = time.monotonic()

    def fetch(item):
        destination = cache / (Path(item["path"]).stem + ".json")
        if destination.exists():
            receipt = json.loads(destination.read_text())
            if receipt["revision"] != VERIFIED_REVISION or receipt["source"] != item:
                raise ValueError("Metadata cache fingerprint mismatch")
            return receipt
        for attempt in range(3):
            try:
                rows, transferred = shard_metadata(client, metadata, item)
                break
            except (httpx.HTTPError, ValueError) as exc:
                safe = (
                    str(exc)
                    if str(exc)
                    in {
                        "Source did not honor bounded range",
                        "Truncated range",
                        "Metadata range exceeds cap",
                        "Range exceeded byte cap",
                    }
                    else type(exc).__name__
                )
                print(
                    json.dumps(
                        {
                            "stage": "metadata_retry",
                            "shard": item["path"],
                            "reason": safe,
                            "attempt": attempt + 1,
                        }
                    ),
                    flush=True,
                )
                if attempt == 2:
                    raise ValueError("METADATA_READ_FAILED") from None
                time.sleep(5 * 2**attempt)
        receipt = {
            "revision": VERIFIED_REVISION,
            "source": item,
            "network_bytes": transferred,
            "rows": rows,
        }
        atomic_json(destination, receipt)
        return receipt

    receipts = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for offset in range(0, len(shards), 16):
            batch = shards[offset : offset + 16]
            changed = any(
                not (cache / (Path(item["path"]).stem + ".json")).exists() for item in batch
            )
            jobs = {pool.submit(fetch, item): item["path"] for item in batch}
            for future in as_completed(jobs):
                receipts[jobs[future]] = future.result()
            # Every writer in this batch has closed its file before Volume sync.
            if changed:
                commit()
            print(json.dumps({"stage": "metadata", "shards": len(receipts)}), flush=True)
    rows = []
    pilot_speakers = set()
    for number, item in enumerate(shards):
        source = receipts[item["path"]]
        for index, row in enumerate(source["rows"]):
            speaker = row["label"]
            if number in PILOT_SHARDS:
                pilot_speakers.add(speaker)
            rows.append({**row, "shard": item["path"], "row": index, "shard_size": item["size"]})
    if len({x["file"] for x in rows}) != len(rows):
        raise ValueError("Duplicate source file IDs")
    result = {
        "status": "SURVEY_COMPLETE",
        "dataset": REPO,
        "revision": VERIFIED_REVISION,
        "examples": len(rows),
        "speakers": len({x["label"] for x in rows}),
        "utt_type": dict(Counter(x["utt_type"] for x in rows)),
        "speaker_prefix_mismatches": sum(x["file"].split("/")[0] != x["label"] for x in rows),
        "pilot_excluded_test_speakers": sorted(pilot_speakers),
        "metadata_network_bytes": sum(x["network_bytes"] for x in receipts.values()),
        "survey_seconds_this_run": time.monotonic() - started,
        "grouping": "speaker_proxy; original recording provenance unavailable",
        "license": "cc-by-nc-4.0; private noncommercial research, cite source",
    }
    atomic_json(root / "survey.json", result)
    commit()
    return rows, result


def build(client, metadata, root: Path, target: int, commit=lambda: None):
    """Export selected utterances one checksum-verified shard at a time."""
    import csv
    import gc
    from dataclasses import asdict

    import numpy as np  # type: ignore[import-not-found]
    import pyarrow.parquet as pq  # type: ignore[import-not-found,import-untyped]

    from .import_vsasv import float_wav
    from .manifest import Entry, validate_groups
    from .score_manifest import load_shared_manifest
    from .shared_plan import plan
    from .vsasv import download_file

    if target not in (5000, 20000):
        raise ValueError("Supported targets: 5000 or 20000")
    started = time.monotonic()
    rows, summary = survey(client, metadata, root, commit)
    # Keep headroom for source clips outside the declared 2–15s cohort. This selection
    # uses metadata only, before any model scores. Pilot resumes retain their original plan.
    pool_target = 28000 if target == 20000 else target
    chosen, selection = plan(
        rows,
        target=pool_target,
        excluded_test_speakers=set(summary["pilot_excluded_test_speakers"]),
    )
    fingerprint = hashlib.sha256(json.dumps(chosen, sort_keys=True).encode()).hexdigest()
    plan_path = root / f"plan-{target}.json"
    if plan_path.exists():
        previous = json.loads(plan_path.read_text())
        if previous["sha256"] != fingerprint:
            raise ValueError("Resume plan changed; review and use a new namespace")
    else:
        atomic_json(plan_path, {"sha256": fingerprint, "selection": selection, "rows": chosen})
    commit()
    audio_dir, cache = root / "audio", root / "temporary-shard"
    audio_dir.mkdir(exist_ok=True)
    cache.mkdir(exist_ok=True)
    progress = root / f"progress-{target}"
    progress.mkdir(exist_ok=True)
    members = {x["path"]: x for x in metadata["files"]}
    groups: dict[str, dict[int, dict[str, Any]]] = {}
    for row in chosen:
        groups.setdefault(row["shard"], {})[row["row"]] = row
    entries: list[Entry] = []
    provenance: list[dict[str, Any]] = []
    audits: list[dict[str, Any]] = []
    for name, wanted in sorted(groups.items()):
        marker = progress / (Path(name).stem + ".json")
        if marker.exists():
            state = json.loads(marker.read_text())
            if state["plan_sha256"] != fingerprint:
                raise ValueError("Resume shard plan mismatch")
            for saved in state["entries"]:
                path = root / saved["path"]
                if hashlib.sha256(path.read_bytes()).hexdigest() != saved["sha256"]:
                    raise ValueError("Resume audio checksum mismatch")
        else:
            item = members[name]
            expected = (item.get("lfs") or {}).get("sha256")
            if (
                not isinstance(expected, str)
                or len(expected) != 64
                or any(c not in "0123456789abcdef" for c in expected)
                or type(item.get("size")) is not int
                or item["size"] <= 0
            ):
                raise ValueError("Pinned LFS checksum and size required")
            local = cache / Path(name).name
            if local.exists():
                if hashlib.sha256(local.read_bytes()).hexdigest() != expected:
                    raise ValueError("Cached shard checksum mismatch")
                receipt = {"bytes": local.stat().st_size, "sha256": expected}
            else:
                receipt = download_file(client, metadata, name, cache, 1024**3)
                if receipt["status"] != "DOWNLOADED_NOT_EVALUATED":
                    raise ValueError(receipt["status"])
                if receipt["sha256"] != expected or receipt["bytes"] != item["size"]:
                    raise ValueError("Downloaded shard differs from pinned inventory")
            state = {
                "plan_sha256": fingerprint,
                "source_shard": name,
                "source_sha256": receipt["sha256"],
                "download_bytes": receipt["bytes"],
                "entries": [],
                "source_rows": [],
                "rejected": {},
            }
            parquet = pq.ParquetFile(local, memory_map=True, pre_buffer=False)
            if set(parquet.schema_arrow.names) != {"file", "audio", "label", "utt_type"}:
                raise ValueError("Source schema changed")
            rejected: Counter[str] = Counter()
            for index, batch in enumerate(parquet.iter_batches(batch_size=1, use_threads=False)):
                if index not in wanted:
                    continue
                row = wanted[index]
                observed = batch.to_pylist()[0]
                if any(observed[k] != row[k] for k in ("file", "label", "utt_type")):
                    raise ValueError("Metadata/audio source mismatch")
                audio = observed["audio"]
                rate = audio["sampling_rate"]
                samples = np.asarray(audio["array"], dtype=np.float32)
                if (
                    type(rate) is not int
                    or not 8000 <= rate <= 192000
                    or samples.ndim != 1
                    or not np.isfinite(samples).all()
                ):
                    rejected["invalid_audio"] += 1
                    continue
                if not 2 <= len(samples) / rate <= 15:
                    rejected["outside_2_to_15_seconds"] += 1
                    continue
                data = float_wav(samples, rate)
                if len(data) > 10 * 1024**2:
                    rejected["audio_exceeds_10MiB"] += 1
                    continue
                identity = hashlib.sha256(
                    f"{REPO}@{VERIFIED_REVISION}:{row['file']}".encode()
                ).hexdigest()[:24]
                digest = hashlib.sha256(data).hexdigest()
                destination = audio_dir / f"{identity}.wav"
                if destination.exists():
                    if hashlib.sha256(destination.read_bytes()).hexdigest() != digest:
                        raise ValueError("Existing audio content differs")
                else:
                    temporary = destination.with_suffix(".part")
                    temporary.write_bytes(data)
                    temporary.replace(destination)
                entry = Entry(
                    id=identity,
                    path=f"audio/{identity}.wav",
                    label=row["normalized_label"],
                    split=row["split"],
                    speaker_id=row["label"],
                    origin_id=f"speaker:{row['label']}",
                    sha256=digest,
                    dataset=REPO,
                    revision=VERIFIED_REVISION,
                    official_split="train",
                    attack_type=row["utt_type"],
                    origin_scope="speaker_proxy",
                )
                state["entries"].append(asdict(entry))
                state["source_rows"].append(
                    {**row, "id": identity, "sampling_rate": rate, "seconds": len(samples) / rate}
                )
            del parquet
            gc.collect()
            state["rejected"] = dict(rejected)
            atomic_json(marker, state)
            # Only this tool's temporary shard is removed. The audio plus receipt are
            # committed together below; an interrupted batch can safely redownload.
            local.unlink(missing_ok=True)
        entries.extend(Entry(**entry) for entry in state["entries"])
        provenance.extend(state["source_rows"])
        audits.append({k: v for k, v in state.items() if k not in ("entries", "source_rows")})
        if len(audits) % 4 == 0 or len(audits) == len(groups):
            commit()
        print(
            json.dumps(
                {
                    "stage": "export",
                    "target": target,
                    "samples": len(entries),
                    "completed_shards": len(audits),
                    "total_shards": len(groups),
                }
            ),
            flush=True,
        )
    # Identical PCM/WAV cannot appear twice, even within a split.
    unique: dict[str, Entry] = {}
    for entry in sorted(entries, key=lambda x: x.id):
        existing = unique.get(entry.sha256)
        if existing and (existing.split != entry.split or existing.label != entry.label):
            raise ValueError(
                "Duplicate audio conflicts with split/label; no final manifest published"
            )
        unique.setdefault(entry.sha256, entry)
    entries = list(unique.values())
    if target == 20000:
        quotas = {"train": 7000, "validation": 1000, "calibration": 500, "test": 1500}
        kept: list[Entry] = []
        for split, per_label in quotas.items():
            for label in ("bonafide", "spoof"):
                pool = sorted(
                    (e for e in entries if e.split == split and e.label == label),
                    key=lambda e: hashlib.sha256(("final-v1:" + e.id).encode()).digest(),
                )
                kept.extend(pool[:per_label])
        entries = kept
    if not entries:
        raise ValueError("No valid audio exported")
    validate_groups(entries)
    manifest = root / f"manifest-{target}.csv"
    temporary_manifest = manifest.with_suffix(".tmp")
    with temporary_manifest.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(asdict(entries[0])))
        writer.writeheader()
        writer.writerows(asdict(entry) for entry in entries)
    load_shared_manifest(temporary_manifest)
    temporary_manifest.replace(manifest)
    report = {
        "status": "COMPLETE" if len(entries) == target else "PARTIAL",
        "dataset": REPO,
        "revision": VERIFIED_REVISION,
        "requested": target,
        "selected": len(entries),
        "plan_sha256": fingerprint,
        "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "counts": dict(Counter(f"{e.split}/{e.label}" for e in entries)),
        "speakers": len({e.speaker_id for e in entries}),
        "utt_type": dict(Counter(e.attack_type for e in entries)),
        "audio_bytes": sum((root / e.path).stat().st_size for e in entries),
        "download_bytes": sum(x["download_bytes"] for x in audits),
        "seconds_this_run": time.monotonic() - started,
        "selection": selection,
        "audit": audits,
        "limitations": [
            "Speaker proxy only; original recording/pairs unverified.",
            "Source release incomplete per dataset card; no TTS taxonomy.",
            "Pilot exclusion conservatively includes entire eight pilot shards.",
            "Original float64 converted to float32 WAV, no int16 quantization.",
            "2–15 second mono utterances only; no score-based filtering.",
            "Private noncommercial CC-BY-NC-4.0 research; source citation required.",
        ],
    }
    retained_ids = {e.id for e in entries}
    atomic_json(
        root / f"source-rows-{target}.json", [r for r in provenance if r["id"] in retained_ids]
    )
    atomic_json(root / f"report-{target}.json", report)
    commit()
    return {k: v for k, v in report.items() if k not in ("audit", "selection")}


def pack(root: Path, target: int, commit=lambda: None) -> dict[str, Any]:
    """Publish one lossless download bundle, never the raw shard/cache directory."""
    import tarfile

    from .manifest import resolve_audio
    from .score_manifest import load_shared_manifest

    manifest = root / ("dataset_manifest.jsonl" if target == 8000 else f"manifest-{target}.csv")
    entries, manifest_hash = load_shared_manifest(manifest)
    report_name = "dataset_info.json" if target == 8000 else f"report-{target}.json"
    report = json.loads((root / report_name).read_text())
    count_key = "pilot_samples" if target == 8000 else "selected"
    if manifest_hash != report["manifest_sha256"] or len(entries) != report[count_key]:
        raise ValueError("Manifest/report fingerprint mismatch")
    destination = root / f"vsasv-{target}.tar.gz"
    receipt_path = root / f"vsasv-{target}.bundle.json"
    if destination.exists() and receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if (
            receipt["manifest_sha256"] == manifest_hash
            and file_hash(destination) == receipt["sha256"]
        ):
            return receipt
        raise ValueError("Existing bundle fingerprint mismatch")
    temporary = destination.with_suffix(".part")
    try:
        with tarfile.open(temporary, "w:gz", compresslevel=1) as archive:
            metadata_files = (
                ("dataset_manifest.jsonl", "dataset_info.json", "SOURCE_README.md")
                if target == 8000
                else (
                    "SOURCE_README.md",
                    "snapshot.json",
                    "survey.json",
                    f"manifest-{target}.csv",
                    f"report-{target}.json",
                    f"source-rows-{target}.json",
                )
            )
            for name in metadata_files:
                archive.add(root / name, arcname=name, recursive=False)
            for entry in entries:
                source = resolve_audio(root, entry)
                archive.add(source, arcname=entry.path, recursive=False)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    temporary.replace(destination)
    receipt = {
        "status": "BUNDLE_VERIFIED",
        "file": destination.name,
        "samples": len(entries),
        "bytes": destination.stat().st_size,
        "sha256": file_hash(destination),
        "manifest_sha256": manifest_hash,
    }
    atomic_json(receipt_path, receipt)
    commit()
    return receipt


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


PROTOCOL = "shipcode-vsasv-v2"
PILOT_AUDIO_FIELDS = ("sample_rate_hz", "duration_seconds")


def _silent(samples: Sequence[float]) -> bool:
    # Same RMS boundary as the runtime, at the source sampling rate.
    energy_floor = len(samples) * 0.001**2
    try:
        import numpy as np
    except ImportError:
        return sum(sample * sample for sample in samples) < energy_floor
    values = np.asarray(samples)
    return bool(np.einsum("i,i->", values, values, dtype=np.float64) < energy_floor)


def _protocol_write(root: Path, records: list[dict], info: dict) -> dict:
    """Publish metadata only. A verified pilot does not make the full cohort final."""
    manifest = root / "dataset_manifest.jsonl"
    temporary = manifest.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")
    pilot = [r for r in records if r["pilot_partition"]]
    full_counts = Counter(f"{r['partition']}/{r['binary_label']}" for r in records)
    pilot_counts = Counter(f"{r['pilot_partition']}/{r['binary_label']}" for r in pilot)
    pilot_speakers = {
        part: len({r["speaker_id"] for r in pilot if r["pilot_partition"] == part})
        for part in ("train", "validation", "calibration", "evaluation")
    }
    pilot_splits: dict[str, str] = {}
    full_splits: dict[str, str] = {}
    duplicate_hashes: dict[str, dict] = {}
    identities: set[str] = set()
    source_files: set[str] = set()
    from .import_vsasv import TYPE_MAP

    for record in records:
        if record["source_file"] in source_files:
            temporary.unlink(missing_ok=True)
            raise ValueError("Duplicate source file")
        source_files.add(record["source_file"])
        if TYPE_MAP.get(record["utt_type"]) != record["binary_label"]:
            temporary.unlink(missing_ok=True)
            raise ValueError("Inconsistent label mapping")
        if record["sample_id"] in identities:
            temporary.unlink(missing_ok=True)
            raise ValueError("Duplicate sample ID")
        identities.add(record["sample_id"])
        previous_full = full_splits.setdefault(record["speaker_id"], record["partition"])
        if previous_full != record["partition"]:
            temporary.unlink(missing_ok=True)
            raise ValueError("Full speaker leakage")
        if record["pilot_partition"]:
            previous = pilot_splits.setdefault(record["speaker_id"], record["pilot_partition"])
            if previous != record["pilot_partition"] or record["partition"] == "test":
                temporary.unlink(missing_ok=True)
                raise ValueError("Pilot speaker leakage")
        digest = record["audio_sha256"]
        if record["status"] == "VERIFIED" and (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(c not in "0123456789abcdef" for c in digest)
        ):
            temporary.unlink(missing_ok=True)
            raise ValueError("Verified audio requires SHA256")
        if digest:
            previous_record = duplicate_hashes.setdefault(digest, record)
            if previous_record["sample_id"] != record["sample_id"]:
                temporary.unlink(missing_ok=True)
                raise ValueError("Duplicate audio; canonical rejection review required")
    expected = {"train": 5600, "validation": 800, "calibration": 400, "evaluation": 1200}
    complete = all(
        pilot_counts[f"{part}/{label}"] == count // 2
        for part, count in expected.items()
        for label in ("bonafide", "spoof")
    ) and all(r["status"] == "VERIFIED" for r in pilot)
    result = {
        **info,
        "protocol_version": PROTOCOL,
        "status": "PROVISIONAL",
        "dataset": REPO,
        "dataset_revision": VERIFIED_REVISION,
        "manifest_sha256": file_hash(temporary),
        "samples": len(records),
        "full_counts": dict(full_counts),
        "full_speakers": {
            p: len({r["speaker_id"] for r in records if r["partition"] == p})
            for p in ("train", "validation", "calibration", "test")
        },
        "pilot_status": "VERIFIED" if complete else "PROVISIONAL",
        "pilot_samples": len(pilot),
        "pilot_counts": dict(pilot_counts),
        "pilot_speakers": pilot_speakers,
        "pilot_utt_type": dict(Counter(r["utt_type"] for r in pilot)),
        "verified_pilot_samples": sum(r["status"] == "VERIFIED" for r in pilot),
        "original_recording_disjointness": "NOT_VERIFIED; speaker proxy only",
        "tts_taxonomy": "NOT_PRESENT in utt_type; do not infer TTS from spoof",
        "license": "CC-BY-NC-4.0; private noncommercial research with source attribution",
        "full_audio_authorized": False,
        "audio_format": "IEEE float32 WAV at source rate; gzip lossless packaging",
    }
    temporary.replace(manifest)
    atomic_json(root / "dataset_info.json", result)
    return result


def _known_audio(root: Path, invalid: dict[str, str] | None = None) -> dict[str, dict]:
    """Read committed receipts from earlier exports, without rewriting any cache."""
    known: dict[str, dict] = {}
    for folder in sorted(root.glob("progress-*")):
        for marker in sorted(folder.glob("*.json")):
            state = json.loads(marker.read_text())
            for entry in state.get("entries", []):
                if entry.get("revision") == VERIFIED_REVISION and entry.get("dataset") == REPO:
                    known[entry["id"]] = entry
    receipt = root / "pilot-audio-receipts.json"
    if receipt.exists():
        known.update(json.loads(receipt.read_text()))

    resolved_root = root.resolve()

    def verify(
        item: tuple[str, dict[str, Any]],
    ) -> tuple[str, dict[str, Any] | None, str | None] | None:
        identity, entry = item
        if (
            len(identity) != 24
            or any(c not in "0123456789abcdef" for c in identity)
            or entry.get("path") != f"audio/{identity}.wav"
        ):
            raise ValueError("Invalid cached audio path/ID")
        path = root / entry["path"]
        if path.is_symlink() or not path.resolve().is_relative_to(resolved_root):
            raise ValueError("Cached audio symlink forbidden")
        if path.is_file():
            with path.open("rb") as stream:
                wav = stream.read(10 * 1024**2 + 1)
            if len(wav) > 10 * 1024**2:
                return identity, None, "audio_exceeds_10MiB"
            if hashlib.sha256(wav).hexdigest() != entry["sha256"]:
                raise ValueError("Cached audio checksum mismatch")
            try:
                samples, rate = read_float_wav(wav)
            except ValueError:
                return identity, None, "invalid_cached_audio"
            if _silent(samples):
                return identity, None, "silent_or_too_quiet"
            return (
                identity,
                {**entry, "sample_rate_hz": rate, "duration_seconds": len(samples) / rate},
                None,
            )
        return None

    # Volume latency dominates thousands of small files; bounded parallel verification
    # retains content checks without serial network round trips for every WAV.
    with ThreadPoolExecutor(max_workers=8) as pool:
        checked = {}
        for result in pool.map(verify, known.items()):
            if result is None:
                continue
            identity, entry, error = result
            if entry is not None:
                checked[identity] = entry
            elif invalid is not None and error is not None:
                invalid[identity] = error
        return checked


def make_protocol(client, metadata: dict, root: Path, commit=lambda: None) -> dict:
    from .shared_plan import plan_protocol

    if metadata["revision"] != VERIFIED_REVISION or metadata["dataset"] != REPO:
        raise ValueError("Source revision needs review")
    destination = root / "dataset_manifest.jsonl"
    if destination.exists():
        # Never regenerate a cohort silently after publication, even before training.
        return _read_protocol(root)[1]
    members = {x["path"]: x for x in metadata["files"]}
    rows: list[dict[str, Any]] = []
    shards = sorted(p for p in members if p.endswith(".parquet"))
    if all((root / "metadata" / (Path(p).stem + ".json")).exists() for p in shards):
        # Safe alongside the legacy exporter: only reads immutable metadata receipts.
        for name in shards:
            receipt = json.loads((root / "metadata" / (Path(name).stem + ".json")).read_text())
            if receipt["revision"] != VERIFIED_REVISION or receipt["source"] != members[name]:
                raise ValueError("Metadata cache fingerprint mismatch")
            rows.extend(
                {**r, "shard": name, "row": i, "shard_size": members[name]["size"]}
                for i, r in enumerate(receipt["rows"])
            )
        summary = json.loads((root / "survey.json").read_text())
    else:
        rows, summary = survey(client, metadata, root, commit)
    chosen, info = plan_protocol(
        rows, excluded_test_speakers=set(summary["pilot_excluded_test_speakers"])
    )
    # Candidate publication is metadata-only. Hashing thousands of cached WAVs here
    # delays team handoff; pilot validation below checks/reuses those exact receipts.
    records = []
    for row in chosen:
        identity = hashlib.sha256(f"{REPO}@{VERIFIED_REVISION}:{row['file']}".encode()).hexdigest()[
            :24
        ]
        digest = None
        records.append(
            {
                "protocol_version": PROTOCOL,
                "dataset": REPO,
                "dataset_revision": VERIFIED_REVISION,
                "source_shard": row["shard"],
                "source_sha256": members[row["shard"]]["lfs"]["sha256"],
                "source_bytes": members[row["shard"]]["size"],
                "row_id": row["row"],
                "source_file": row["file"],
                "sample_id": identity,
                "speaker_id": row["label"],
                "utt_type": row["utt_type"],
                "binary_label": row["normalized_label"],
                "partition": row["split"],
                "pilot_partition": row["pilot_partition"],
                "path": f"audio/{identity}.wav",
                "audio_sha256": digest,
                "sample_rate_hz": None,
                "duration_seconds": None,
                "status": "VERIFIED" if digest else "PROVISIONAL",
                "origin_scope": "speaker_proxy",
            }
        )
    info["survey"] = summary
    result = _protocol_write(root, records, info)
    commit()
    return result


def _read_protocol(root: Path, source: Path | None = None) -> tuple[list[dict], dict]:
    location = source or root
    manifest = location / "dataset_manifest.jsonl"
    info_path = location / "dataset_info.json"
    if manifest.stat().st_size > 128 * 1024**2 or info_path.stat().st_size > 2 * 1024**2:
        raise ValueError("Protocol exceeds size cap")
    info = json.loads(info_path.read_text(encoding="utf-8"))
    if file_hash(manifest) != info["manifest_sha256"]:
        raise ValueError("Protocol manifest/info mismatch")
    if info["dataset_revision"] != VERIFIED_REVISION or info["protocol_version"] != PROTOCOL:
        raise ValueError("Protocol revision mismatch")
    records = [
        json.loads(line)
        for line in manifest.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return records, info


def _pilot_materialize(
    client, metadata, root, records, known, rejected, commit, *, keep_shards=False
):
    """Reuse exporter receipts; download only shards containing missing pilot audio."""
    import gc

    import numpy as np  # type: ignore[import-not-found]
    import pyarrow.parquet as pq  # type: ignore[import-not-found,import-untyped]

    from .import_vsasv import float_wav
    from .vsasv import download_file

    members = {x["path"]: x for x in metadata["files"]}
    groups: dict[str, list[dict]] = {}
    for record in records:
        if not record["pilot_partition"] or record["source_file"] in rejected:
            continue
        source = members.get(record["source_shard"])
        expected_id = hashlib.sha256(
            f"{REPO}@{VERIFIED_REVISION}:{record['source_file']}".encode()
        ).hexdigest()[:24]
        if (
            record["sample_id"] != expected_id
            or record["path"] != f"audio/{expected_id}.wav"
            or record["dataset_revision"] != VERIFIED_REVISION
            or source is None
            or record["source_sha256"] != (source.get("lfs") or {}).get("sha256")
            or record["source_bytes"] != source["size"]
            or type(record["row_id"]) is not int
            or record["row_id"] < 0
        ):
            raise ValueError("Protocol source identity mismatch")
        cached = known.get(expected_id)
        if cached:
            if record["audio_sha256"] and record["audio_sha256"] != cached["sha256"]:
                raise ValueError("Cached protocol audio checksum mismatch")
        else:
            groups.setdefault(record["source_shard"], []).append(record)
    cache = root / "pilot-temporary-shard"
    cache.mkdir(exist_ok=True)
    audio_dir = root / "audio"
    audio_dir.mkdir(exist_ok=True)
    if audio_dir.is_symlink() or not audio_dir.resolve().is_relative_to(root.resolve()):
        raise ValueError("Pilot audio directory escapes its root")
    downloaded = 0
    for shard, wanted in sorted(groups.items()):
        source = members[shard]
        local = cache / Path(shard).name
        if local.exists():
            if file_hash(local) != wanted[0]["source_sha256"]:
                raise ValueError("Cached pilot shard checksum mismatch")
        else:
            receipt = download_file(client, metadata, shard, cache, 1024**3)
            if (
                receipt.get("status") != "DOWNLOADED_NOT_EVALUATED"
                or receipt["sha256"] != wanted[0]["source_sha256"]
                or receipt["bytes"] != source["size"]
            ):
                raise ValueError("Pilot shard download/checksum failed")
            downloaded += receipt["bytes"]
        indices = {r["row_id"]: r for r in wanted}
        parquet = pq.ParquetFile(local, memory_map=True, pre_buffer=False)
        seen = set()
        for index, batch in enumerate(parquet.iter_batches(batch_size=1, use_threads=False)):
            if index not in indices:
                continue
            record = indices[index]
            seen.add(index)
            observed = batch.to_pylist()[0]
            if (
                observed["file"] != record["source_file"]
                or observed["label"] != record["speaker_id"]
                or observed["utt_type"] != record["utt_type"]
            ):
                raise ValueError("Protocol row differs from Parquet metadata")
            rate = observed["audio"]["sampling_rate"]
            samples = np.asarray(observed["audio"]["array"], dtype=np.float32)
            if (
                type(rate) is not int
                or not 8000 <= rate <= 192000
                or samples.ndim != 1
                or not np.isfinite(samples).all()
            ):
                rejected[record["source_file"]] = "invalid_audio"
                continue
            if not 2 <= len(samples) / rate <= 15:
                rejected[record["source_file"]] = "outside_2_to_15_seconds"
                continue
            if _silent(samples):
                rejected[record["source_file"]] = "silent_or_too_quiet"
                continue
            data = float_wav(samples, rate)
            if len(data) > 10 * 1024**2:
                rejected[record["source_file"]] = "audio_exceeds_10MiB"
                continue
            digest = hashlib.sha256(data).hexdigest()
            if record["audio_sha256"] and digest != record["audio_sha256"]:
                raise ValueError("Recreated audio differs from canonical checksum")
            path = root / record["path"]
            if path.is_symlink():
                raise ValueError("Pilot audio symlink forbidden")
            if path.exists():
                if file_hash(path) != digest:
                    raise ValueError("Existing audio differs from source")
            else:
                temporary = path.with_suffix(".pilot.part")
                temporary.write_bytes(data)
                temporary.replace(path)
            known[record["sample_id"]] = {
                "id": record["sample_id"],
                "path": record["path"],
                "sha256": digest,
                "revision": VERIFIED_REVISION,
                "dataset": REPO,
                "sample_rate_hz": rate,
                "duration_seconds": len(samples) / rate,
            }
        del parquet
        gc.collect()
        if seen != set(indices):
            raise ValueError("Missing source row in shard")
        atomic_json(root / "pilot-audio-receipts.json", known)
        atomic_json(root / "pilot-rejections.json", rejected)
        if not keep_shards:
            local.unlink(missing_ok=True)
        commit()
        print(
            json.dumps(
                {
                    "stage": "pilot_audio",
                    "shard": shard,
                    "cached": len(known),
                    "rejected": len(rejected),
                }
            ),
            flush=True,
        )
    return downloaded


def prepare_pilot(
    client, metadata, root: Path, commit=lambda: None, *, replicate=False, protocol_root=None
) -> dict:
    """Owner fills pilot from frozen full candidates; members reproduce exact locked rows."""
    from .shared_plan import select_pilot

    if metadata["revision"] != VERIFIED_REVISION or metadata["dataset"] != REPO:
        raise ValueError("Source revision needs review")
    protocol = protocol_root or root
    records, info = _read_protocol(root, protocol)
    if replicate and info.get("pilot_status") != "VERIFIED":
        raise ValueError("Replication requires canonical VERIFIED pilot, not candidates")
    if replicate:
        from .score_manifest import load_shared_manifest

        entries, _ = load_shared_manifest(protocol / "dataset_manifest.jsonl")
        if len(entries) != info["pilot_samples"]:
            raise ValueError("Canonical pilot count mismatch")
    invalid_cache: dict[str, str] = {}
    known = _known_audio(root, invalid_cache)
    rejection_path = root / "pilot-rejections.json"
    rejected = (
        json.loads(rejection_path.read_text()) if not replicate and rejection_path.exists() else {}
    )
    rejected.update(
        {
            r["source_file"]: invalid_cache[r["sample_id"]]
            for r in records
            if r["sample_id"] in invalid_cache
        }
    )
    downloaded = 0
    started = time.monotonic()
    # Bounded fill attempts; quotas may remain PROVISIONAL, never draw from final test.
    for _ in range(8 if not replicate else 1):
        if not replicate:
            collisions: dict[str, list[str]] = {}
            for record in records:
                cached = known.get(record["sample_id"])
                if cached:
                    collisions.setdefault(cached["sha256"], []).append(record["source_file"])
            for files in collisions.values():
                if len(files) > 1:
                    rejected.update(dict.fromkeys(files, "duplicate_audio_in_full_candidate"))
        if not replicate:
            raw_rows = [
                {
                    **r,
                    "file": r["source_file"],
                    "label": r["speaker_id"],
                    "normalized_label": r["binary_label"],
                    "split": r["partition"],
                    "shard": r["source_shard"],
                    "row": r["row_id"],
                }
                for r in records
            ]
            selected, pilot_info = select_pilot(raw_rows, excluded_files=frozenset(rejected))
            membership = {r["sample_id"]: r["pilot_partition"] for r in selected}
            records = [{**r, "pilot_partition": membership[r["sample_id"]]} for r in records]
            info["pilot"] = pilot_info
        before = len(rejected)
        downloaded += _pilot_materialize(client, metadata, root, records, known, rejected, commit)
        if not replicate:
            collisions = {}
            for record in records:
                cached = known.get(record["sample_id"])
                if cached:
                    collisions.setdefault(cached["sha256"], []).append(record["source_file"])
            for files in collisions.values():
                if len(files) > 1:
                    rejected.update(dict.fromkeys(files, "duplicate_audio_in_full_candidate"))
        for record in records:
            cached = known.get(record["sample_id"])
            if cached and record["pilot_partition"] and record["source_file"] not in rejected:
                details = {field: cached[field] for field in PILOT_AUDIO_FIELDS}
                if any(record.get(field) not in (None, value) for field, value in details.items()):
                    raise ValueError("Protocol audio metadata differs from verified WAV")
                record.update(audio_sha256=cached["sha256"], status="VERIFIED", **details)
            elif not replicate:
                record.update(
                    audio_sha256=None,
                    sample_rate_hz=None,
                    duration_seconds=None,
                    status="PROVISIONAL",
                )
        if replicate:
            missing = [
                r["sample_id"]
                for r in records
                if r["pilot_partition"]
                and (r["sample_id"] not in known or r["source_file"] in rejected)
            ]
            result = {
                "status": "VERIFIED" if not missing else "PARTIAL",
                "manifest_sha256": info["manifest_sha256"],
                "missing": missing,
                "download_bytes_this_run": downloaded,
                "seconds_this_run": time.monotonic() - started,
            }
            if not missing and protocol != root:
                for name in ("dataset_manifest.jsonl", "dataset_info.json"):
                    destination = root / name
                    temporary = destination.with_suffix(destination.suffix + ".tmp")
                    shutil.copyfile(protocol / name, temporary)
                    temporary.replace(destination)
            atomic_json(root / "replication_report.json", result)
            commit()
            return result
        if len(rejected) == before:
            break
    info.update(
        download_bytes_this_run=downloaded,
        seconds_this_run=time.monotonic() - started,
        rejected_samples=len(rejected),
    )
    # At the refill limit retain the frozen rows, but remove any unverified pilot membership.
    for record in records:
        if record["pilot_partition"] and record["status"] != "VERIFIED":
            record["pilot_partition"] = None
    atomic_json(rejection_path, rejected)
    result = _protocol_write(root, records, info)
    commit()
    return result


def materialize_full(client, metadata, root: Path, commit=lambda: None) -> dict:
    """Materialize locked candidates without publishing a different cohort."""
    records, info = _read_protocol(root)
    original = {name: (root / name).read_bytes() for name in (
        "dataset_manifest.jsonl", "dataset_info.json"
    )}
    known = _known_audio(root)
    rejection_path = root / "pilot-rejections.json"
    rejected = json.loads(rejection_path.read_text()) if rejection_path.exists() else {}
    requested = [{**record, "pilot_partition": record["partition"]} for record in records]
    downloaded = _pilot_materialize(
        client, metadata, root, requested, known, rejected, commit
    )
    digests: dict[str, list[str]] = {}
    for record in records:
        cached = known.get(record["sample_id"])
        if cached:
            digests.setdefault(cached["sha256"], []).append(record["source_file"])
    for files in digests.values():
        if len(files) > 1:
            rejected.update(dict.fromkeys(files, "duplicate_audio_in_full_candidate"))
    rejected_count = sum(r["source_file"] in rejected for r in records)
    missing = sum(
        r["sample_id"] not in known and r["source_file"] not in rejected for r in records
    )
    report = {
        "status": (
            "MATERIALIZED_WITH_REJECTIONS" if rejected_count or missing
            else "MATERIALIZED_ALL_CANDIDATES"
        ),
        "candidate_provenance": "LOCKED_METADATA_NO_REPLACEMENT",
        "source_manifest_sha256": info["manifest_sha256"],
        "dataset_revision": VERIFIED_REVISION,
        "expected_samples": len(records),
        "cached_samples": sum(r["sample_id"] in known for r in records),
        "rejected_samples": rejected_count,
        "missing_samples": missing,
        "downloaded_bytes": downloaded,
    }
    if any((root / name).read_bytes() != data for name, data in original.items()):
        raise ValueError("Locked source protocol changed during full materialization")
    atomic_json(rejection_path, rejected)
    atomic_json(root / "full-materialization.json", report)
    commit()
    return report


def _replace_full_rejections(
    records: list[dict], rows: list[dict], members: dict, rejected: dict,
    *, seed: str = "shipcode-vsasv-full-v3",
) -> tuple[list[dict], list[dict]]:
    """Replace only rejected nonpilot rows, preserving the frozen speaker split rule."""
    from collections import defaultdict, deque

    from .import_vsasv import source_identity
    from .shared_plan import speaker_split

    speaker_splits = {r["speaker_id"]: r["partition"] for r in records}
    used = {r["source_file"] for r in records} | set(rejected)
    pools = defaultdict(deque)
    ordered = sorted(rows, key=lambda row: (
        members[row["shard"]]["size"],
        hashlib.sha256(f"{seed}:{row['file']}".encode()).hexdigest(),
        row["file"],
    ))
    for row in ordered:
        speaker, label, kind = source_identity(row)
        split = speaker_splits.get(speaker, speaker_split(speaker))
        pools[("speaker", speaker, label, kind)].append(row)
        pools[("type", split, label, kind)].append(row)
        pools[("label", split, label)].append(row)
    result, changes = [], []
    for record in records:
        if record["source_file"] not in rejected:
            result.append(dict(record))
            continue
        if record["pilot_partition"]:
            raise ValueError("A locked pilot member failed full validation")
        selected = None
        for key in (
            ("speaker", record["speaker_id"], record["binary_label"], record["utt_type"]),
            ("type", record["partition"], record["binary_label"], record["utt_type"]),
            ("label", record["partition"], record["binary_label"]),
        ):
            pool = pools[key]
            while pool and pool[0]["file"] in used:
                pool.popleft()
            if pool:
                selected = pool.popleft()
                break
        if selected is None:
            raise ValueError("Insufficient replacement rows in the same split and label")
        used.add(selected["file"])
        identity = hashlib.sha256(
            f"{REPO}@{VERIFIED_REVISION}:{selected['file']}".encode()
        ).hexdigest()[:24]
        source = members[selected["shard"]]
        replacement = {
            **record,
            "source_file": selected["file"], "speaker_id": selected["label"],
            "source_shard": selected["shard"], "row_id": selected["row"],
            "source_sha256": source["lfs"]["sha256"], "source_bytes": source["size"],
            "utt_type": selected["utt_type"], "sample_id": identity,
            "path": f"audio/{identity}.wav", "audio_sha256": None,
            "sample_rate_hz": None, "duration_seconds": None, "status": "PROVISIONAL",
        }
        changes.append({
            "old_sample_id": record["sample_id"], "new_sample_id": identity,
            "reason": rejected[record["source_file"]],
            "partition": record["partition"], "binary_label": record["binary_label"],
        })
        result.append(replacement)
    return result, changes


def prepare_full_v3(client, metadata, root: Path, commit=lambda: None) -> dict:
    """Separate, resumable full cohort; never rewrite the team's locked pilot protocol."""
    if metadata["revision"] != VERIFIED_REVISION or metadata["dataset"] != REPO:
        raise ValueError("Full source revision differs from the locked source")
    original = {name: (root / name).read_bytes() for name in (
        "dataset_manifest.jsonl", "dataset_info.json"
    )}
    parent_records, parent_info = _read_protocol(root)
    if len(parent_records) != 50000 or parent_info.get("pilot_status") != "VERIFIED":
        raise ValueError("Full preparation requires the locked 50k metadata and verified pilot")
    destination = root / "full-v3"
    destination.mkdir(exist_ok=True)
    if destination.is_symlink():
        raise ValueError("Full protocol symlink forbidden")
    records, info = (
        _read_protocol(root, destination)
        if (destination / "dataset_manifest.jsonl").exists()
        else (parent_records, parent_info)
    )
    if info.get("parent_manifest_sha256", parent_info["manifest_sha256"]) != (
        parent_info["manifest_sha256"]
    ):
        raise ValueError("Full resume parent identity differs")
    members = {item["path"]: item for item in metadata["files"]}
    rows = []
    excluded = set(parent_info.get("survey", {}).get("pilot_excluded_test_speakers", []))
    from .shared_plan import speaker_split

    for name in sorted(p for p in members if p.endswith(".parquet")):
        receipt = json.loads((root / "metadata" / (Path(name).stem + ".json")).read_text())
        if receipt["revision"] != VERIFIED_REVISION or receipt["source"] != members[name]:
            raise ValueError("Full metadata cache fingerprint mismatch")
        rows.extend(
            {**row, "shard": name, "row": index}
            for index, row in enumerate(receipt["rows"])
            if not (row["label"] in excluded and speaker_split(row["label"]) == "test")
        )
    invalid: dict[str, str] = {}
    known = _known_audio(root, invalid)
    rejection_path = root / "pilot-rejections.json"
    rejected = json.loads(rejection_path.read_text()) if rejection_path.exists() else {}
    rejected.update({
        row["source_file"]: invalid[row["sample_id"]]
        for row in records if row["sample_id"] in invalid
    })
    changes_path = destination / "replacements.json"
    changes = json.loads(changes_path.read_text()) if changes_path.exists() else []
    downloaded = 0
    started = time.monotonic()
    pinned = {r["sample_id"]: r for r in parent_records if r["pilot_partition"]}
    for attempt in range(8):
        digests: dict[str, str] = {}
        priority = sorted(records, key=lambda r: (not bool(r["pilot_partition"]), r["sample_id"]))
        for record in priority:
            cached = known.get(record["sample_id"])
            if cached and record["source_file"] not in rejected:
                if not 2 <= cached["duration_seconds"] <= 15:
                    rejected[record["source_file"]] = "outside_2_to_15_seconds"
                elif cached["sha256"] in digests:
                    rejected[record["source_file"]] = "duplicate_audio_in_full_candidate"
                else:
                    digests[cached["sha256"]] = record["sample_id"]
        records, replaced = _replace_full_rejections(records, rows, members, rejected)
        changes.extend(replaced)
        # Selector is temporary: the persisted pilot membership never changes.
        requested = [{**r, "pilot_partition": r["partition"]} for r in records]
        downloaded += _pilot_materialize(
            client, metadata, root, requested, known, rejected, commit, keep_shards=True
        )
        for record in records:
            cached = known.get(record["sample_id"])
            if cached and record["source_file"] not in rejected:
                record.update(
                    audio_sha256=cached["sha256"], status="VERIFIED",
                    **{field: cached[field] for field in PILOT_AUDIO_FIELDS},
                )
        # New downloads may reveal cross-shard duplicates; resolve before publishing.
        digest_owners = {}
        priority = sorted(records, key=lambda r: (not bool(r["pilot_partition"]), r["sample_id"]))
        for record in priority:
            digest = record.get("audio_sha256")
            if digest and digest in digest_owners:
                rejected[record["source_file"]] = "duplicate_audio_in_full_candidate"
            elif digest:
                digest_owners[digest] = record["sample_id"]
            if record["source_file"] in rejected:
                record.update(audio_sha256=None, status="PROVISIONAL")
        if {r["sample_id"]: r for r in records if r["pilot_partition"]} != pinned:
            raise ValueError("Full cohort changed the locked pilot rows")
        bad = sum(r["source_file"] in rejected for r in records)
        missing = sum(r["sample_id"] not in known for r in records)
        complete = not bad and not missing and all(r["status"] == "VERIFIED" for r in records)
        info = _protocol_write(destination, records, {
            **parent_info, "cohort_version": "full-v3",
            "replacement_seed": "shipcode-vsasv-full-v3",
            "parent_manifest_sha256": parent_info["manifest_sha256"],
            "audio_root": "..", "replaced_samples": len(changes),
            "full_status": "VERIFIED" if complete else "PROVISIONAL",
        })
        info.update(
            status="VERIFIED_FULL" if complete else "PROVISIONAL",
            full_audio_authorized=complete,
            expected_samples=len(records), cached_samples=len(records) - missing,
            rejected_samples=bad, missing_samples=missing,
            downloaded_bytes=downloaded, seconds_this_run=time.monotonic() - started,
            validation_round=attempt + 1,
        )
        atomic_json(destination / "dataset_info.json", info)
        atomic_json(changes_path, changes)
        atomic_json(rejection_path, rejected)
        if any((root / name).read_bytes() != value for name, value in original.items()):
            raise ValueError("Locked parent protocol changed during full preparation")
        commit()
        print(json.dumps({"stage": "full_v3", **info}), flush=True)
        if complete:
            return info
    return info


def smoke(client, metadata, root: Path, commit=lambda: None) -> dict:
    """Real HF download/export/resume/manifest smoke; never an official pilot."""
    from .score_manifest import load_shared_manifest

    records, info = _read_protocol(root, Path("/protocol"))
    # Choose one example per class/partition, preferring shared small shards.
    wanted = {
        (p, label)
        for p in ("train", "validation", "calibration", "evaluation")
        for label in ("bonafide", "spoof")
    }
    chosen = []
    for record in sorted(
        records, key=lambda r: (r["source_bytes"], r["source_shard"], r["row_id"])
    ):
        key = (record["pilot_partition"], record["binary_label"])
        if key in wanted:
            chosen.append(dict(record))
            wanted.remove(key)
    if wanted:
        raise ValueError("Smoke requires both labels in all pilot partitions")
    destination = root / "smoke"
    destination.mkdir(exist_ok=True)
    invalid_cache: dict[str, str] = {}
    known = _known_audio(destination, invalid_cache)
    rejected = {
        r["source_file"]: invalid_cache[r["sample_id"]]
        for r in chosen
        if r["sample_id"] in invalid_cache
    }
    downloaded = _pilot_materialize(client, metadata, destination, chosen, known, rejected, commit)
    if rejected or any(r["sample_id"] not in known for r in chosen):
        raise ValueError("Smoke selected source clip failed audio validation")
    for record in chosen:
        cached = known[record["sample_id"]]
        record.update(
            audio_sha256=cached["sha256"],
            status="VERIFIED",
            sample_rate_hz=cached["sample_rate_hz"],
            duration_seconds=cached["duration_seconds"],
        )
    report = _protocol_write(destination, chosen, {"purpose": "SMOKE_ONLY"})
    entries, digest = load_shared_manifest(destination / "dataset_manifest.jsonl")
    resumed_bytes = _pilot_materialize(
        client, metadata, destination, chosen, _known_audio(destination), {}, commit
    )
    if len(entries) != 8 or resumed_bytes != 0:
        raise ValueError("Smoke manifest/resume failed")
    result = {
        "status": "SMOKE_VERIFIED",
        "samples": len(entries),
        "manifest_sha256": digest,
        "download_bytes": downloaded,
        "resume_download_bytes": resumed_bytes,
        "source_manifest_sha256": info["manifest_sha256"],
        "pilot_status": report["pilot_status"],
        "model_inference": "NOT_TESTED",
    }
    atomic_json(destination / "smoke_report.json", result)
    commit()
    return result
