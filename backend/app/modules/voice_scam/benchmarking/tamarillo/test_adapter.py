"""Torch-free checks; the torch path is verified by the Modal engineering smoke."""

import json

import pytest

from app.modules.voice_scam.benchmarking.tamarillo.adapter import (
    WINDOW,
    check_config,
    window_plan,
)

CONFIG = {
    "architectures": ["Wav2Vec2ForSequenceClassification"],
    "model_type": "wav2vec2",
    "use_weighted_layer_sum": True,
    "num_hidden_layers": 24,
    "hidden_size": 1024,
    "classifier_proj_size": 256,
    "id2label": {"0": "fake", "1": "real"},
}
PREPROCESSOR = {"sampling_rate": 16000, "do_normalize": True, "return_attention_mask": True}


@pytest.mark.parametrize("length", [1, 8000, WINDOW - 1, WINDOW, WINDOW + 1, 2 * WINDOW, 240_000])
def test_window_plan_covers_clip_once(length: int) -> None:
    plan = window_plan(length)
    assert abs(sum(weight for _, _, weight in plan) - 1) < 1e-12
    assert plan[0][0] == 0 and plan[-1][1] == length
    assert all(end - start == min(length, WINDOW) for start, end, _ in plan)
    covered = 0
    for start, end, weight in plan:
        assert start <= covered and weight == pytest.approx((end - covered) / length)
        covered = end


def test_window_plan_rejects_empty() -> None:
    with pytest.raises(ValueError):
        window_plan(0)


def test_config_accepts_pinned_facts() -> None:
    check_config(json.loads(json.dumps(CONFIG)), PREPROCESSOR)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id2label", {"0": "real", "1": "fake"}),
        ("use_weighted_layer_sum", False),
        ("num_hidden_layers", 12),
    ],
)
def test_config_rejects_label_or_architecture_drift(field: str, value: object) -> None:
    with pytest.raises(ValueError):
        check_config({**CONFIG, field: value}, PREPROCESSOR)


def test_config_rejects_preprocessing_drift() -> None:
    with pytest.raises(ValueError):
        check_config(CONFIG, {**PREPROCESSOR, "sampling_rate": 8000})
