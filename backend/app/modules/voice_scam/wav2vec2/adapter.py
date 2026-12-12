"""Wav2Vec2 waveform-to-score adapter shared by training and inference."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from scipy.signal import resample_poly
from transformers import Wav2Vec2FeatureExtractor, Wav2Vec2ForSequenceClassification

from ..benchmarking.training import AudioSample, load_artifact
from .spec import (
    CONFIG_SHA256,
    LABEL_IDS,
    MAX_SECONDS,
    MIN_SAMPLES,
    MODEL_COMMIT,
    MODEL_ID,
    SAMPLE_RATE,
    WEIGHTS_SHA256,
    WINDOW_SAMPLES,
)


def resample(samples, rate: int) -> np.ndarray:
    wave = np.asarray(samples, dtype=np.float32)
    if wave.ndim != 1 or not 8000 <= rate <= 192000 or not wave.size:
        raise ValueError("Expected finite mono audio and a supported sample rate")
    if wave.size > rate * MAX_SECONDS or not np.isfinite(wave).all():
        raise ValueError("Audio exceeds the bound or contains nonfinite samples")
    if rate != SAMPLE_RATE:
        divisor = math.gcd(rate, SAMPLE_RATE)
        wave = resample_poly(wave, SAMPLE_RATE // divisor, rate // divisor)
    if wave.size < MIN_SAMPLES or not np.isfinite(wave).all() or np.ptp(wave) < 1e-6:
        raise ValueError("Audio is too short, silent or invalid")
    return wave


def windows(wave: np.ndarray) -> list[np.ndarray]:
    if wave.size <= WINDOW_SAMPLES:
        return [wave]
    starts = list(range(0, wave.size - WINDOW_SAMPLES + 1, WINDOW_SAMPLES))
    if starts[-1] + WINDOW_SAMPLES != wave.size:
        starts.append(wave.size - WINDOW_SAMPLES)
    return [wave[start : start + WINDOW_SAMPLES] for start in starts]


def margin(logits: torch.Tensor) -> torch.Tensor:
    return logits[..., LABEL_IDS["spoof"]] - logits[..., LABEL_IDS["bonafide"]]


class Wav2Vec2Adapter:
    def __init__(self, upstream: Path, device: str = "cpu", *, bf16: bool = False):
        self.device = torch.device(device)
        if bf16 and (self.device.type != "cuda" or not torch.cuda.is_bf16_supported()):
            raise ValueError("BF16 requested but unsupported on this device")
        self.bf16 = bf16
        info = json.loads((upstream / "provenance.json").read_text())
        self.revision = info["revision"]
        if (
            info["model_id"] != MODEL_ID
            or info["license"] != "apache-2.0"
            or not re.fullmatch(r"[a-f0-9]{40}", self.revision)
            or self.revision != MODEL_COMMIT
        ):
            raise ValueError("Checkpoint provenance differs from the pinned model")
        for filename, expected in CONFIG_SHA256.items():
            if hashlib.sha256((upstream / filename).read_bytes()).hexdigest() != expected:
                raise ValueError(f"Unexpected upstream configuration: {filename}")
        with (upstream / "model.safetensors").open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != WEIGHTS_SHA256:
                raise ValueError("Unexpected upstream checkpoint SHA-256")
        self.extractor = Wav2Vec2FeatureExtractor.from_pretrained(upstream, local_files_only=True)
        model, loaded = Wav2Vec2ForSequenceClassification.from_pretrained(
            upstream,
            local_files_only=True,
            use_safetensors=True,
            output_loading_info=True,
        )
        if any(
            loaded.get(key)
            for key in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")
        ):
            raise ValueError(f"Unexpected upstream state dict: {loaded}")
        config = model.config
        if (
            type(model) is not Wav2Vec2ForSequenceClassification
            or config.id2label != {0: "fake", 1: "real"}
            or {key: int(value) for key, value in config.label2id.items()} != {"fake": 0, "real": 1}
            or config.feat_extract_norm != "group"
            or self.extractor.return_attention_mask
            or not self.extractor.do_normalize
            or self.extractor.sampling_rate != SAMPLE_RATE
            or self.extractor.padding_side != "right"
            or self.extractor.padding_value != 0
        ):
            raise ValueError(
                "Preprocessing or checkpoint label mapping differs from the reviewed contract"
            )
        self.model = model.to(self.device).eval()

    def freeze_backbone(self) -> list[torch.nn.Parameter]:
        self.model.eval()  # Disable SpecAugment/dropout in the frozen feature extractor.
        self.model.requires_grad_(False)
        self.model.projector.requires_grad_(True)
        self.model.classifier.requires_grad_(True)
        return [parameter for parameter in self.model.parameters() if parameter.requires_grad]

    def _logits(self, waves: list[np.ndarray]) -> torch.Tensor:
        if not waves:
            raise ValueError("Empty batch")
        grouped = [windows(wave) for wave in waves]
        # Upstream normalizes each real window. Pad afterwards so zeros do not bias its statistics.
        extracted = self.extractor(
            [window for group in grouped for window in group],
            sampling_rate=SAMPLE_RATE,
            padding=False,
            return_attention_mask=False,
        ).input_values
        batch = np.zeros((len(extracted), WINDOW_SAMPLES), dtype=np.float32)
        for index, window in enumerate(extracted):
            batch[index, : len(window)] = window
        inputs = torch.from_numpy(batch).to(self.device)
        with torch.autocast(device_type=self.device.type, dtype=torch.bfloat16, enabled=self.bf16):
            values = self.model(input_values=inputs).logits.float()
        return torch.stack(
            [group.mean(dim=0) for group in values.split([len(group) for group in grouped])]
        )

    def loss(self, samples: list[AudioSample], *, reduction: str = "mean") -> torch.Tensor:
        waves = [resample(sample.samples, sample.sample_rate) for sample in samples]
        targets = torch.tensor(
            [LABEL_IDS[sample.entry.label] for sample in samples], device=self.device
        )
        return F.cross_entropy(self._logits(waves), targets, reduction=reduction)

    @torch.inference_mode()
    def score_wave(self, samples, rate: int = SAMPLE_RATE) -> float:
        score = float(margin(self._logits([resample(samples, rate)]))[0].item())
        if not math.isfinite(score):
            raise ValueError("Nonfinite model score")
        return score

    def spoof_score(self, sample: AudioSample) -> float:
        return self.score_wave(sample.samples, sample.sample_rate)

    def restore(self, directory: Path, sha256: str) -> None:
        self.model.load_state_dict(load_artifact(directory, sha256), strict=True)
        self.model.eval()
