"""Check denominator handling and keep known counterexamples visible."""

import json
from pathlib import Path

import pytest

from app.modules.scam_assistant.evaluate import evaluate


def test_empty_set_has_no_misleading_perfect_metrics():
    result = evaluate([])
    assert result["sample_count"] == 0
    assert result["signal_precision"] is None
    assert result["signal_recall"] is None
    assert result["signal_false_positive_rate"] is None


def test_challenges_are_counted_instead_of_silently_removed():
    dataset = json.loads((Path(__file__).parents[1] / "fixtures/cases.json").read_text())
    result = evaluate(dataset["cases"])
    assert result["sample_count"] == 44
    assert len(result["mismatches"]) >= 2  # Realistic indirect requests are a known gap.
    assert "no final risk/SAFE" in result["scope"]


def test_unrecognized_scenario_label_fails_loudly():
    with pytest.raises(ValueError):
        evaluate([{"id": "wrong", "text": "x", "label": "made up", "challenge": False}])
