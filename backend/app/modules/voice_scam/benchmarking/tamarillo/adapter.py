"""Tamarillo/voice-deepfake-guard-base: frozen XLS-R encoder, trainable classification head.

Facts verified from the pinned revision (config.json, preprocessor_config.json, model card,
scripts/train_audio_v2.py, scripts/eval_audio_v2.py):

- Wav2Vec2ForSequenceClassification on facebook/wav2vec2-xls-r-300m, 24 transformer layers,
  hidden 1024, ``use_weighted_layer_sum=True`` (25 hidden states: CNN projection + 24 layers),
  ``classifier_proj_size=256``. Head = layer_weights(25) -> projector(1024->256) -> masked mean
  pooling -> classifier(256->2). No dropout in the head.
- id2label {0: fake, 1: real}. Score = logit_fake - logit_real, higher is spoof.
- Wav2Vec2FeatureExtractor: 16 kHz mono, do_normalize (per-utterance zero mean / unit variance),
  return_attention_mask=True, right zero padding. Upstream trains and evaluates on 4.0 s windows
  (random crop for training, the leading 4.0 s in the published evaluation), pads clips < 0.5 s.

Because weighted sum, projector and mean pooling are all linear, the head output equals
``head(mean_t h_l)`` computed from per-layer mean-pooled hidden states. That makes frozen-encoder
feature caching exact; ``check_head_parity`` proves it against the Transformers forward pass.

Scoring rule fixed before looking at any VSASV evaluation label: split the 16 kHz clip into
non-overlapping 4.0 s windows, the last one aligned to the clip end; weight every window by the
audio it newly covers; the clip score is the weighted mean margin (equal to the margin of the
weighted mean pooled feature, since the head is affine).
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from typing import Any

MODEL_ID = "Tamarillo/voice-deepfake-guard-base"
MODEL_REVISION = "72b2f4b406d2cc9e8e70df1fbb21fd5605e9e9ba"
MODEL_FILES = ("config.json", "preprocessor_config.json", "model.safetensors")
ADAPTER_REVISION = "tamarillo-head-v1"
SAMPLE_RATE = 16_000
WINDOW = 4 * SAMPLE_RATE
MIN_SAMPLES = SAMPLE_RATE // 2
FAKE_INDEX = 0
REAL_INDEX = 1
NUM_STATES = 25
HIDDEN = 1024
HEAD_KEYS = (
    "layer_weights",
    "projector.weight",
    "projector.bias",
    "classifier.weight",
    "classifier.bias",
)
PREPROCESSING = (
    "decode canonical float32 WAV; resample to 16 kHz mono (scipy resample_poly) if needed; "
    "pad < 0.5 s with zeros; non-overlapping 4.0 s windows, last aligned to clip end, weighted "
    "by newly covered samples; Wav2Vec2FeatureExtractor per window (zero mean/unit variance, "
    "attention mask, no cross-window padding); frozen XLS-R encoder under BF16 autocast; "
    "per-layer masked mean pooling in FP32; head in FP32; score = logit_fake - logit_real"
)


def window_plan(length: int) -> list[tuple[int, int, float]]:
    """(start, end, weight) windows; weights are newly covered fractions and sum to 1."""
    if length <= 0:
        raise ValueError("Empty audio")
    if length <= WINDOW:
        return [(0, length, 1.0)]
    starts = list(range(0, length - WINDOW + 1, WINDOW))
    if starts[-1] + WINDOW < length:
        starts.append(length - WINDOW)
    plan: list[tuple[int, int, float]] = []
    covered = 0
    for start in starts:
        end = start + WINDOW
        plan.append((start, end, (end - max(start, covered)) / length))
        covered = end
    return plan


def check_config(config: dict[str, Any], preprocessor: dict[str, Any]) -> None:
    """Fail loudly if the pinned files ever stop matching the facts this adapter relies on."""
    expected = {
        "architectures": ["Wav2Vec2ForSequenceClassification"],
        "model_type": "wav2vec2",
        "use_weighted_layer_sum": True,
        "num_hidden_layers": NUM_STATES - 1,
        "hidden_size": HIDDEN,
        "classifier_proj_size": 256,
        "id2label": {str(FAKE_INDEX): "fake", str(REAL_INDEX): "real"},
    }
    for key, value in expected.items():
        if config.get(key) != value:
            raise ValueError(f"Unexpected Tamarillo config field {key}")
    wanted = {"sampling_rate": SAMPLE_RATE, "do_normalize": True, "return_attention_mask": True}
    for key, value in wanted.items():
        if preprocessor.get(key) != value:
            raise ValueError(f"Unexpected Tamarillo preprocessor field {key}")


def to_16k(samples: Any, rate: int) -> Any:
    """float32 mono at 16 kHz, zero-padded to 0.5 s; never rescales amplitude."""
    import numpy as np

    audio = np.asarray(samples, dtype=np.float32)
    if audio.ndim != 1 or not len(audio) or not np.isfinite(audio).all():
        raise ValueError("Expected finite mono audio")
    if rate != SAMPLE_RATE:
        from scipy.signal import resample_poly  # type: ignore[import-untyped]

        divisor = math.gcd(rate, SAMPLE_RATE)
        audio = resample_poly(audio, SAMPLE_RATE // divisor, rate // divisor).astype(np.float32)
    if len(audio) < MIN_SAMPLES:
        audio = np.pad(audio, (0, MIN_SAMPLES - len(audio)))
    return audio


def tensor_digest(tensors: Sequence[Any]) -> str:
    """SHA-256 over raw tensor bytes, used to prove frozen parameters never change."""
    digest = hashlib.sha256()
    for tensor in tensors:
        digest.update(tensor.detach().float().cpu().contiguous().numpy().tobytes())
    return digest.hexdigest()


def build_head() -> Any:
    import torch  # type: ignore[import-not-found]

    class TamarilloHead(torch.nn.Module):  # type: ignore[misc]
        """Exact copy of the Transformers head, applied to per-layer pooled states [B, 25, 1024]."""

        def __init__(self) -> None:
            super().__init__()
            self.layer_weights = torch.nn.Parameter(torch.ones(NUM_STATES) / NUM_STATES)
            self.projector = torch.nn.Linear(HIDDEN, 256)
            self.classifier = torch.nn.Linear(256, 2)

        def forward(self, pooled: Any) -> Any:
            weights = torch.softmax(self.layer_weights, dim=-1)
            mixed = (pooled.float() * weights[None, :, None]).sum(dim=1)
            return self.classifier(self.projector(mixed))

    return TamarilloHead()


def head_state_from_model(model: Any) -> dict[str, Any]:
    state = model.state_dict()
    return {key: state[key].detach().clone().float() for key in HEAD_KEYS}


def margin(logits: Any) -> Any:
    return logits[..., FAKE_INDEX] - logits[..., REAL_INDEX]


class TamarilloEncoder:
    """Frozen encoder + feature extractor. All parameters have requires_grad=False."""

    def __init__(self, model_dir: str, device: Any):
        import json
        from pathlib import Path

        import torch
        from transformers import (  # type: ignore[import-not-found]
            AutoFeatureExtractor,
            Wav2Vec2ForSequenceClassification,
        )

        root = Path(model_dir)
        check_config(
            json.loads((root / "config.json").read_text(encoding="utf-8")),
            json.loads((root / "preprocessor_config.json").read_text(encoding="utf-8")),
        )
        self.device = device
        self.extractor = AutoFeatureExtractor.from_pretrained(model_dir)
        self.model = Wav2Vec2ForSequenceClassification.from_pretrained(
            model_dir, torch_dtype=torch.float32
        )
        self.model.eval().to(device)
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)

    def encoder_digest(self) -> str:
        return tensor_digest(list(self.model.wav2vec2.parameters()))

    def _tick(self, timings: dict[str, float] | None, key: str, started: float) -> float:
        import time

        import torch

        if timings is None:
            return started
        if self.device.type == "cuda":
            torch.cuda.synchronize()
        now = time.perf_counter()
        timings[key] = timings.get(key, 0.0) + now - started
        return now

    def pooled(self, windows: Sequence[Any], timings: dict[str, float] | None = None) -> Any:
        """Per-layer masked mean of hidden states, FP32 [W, 25, 1024]. Equal-length windows."""
        import time

        import torch

        if self.model.training:
            raise ValueError("Frozen encoder must stay in eval mode")
        if len({len(window) for window in windows}) != 1:
            raise ValueError("Batch only equal-length windows to avoid cross-window padding")
        started = time.perf_counter()
        encoded = self.extractor(
            list(windows),
            sampling_rate=SAMPLE_RATE,
            padding=True,
            return_attention_mask=True,
            return_tensors="pt",
        )
        started = self._tick(timings, "feature_extractor", started)
        values = encoded["input_values"].to(self.device, non_blocking=True)
        mask = encoded["attention_mask"].to(self.device, non_blocking=True)
        started = self._tick(timings, "host_to_device", started)
        # no_grad (not inference_mode): cached features must stay usable as training inputs.
        with (
            torch.no_grad(),
            torch.autocast("cuda", dtype=torch.bfloat16, enabled=self.device.type == "cuda"),
        ):
            output = self.model.wav2vec2(values, attention_mask=mask, output_hidden_states=True)
        states = output.hidden_states
        if len(states) != NUM_STATES:
            raise ValueError("Unexpected number of hidden states")
        frames = self.model._get_feature_vector_attention_mask(states[0].shape[1], mask)
        weight = frames.float()[:, :, None]
        count = weight.sum(dim=1)
        result = torch.stack([(state.float() * weight).sum(dim=1) / count for state in states], 1)
        self._tick(timings, "encoder_forward", started)
        return result

    def encode_items(
        self,
        items: Sequence[dict[str, Any]],
        *,
        train: bool,
        timings: dict[str, float] | None = None,
        max_batch: int = 64,
    ) -> list[Any]:
        """ClipSource items -> [views, 25, 1024] (train) or weighted clip feature [25, 1024].

        Windows of different clips are batched together only when lengths are equal.
        """
        import torch

        groups: dict[int, list[tuple[int, int, Any]]] = {}
        for i, item in enumerate(items):
            for j, piece in enumerate(item["pieces"]):
                groups.setdefault(len(piece), []).append((i, j, piece))
        features: list[list[Any]] = [[None] * len(item["pieces"]) for item in items]
        for group in groups.values():
            for first in range(0, len(group), max_batch):
                chunk = group[first : first + max_batch]
                pooled = self.pooled([piece for _, _, piece in chunk], timings)
                for row, (i, j, _) in enumerate(chunk):
                    features[i][j] = pooled[row]
        results = []
        for item, parts in zip(items, features, strict=True):
            stacked = torch.stack(parts)
            if train:
                results.append(stacked)
            else:
                weights = torch.tensor(item["weights"], device=stacked.device)
                results.append((stacked * weights[:, None, None]).sum(dim=0))
        return results

    def clip_feature(self, audio16k: Any) -> Any:
        """Weighted mean of window features [25, 1024] following window_plan."""
        import torch

        plan = window_plan(len(audio16k))
        groups: dict[int, list[int]] = {}
        for index, (start, end, _) in enumerate(plan):
            groups.setdefault(end - start, []).append(index)
        features: list[Any] = [None] * len(plan)
        for indices in groups.values():
            pooled = self.pooled([audio16k[plan[i][0] : plan[i][1]] for i in indices])
            for row, index in enumerate(indices):
                features[index] = pooled[row]
        weights = torch.tensor([w for _, _, w in plan], device=features[0].device)
        return (torch.stack(features) * weights[:, None, None]).sum(dim=0)


def check_head_parity(encoder: TamarilloEncoder, head: Any, audio16k: Any) -> float:
    """Max |logit difference| between Transformers FP32 forward and pooled-feature head."""
    import torch

    window = audio16k[:WINDOW]
    encoded = encoder.extractor(
        [window], sampling_rate=SAMPLE_RATE, return_attention_mask=True, return_tensors="pt"
    )
    values = encoded["input_values"].to(encoder.device)
    mask = encoded["attention_mask"].to(encoder.device)
    with torch.inference_mode():
        reference = encoder.model(values, attention_mask=mask).logits.float()
        output = encoder.model.wav2vec2(values, attention_mask=mask, output_hidden_states=True)
        pooled = torch.stack([state.float().mean(dim=1) for state in output.hidden_states], 1)
        ours = head(pooled)
    return float((reference - ours).abs().max())
