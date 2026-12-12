"""Read the exact full split only after the private audio integrity gate passes."""

import hashlib
import json
from collections import Counter

from ..benchmarking.manifest import Entry, validate_groups
from ..benchmarking.score_manifest import SHA256, _dataset_record, load_shared_manifest
from .run_state import read_json

FULL_COUNTS = {
    f"{split}/{label}": count
    for split, count in (
        ("train", 17500),
        ("validation", 2500),
        ("calibration", 1250),
        ("test", 3750),
    )
    for label in ("bonafide", "spoof")
}
FULL_SIZE = 50_000


def load_full_cohort(root, source_sha):
    result = read_json(root / "full_integrity.json")
    if (
        result["status"] != "FULL_AUDIO_VERIFIED"
        or result["source_manifest_sha256"] != source_sha
        or result["checked"] != FULL_SIZE
        or result["verified"] != FULL_SIZE
        or result["rejected"] != 0
    ):
        raise ValueError("Full training requires all 50,000 original WAVs to be verified")
    manifest = root / "dataset_manifest.jsonl"
    _, observed_sha = load_shared_manifest(manifest)
    if observed_sha != source_sha:
        raise ValueError("Source full manifest checksum mismatch")
    audio = root / "verified_audio.jsonl"
    if audio.stat().st_size > 64 * 1024**2:
        raise ValueError("Full audio receipt exceeds size bound")
    with audio.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != result["audio_receipt_sha256"]:
            raise ValueError("Full audio receipt checksum mismatch")
    rows = []
    pilot = set()
    with manifest.open("rb") as source, audio.open("rb") as receipt:
        for source_line, audio_line in zip(source, receipt, strict=True):
            row = _dataset_record(source_line)
            verified = json.loads(audio_line)
            if any(
                verified[key] != row[key]
                for key in ("sample_id", "partition", "binary_label", "utt_type")
            ):
                raise ValueError("Audio receipt differs from the frozen row")
            if verified["status"] != "VERIFIED" or not SHA256.fullmatch(verified["audio_sha256"]):
                raise ValueError("Full WAV hash is missing from the receipt")
            if row["audio_sha256"] is not None and verified["audio_sha256"] != row["audio_sha256"]:
                raise ValueError("Receipt changed a verified pilot WAV")
            if row["pilot_partition"] in ("train", "validation"):
                pilot.add(row["sample_id"])
            rows.append(
                Entry(
                    id=row["sample_id"],
                    path=row["path"],
                    label=row["binary_label"],
                    split=row["partition"],
                    speaker_id=row["speaker_id"],
                    origin_id=row["speaker_id"],
                    sha256=verified["audio_sha256"],
                    dataset=row["dataset"],
                    revision=row["dataset_revision"],
                    attack_type=row["utt_type"],
                    origin_scope="speaker_proxy",
                )
            )
    if Counter(f"{x.split}/{x.label}" for x in rows) != FULL_COUNTS:
        raise ValueError("Full split sizes differ from the frozen manifest")
    validate_groups(rows)
    return rows, pilot, result
