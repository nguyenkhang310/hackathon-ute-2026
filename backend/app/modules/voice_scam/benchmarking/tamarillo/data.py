"""CPU-side loading for DataLoader workers: read, decode, resample, crop/augment or window.

Augmentation is applied only in ``train`` mode and is seeded per sample index, so every
worker layout yields the same crops. Other modes return the fixed scoring windows.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..manifest import Entry, read_audio_bytes, read_float_wav
from .adapter import WINDOW, to_16k, window_plan


class ClipSource:
    """Map-style dataset usable by torch.utils.data.DataLoader (no torch import here)."""

    def __init__(
        self,
        root: Path,
        entries: Sequence[Entry],
        split: str,
        *,
        train: bool,
        views: int = 3,
        noise_probability: float = 0.5,
        seed: int = 2026,
        roots: dict[str, Path] | None = None,
    ):
        self.root = root
        self.roots = roots or {}  # per-sample audio root (full cohort is written by workers)
        self.entries = tuple(entry for entry in entries if entry.split == split)
        if not self.entries:
            raise ValueError(f"No samples in split {split}")
        self.train = train
        self.views = views
        self.noise_probability = noise_probability
        self.seed = seed

    def __len__(self) -> int:
        return len(self.entries)

    def __getitem__(self, index: int) -> dict[str, Any]:
        import numpy as np

        entry = self.entries[index]
        started = time.perf_counter()
        data = read_audio_bytes(self.roots.get(entry.id, self.root), entry)  # verifies SHA-256
        read_done = time.perf_counter()
        samples, rate = read_float_wav(data)
        decoded = time.perf_counter()
        audio = to_16k(np.asarray(samples, dtype=np.float32), rate)
        resampled = time.perf_counter()
        if self.train:
            rng = np.random.default_rng([self.seed, index])
            pieces = []
            for _ in range(self.views):
                start = int(rng.integers(0, max(1, len(audio) - WINDOW + 1)))
                crop = audio[start : start + WINDOW].copy()
                if rng.random() < self.noise_probability:
                    snr = rng.uniform(15, 35)
                    power = float(np.mean(crop**2)) or 1e-8
                    noise = rng.normal(0, np.sqrt(power / 10 ** (snr / 10)), len(crop))
                    crop += noise.astype(np.float32)
                pieces.append(crop)
            weights = [1.0 / self.views] * self.views
        else:
            plan = window_plan(len(audio))
            pieces = [audio[start:end] for start, end, _ in plan]
            weights = [weight for _, _, weight in plan]
        return {
            "index": index,
            "id": entry.id,
            "target": entry.target,
            "pieces": pieces,
            "weights": weights,
            "seconds": {
                "read": read_done - started,
                "decode": decoded - read_done,
                "resample": resampled - decoded,
                "augment_or_window": time.perf_counter() - resampled,
            },
        }


def keep(batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Picklable identity collate: windows of different clips are grouped on the GPU side."""
    return batch
