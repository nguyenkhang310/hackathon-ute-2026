"""Small offline primitives for model owners; preprocessing and loss belong to adapters."""

import hashlib
import json
import random
import re
from array import array
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Protocol, cast

from .manifest import Entry, read_audio_bytes, read_float_wav
from .score_manifest import load_shared_manifest

SHA256 = re.compile(r"[a-f0-9]{64}")
SCORE_DIRECTION = "higher_is_spoof"


@dataclass(frozen=True)
class AudioSample:
    entry: Entry
    samples: array[float]
    sample_rate: int


class ModelAdapter(Protocol):
    """Implement using the pinned dependencies for one model."""

    def loss(self, samples: list[AudioSample]) -> Any:
        """Return a scalar PyTorch tensor with gradients for a training batch."""
        ...

    def spoof_score(self, sample: AudioSample) -> float:
        """Return a finite raw score. Higher always means more evidence of spoofing."""
        ...


def load_cohort(root: Path, expected_sha256: str, *, smoke: bool = False) -> list[Entry]:
    """Check the expected manifest and its sibling info before opening any audio."""
    info = _read_json(root / "dataset_info.json", 2 * 1024**2)
    if not isinstance(info, dict) or not SHA256.fullmatch(expected_sha256):
        raise ValueError("Invalid protocol info or expected manifest SHA-256")
    entries, actual_sha256 = load_shared_manifest(root / "dataset_manifest.jsonl")
    if actual_sha256 != expected_sha256 or info.get("manifest_sha256") != expected_sha256:
        raise ValueError("Dataset manifest SHA-256 differs from config or dataset_info.json")
    if info.get("pilot_samples") != len(entries) or any(
        entry.revision != info.get("dataset_revision") or entry.dataset != info.get("dataset")
        for entry in entries
    ):
        raise ValueError(
            "Dataset manifest provenance or sample count differs from dataset_info.json"
        )
    if smoke:
        if info.get("purpose") != "SMOKE_ONLY" or len(entries) != 8:
            raise ValueError("Smoke mode requires the eight-sample SMOKE_ONLY cohort")
    elif info.get("pilot_status") != "VERIFIED" or info.get("purpose") == "SMOKE_ONLY":
        raise ValueError("Training requires the canonical VERIFIED pilot")
    return entries


class AudioDataset:
    """PyTorch-compatible dataset. Requires an explicit split and leaves collate to the model."""

    def __init__(self, root: Path, entries: Collection[Entry], split: str):
        if split not in {"train", "validation", "calibration", "test"}:
            raise ValueError("Choose an explicit pilot split (test means pilot evaluation)")
        self.root = root
        self.entries = tuple(entry for entry in entries if entry.split == split)
        if not self.entries:
            raise ValueError(f"No samples in pilot split {split}")

    def __len__(self) -> int:
        return len(self.entries)

    def __getitem__(self, index: int) -> AudioSample:
        entry = self.entries[index]
        samples, rate = read_float_wav(read_audio_bytes(self.root, entry))
        return AudioSample(entry, samples, rate)


def seed_training(seed: int) -> Any:
    """Seed supported RNGs and return a generator for DataLoader shuffling."""
    import numpy as np  # type: ignore[import-not-found]
    import torch  # type: ignore[import-not-found]

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    return torch.Generator().manual_seed(seed)


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _read_json(path: Path, limit: int) -> Any:
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"Metadata exceeds the size limit for {path.name}")
    return json.loads(raw)


def save_artifact(
    destination: Path, state: Mapping[str, Any], metadata: dict[str, Any]
) -> dict[str, Any]:
    """Publish tensor weights and JSON together under a new run directory."""
    from safetensors.torch import save_file  # type: ignore[import-not-found]

    required = ("model_id", "model_revision", "adapter_revision", "preprocessing")
    if any(not isinstance(metadata.get(key), str) or not metadata[key].strip() for key in required):
        raise ValueError(
            "Artifact needs model ID, model revision, adapter revision and preprocessing"
        )
    manifest_sha = metadata.get("manifest_sha256")
    if not isinstance(manifest_sha, str) or not SHA256.fullmatch(manifest_sha):
        raise ValueError("Artifact needs the training manifest SHA-256")
    if not state or destination.exists():
        raise ValueError("Artifact needs weights and a new destination directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temporary:
        staged = Path(temporary) / "artifact"
        staged.mkdir()
        weights = staged / "model.safetensors"
        save_file(
            {name: tensor.detach().cpu().contiguous().clone() for name, tensor in state.items()},
            str(weights),
        )
        info = {
            **metadata,
            "schema_version": 1,
            "score_direction": SCORE_DIRECTION,
            "checkpoint_sha256": _sha256(weights),
            "checkpoint_bytes": weights.stat().st_size,
        }
        encoded = (json.dumps(info, indent=2, allow_nan=False) + "\n").encode("utf-8")
        if len(encoded) > 256 * 1024:
            raise ValueError("Artifact metadata exceeds the size limit")
        (staged / "artifact.json").write_bytes(encoded)
        staged.rename(destination)
    return info


def load_artifact(root: Path, expected_sha256: str) -> dict[str, Any]:
    """Check the caller-pinned digest, then load tensors onto CPU for strict model reload."""
    from safetensors.torch import load_file

    weights = root / "model.safetensors"
    info = _read_json(root / "artifact.json", 256 * 1024)
    if (
        not isinstance(info, dict)
        or not SHA256.fullmatch(expected_sha256)
        or info.get("schema_version") != 1
        or info.get("score_direction") != SCORE_DIRECTION
        or info.get("checkpoint_sha256") != expected_sha256
        or info.get("checkpoint_bytes") != weights.stat().st_size
        or _sha256(weights) != expected_sha256
    ):
        raise ValueError("Invalid artifact metadata or checkpoint SHA-256 mismatch")
    return cast(dict[str, Any], load_file(str(weights), device="cpu"))
