"""Offline Ishiki Compact adapter for the VSASV research benchmark."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import torch
from torch import Tensor, nn

from . import _runtime

MODEL_ID = "ishiki-labs/ishiki-deepfake-0.5"
MODEL_REVISION = "e318dc00cb9f4595dc688e54b1d276eee927bc79"
CHECKPOINT_SHA256 = "842bec5f849c44709c1937be8b89b243722adbd45409a7246424b44a0db6ece6"
CONFIG_SHA256 = "647affb7ef7a0818a9e330a278824d6f02b5eb5dc2b1bfdfd70785a379c6f74c"
SAMPLE_RATE = 16_000
WINDOW_SAMPLES = 64_600
FEATURE_COUNT = 14
PREPROCESSING_ID = "ishiki-compact-16khz-first64600-tile-peak015-v1"


def prepare_waveform(waveform: Tensor, *, sample_rate: int = SAMPLE_RATE) -> Tensor:
    """Match the upstream single-crop window after decoding and resampling."""
    samples = torch.as_tensor(waveform, dtype=torch.float32)
    if sample_rate != SAMPLE_RATE or samples.ndim != 1 or not samples.numel():
        raise ValueError("Ishiki expects nonempty mono audio decoded at 16 kHz")
    if not torch.isfinite(samples).all():
        raise ValueError("Ishiki waveform contains nonfinite samples")
    repeats = (WINDOW_SAMPLES + samples.numel() - 1) // samples.numel()
    if repeats > 1:
        samples = samples.repeat(repeats)
    return samples[:WINDOW_SAMPLES].contiguous()


class CompactDetector(nn.Module):
    """Frozen Compact network and original routing for uncalibrated baseline scores."""

    def __init__(self, state: dict[str, Tensor], config: dict) -> None:
        super().__init__()
        self.backbone = _runtime.CompactBackbone()
        self.backbone.load_state_dict(_group(state, "backbone"))
        self.graph = _runtime.AasistHead()
        self.graph.load_state_dict(_group(state, "aasist"))
        self.position = _runtime.TuckerPosConv1d(
            state["pos_conv.core"], state["pos_conv.U_time"], state["pos_conv.bias"]
        )
        self.layers = nn.ModuleList(
            _compressed_layer(_group(state, f"layers.{index}"), heads, ffn_width)
            for index, ((heads, _, _), (ffn_width, _)) in enumerate(
                zip(config["attn_cfg"], config["ffn_cfg"], strict=True)
            )
        )
        self.bridge = _runtime.Rank64Bridge(state["bridge.U"], state["bridge.V"], state["bridge.b"])
        head = _group(state, "head")
        if tuple(head.pop("tap_layers").tolist()) != _runtime.TAP_LAYERS:
            raise ValueError("Ishiki checkpoint tap layers mismatch")
        self.head = nn.ParameterDict(
            {name: nn.Parameter(value, requires_grad=False) for name, value in head.items()}
        )
        self.register_buffer("window400", torch.hann_window(400), persistent=False)
        self.register_buffer("window160", torch.hann_window(160), persistent=False)
        self.requires_grad_(False).eval()

    @torch.no_grad()
    def features(self, batch: Tensor) -> Tensor:
        """Return the 14 pre-routing components for each 64,600-sample input."""
        if batch.ndim != 2 or batch.shape[1] != WINDOW_SAMPLES or batch.shape[0] == 0:
            raise ValueError("Ishiki expects input shape [batch, 64600]")
        if batch.dtype != torch.float32 or batch.device != self.window400.device:
            raise ValueError("Ishiki input must be float32 on the model device")
        if not torch.isfinite(batch).all():
            raise ValueError("Ishiki batch contains nonfinite samples")
        result = _runtime.compute_components(
            batch,
            self.backbone,
            self.position,
            self.layers,
            self.bridge,
            self.graph,
            self.head,
            self.window400,
            self.window160,
        )
        if not torch.isfinite(result).all():
            raise RuntimeError("Ishiki produced nonfinite components")
        return result

    @staticmethod
    @torch.no_grad()
    def baseline(components: Tensor) -> Tensor:
        """Route precomputed components to a raw score, higher for spoof evidence."""
        if components.ndim != 2 or components.shape[1] != FEATURE_COUNT:
            raise ValueError("Ishiki scores require 14 components per sample")
        scores = _runtime.route_scores(components)
        if not torch.isfinite(scores).all():
            raise RuntimeError("Ishiki produced nonfinite baseline scores")
        return scores


def load_compact(
    checkpoint: Path, device: str | torch.device, *, config: Path | None = None
) -> CompactDetector:
    """Load the exact reviewed Compact configuration and Safetensors checkpoint."""
    checkpoint = Path(checkpoint)
    config_path = Path(config) if config is not None else checkpoint.with_name("config.json")
    config_bytes = config_path.read_bytes()
    if hashlib.sha256(config_bytes).hexdigest() != CONFIG_SHA256:
        raise ValueError("Ishiki Compact config checksum mismatch")
    with checkpoint.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != CHECKPOINT_SHA256:
            raise ValueError("Ishiki Compact checkpoint checksum mismatch")

    from safetensors.torch import load_file

    state = load_file(str(checkpoint), device="cpu")
    detector = CompactDetector(state, json.loads(config_bytes))
    return detector.to(device)


def _group(state: dict[str, Tensor], name: str) -> dict[str, Tensor]:
    prefix = name + "."
    return {
        key.removeprefix(prefix): value for key, value in state.items() if key.startswith(prefix)
    }


def _projection(weights: dict[str, Tensor], key: str) -> tuple[Tensor, ...]:
    bias = weights[f"{key}_b"]
    if f"{key}_W" in weights:
        return weights[f"{key}_W"], bias
    return weights[f"{key}_U"], weights[f"{key}_V"], bias


def _compressed_layer(
    weights: dict[str, Tensor], heads: int, ffn_width: int
) -> _runtime.CompressedTransformerLayer:
    if ffn_width == 4096:
        mode = "full"
        names = ("fc1_W", "fc1_b", "fc2_W", "fc2_b")
    elif ffn_width == 0:
        mode = "lin"
        names = ("lin_U", "lin_V", "lin_b")
    else:
        mode = "topk_res"
        names = ("fc1_W", "fc1_b", "fc2_W", "res_U", "res_V", "comb_b")
    return _runtime.CompressedTransformerLayer(
        weights["ln1_w"],
        weights["ln1_b"],
        heads,
        _projection(weights, "qk"),
        _projection(weights, "v"),
        _projection(weights, "o"),
        weights["ln2_w"],
        weights["ln2_b"],
        mode,
        tuple(weights[name] for name in names),
    )
