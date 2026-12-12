"""The evaluation follows docs/test-plan.md section 6 exactly (abstain is never dropped)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.modules.voice_scam.evaluate import compute_metrics, evaluate, main, outcome


def test_formulas_match_the_test_plan() -> None:
    rows = (
        [("scam", "alert")] * 6
        + [("scam", "clear")] * 1
        + [("scam", "abstain")] * 1
        + [("normal", "alert")] * 1
        + [("normal", "clear")] * 3
        + [("normal", "abstain")] * 1
    )
    m = compute_metrics(rows)
    assert (m.tp, m.fn, m.abstain_scam, m.fp, m.tn, m.abstain_normal, m.n) == (6, 1, 1, 1, 3, 1, 13)
    assert m.precision == round(6 / 7, 3)
    assert m.recall == round(6 / 8, 3)  # abstain counts against recall
    assert m.fpr == round(1 / 5, 3)  # abstain stays in the normal denominator
    assert m.coverage == round(11 / 13, 3)


def test_zero_denominators_are_none_not_100_percent() -> None:
    m = compute_metrics([("normal", "clear")])
    assert m.precision is None and m.recall is None and m.fpr == 0.0
    assert compute_metrics([]).coverage is None


def test_unknown_rows_are_rejected() -> None:
    with pytest.raises(ValueError):
        compute_metrics([("invalid", "alert")])


def test_outcome_mapping() -> None:
    assert [outcome(r) for r in ("DANGEROUS", "SUSPICIOUS", "SAFE", "UNKNOWN")] == [
        "alert",
        "alert",
        "clear",
        "abstain",
    ]


def test_fixture_evaluation_matches_labels_except_known_limitation() -> None:
    report = evaluate()
    m = report["metrics"]
    assert m["n"] == 13 and m["fp"] == 0
    assert [e["id"] for e in report["errors"]] == ["VS06"]  # evasive request, documented FN
    assert [(i["id"], i["risk"]) for i in report["invalid_cases"]] == [("VS14", "UNKNOWN")]


def test_missing_transcripts_become_abstain_not_safe() -> None:
    report = evaluate({})
    m = report["metrics"]
    assert m["abstain_scam"] + m["abstain_normal"] == m["n"] and m["coverage"] == 0.0


def test_cli_writes_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "eval.json"
    assert main(["--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["layer"] == "rules only"
    assert "precision=" in capsys.readouterr().out
