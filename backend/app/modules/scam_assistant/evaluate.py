"""Reproducible rule-signal benchmark, NOT the shared final-risk evaluation.

Run: PYTHONPATH=backend python -m app.modules.scam_assistant.evaluate
No input uploads, network, provider or database. Only team synthetic fixtures.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict

from .rules import detect_rules


class Case(TypedDict):
    id: str
    text: str
    label: str
    challenge: bool


def _ratio(top: int, bottom: int) -> float | None:
    return round(top / bottom, 4) if bottom else None


def evaluate(cases: list[Case]) -> dict[str, object]:
    counts = {
        "hit_suspicious": 0,
        "hit_ordinary": 0,
        "no_hit_suspicious": 0,
        "no_hit_ordinary": 0,
    }
    mismatches = []
    for case in cases:
        if case["label"] not in {"suspicious", "ordinary"}:
            raise ValueError("Unknown synthetic label")
        hit = bool(detect_rules(case["text"]))
        counts[("hit_" if hit else "no_hit_") + case["label"]] += 1
        if hit != (case["label"] == "suspicious"):
            mismatches.append(
                {"id": case["id"], "expected_scenario": case["label"], "rule_hit": hit}
            )
    tp, fp = counts["hit_suspicious"], counts["hit_ordinary"]
    fn, tn = counts["no_hit_suspicious"], counts["no_hit_ordinary"]
    return {
        "scope": (
            "synthetic RULE SIGNALS only; no final risk/SAFE, Gemini, "
            "image accuracy or real-world claims"
        ),
        "sample_count": len(cases),
        "counts": counts,
        "signal_precision": _ratio(tp, tp + fp),
        "signal_recall": _ratio(tp, tp + fn),
        "signal_false_positive_rate": _ratio(fp, fp + tn),
        "mismatches": mismatches,
    }


def main() -> None:
    dataset = json.loads(
        (Path(__file__).parent / "fixtures/cases.json").read_text(encoding="utf-8")
    )
    cases = dataset["cases"]
    print(
        json.dumps(
            {
                "dataset_version": dataset["dataset_version"],
                "all_cases": evaluate(cases),
                "baseline": evaluate([c for c in cases if not c["challenge"]]),
                "challenge": evaluate([c for c in cases if c["challenge"]]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
