"""Auditable local manifests; no label guessing or random row-level split leakage."""

import csv
import hashlib
import math
import re
import struct
import sys
from array import array
from dataclasses import dataclass
from pathlib import Path

REQUIRED = {
    "id",
    "path",
    "label",
    "split",
    "speaker_id",
    "origin_id",
    "sha256",
    "dataset",
    "revision",
}
OPTIONAL = {
    "pair_id",
    "dialect",
    "generator",
    "code_switching",
    "similarity",
    "channel",
    "official_split",
    "attack_type",
    "origin_scope",
}
IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


@dataclass(frozen=True)
class Entry:
    id: str
    path: str
    label: str
    split: str
    speaker_id: str
    origin_id: str
    sha256: str
    dataset: str
    revision: str
    pair_id: str = ""
    dialect: str = "unknown"
    generator: str = "unknown"
    code_switching: str = "unknown"
    similarity: str = "unknown"
    channel: str = "unknown"
    official_split: str = "unknown"
    attack_type: str = "unknown"
    origin_scope: str = "unknown"

    @property
    def target(self) -> int:
        return int(self.label == "spoof")


def load_manifest(path: Path) -> list[Entry]:
    if not 0 < path.stat().st_size <= 4 * 1024 * 1024:
        raise ValueError("Manifest must be nonempty and at most 4 MiB")
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        if len(set(fields)) != len(fields) or not REQUIRED <= set(fields):
            raise ValueError("Missing or duplicate manifest fields")
        if set(fields) - REQUIRED - OPTIONAL:
            raise ValueError("Unknown manifest fields")
        entries = []
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Malformed CSV row")
            entry = Entry(**{key: value.strip() for key, value in row.items()})
            for key in ("id", "speaker_id", "origin_id", "dataset", "revision"):
                value = getattr(entry, key)
                valid_dataset = key == "dataset" and re.fullmatch(
                    r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", value
                )
                if not IDENTIFIER.fullmatch(value) and not valid_dataset:
                    raise ValueError(f"Invalid {key}")
            for key in OPTIONAL:
                value = getattr(entry, key)
                if len(value) > 128 or any(ord(character) < 32 for character in value):
                    raise ValueError("Invalid metadata value")
            if entry.speaker_id.lower() in {"unknown", "none", "na"}:
                raise ValueError("Speaker IDs are required for disjoint evaluation")
            if not re.fullmatch(r"[a-f0-9]{64}", entry.sha256):
                raise ValueError("SHA-256 is required")
            if entry.label not in {"bonafide", "spoof"}:
                raise ValueError("Unknown class; do not infer authenticity from directory names")
            if entry.split not in {"calibration", "evaluation"}:
                raise ValueError("Unknown split")
            if entry.split == "calibration" and entry.official_split in {
                "test",
                "eval",
                "evaluation",
            }:
                raise ValueError("Official test data cannot tune the threshold")
            if entry.code_switching not in {"yes", "no", "unknown", ""}:
                raise ValueError("Code-switching must be verified metadata")
            if entry.similarity not in {"", "unknown"}:
                value = float(entry.similarity)
                if not 0 <= value <= 1:
                    raise ValueError("Invalid speaker similarity")
            entries.append(entry)
            if len(entries) > 5000:
                raise ValueError("Manifest exceeds local evaluation limit")
    if not entries:
        raise ValueError("Empty manifest")
    validate_groups(entries)
    return entries


def validate_groups(entries: list[Entry]) -> None:
    for key in ("id", "path", "sha256"):
        values = [getattr(e, key) for e in entries]
        if len(set(values)) != len(values):
            raise ValueError(f"Duplicate {key}")
    for key in ("speaker_id", "origin_id", "pair_id"):
        seen: dict[tuple[str, str], str] = {}
        for e in entries:
            value = getattr(e, key)
            if not value:
                continue
            # Identity namespaces belong to the source dataset, not guessed global identities.
            group = (e.dataset, value)
            if group in seen and seen[group] != e.split:
                raise ValueError(f"Split leakage through {key}")
            seen[group] = e.split
    pairs: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for entry in entries:
        if entry.pair_id:
            pairs.setdefault((entry.dataset, entry.pair_id), set()).add(
                (entry.speaker_id, entry.origin_id)
            )
    if any(len(identities) != 1 for identities in pairs.values()):
        raise ValueError("Matched pair metadata disagrees on speaker or source recording")


def _audio_path(root: Path, entry: Entry) -> Path:
    relative = Path(entry.path)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError("Audio path must remain under the dataset root")
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Audio symlinks are not accepted")
    resolved = current.resolve()
    if not resolved.is_relative_to(root.resolve()) or resolved.suffix.lower() not in {
        ".wav",
        ".mp3",
    }:
        raise ValueError("Unsupported or escaping audio path")
    if not resolved.is_file() or resolved.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("Invalid audio file")
    return resolved


def _verify_bytes(data: bytes, entry: Entry) -> None:
    if len(data) > 10 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != entry.sha256:
        raise ValueError("Audio checksum mismatch")


def read_audio_bytes(root: Path, entry: Entry) -> bytes:
    with _audio_path(root, entry).open("rb") as stream:
        data = stream.read(10 * 1024 * 1024 + 1)
    _verify_bytes(data, entry)
    return data


def resolve_audio(root: Path, entry: Entry) -> Path:
    resolved = _audio_path(root, entry)
    _verify_bytes(resolved.read_bytes(), entry)
    return resolved


def read_float_wav(data: bytes) -> tuple[array[float], int]:
    """Decode the importer’s canonical mono IEEE float32 WAV without rescaling."""
    if not 56 <= len(data) <= 10 * 1024 * 1024:
        raise ValueError("Invalid canonical WAV size")
    riff, size, wave, fmt, fmt_size, codec, channels, rate, byte_rate, align, bits = (
        struct.unpack_from("<4sI4s4sIHHIIHH", data)
    )
    fact, fact_size, count, payload, payload_size = struct.unpack_from("<4sII4sI", data, 36)
    if (
        (riff, wave, fmt, fact, payload) != (b"RIFF", b"WAVE", b"fmt ", b"fact", b"data")
        or (fmt_size, codec, channels, align, bits, fact_size) != (16, 3, 1, 4, 32, 4)
        or size != len(data) - 8
        or not 8000 <= rate <= 192000
        or byte_rate != rate * 4
        or payload_size != len(data) - 56
        or payload_size != count * 4
        or not 2 * rate <= count <= 15 * rate
    ):
        raise ValueError("Invalid canonical WAV header or duration")
    samples = array("f")
    samples.frombytes(memoryview(data)[56:])
    if sys.byteorder != "little":
        samples.byteswap()
    if not all(map(math.isfinite, samples)):
        raise ValueError("Non-finite canonical WAV samples")
    return samples, rate
