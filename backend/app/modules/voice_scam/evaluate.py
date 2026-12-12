"""Evaluate Voice Scam on the labelled fixtures, following docs/test-plan.md section 6.

Rule-only layer for now (the model step needs N-01). Outcomes: alert (SUSPICIOUS or
DANGEROUS), clear (SAFE), abstain (UNKNOWN / not analysable). Abstentions are reported,
never dropped. Cases labelled "invalid" (no speech) are reported separately.

Usage, from ``backend/``:
    python -m app.modules.voice_scam.evaluate                       # transcripts = fixture scripts
    python -m app.modules.voice_scam.evaluate --transcripts asr.json  # {"VS01": "text", ...}
Writes ``evaluation-output/voice_scam_eval.json`` (git-ignored).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app.modules.voice_scam.rules import VoiceSignal, detect

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def rule_only_risk(signals: list[VoiceSignal], transcript: str) -> str:
    """D-06 for the rule layer alone: hard floor, any warning, otherwise SAFE; no text -> UNKNOWN."""
    if not transcript.strip():
        return "UNKNOWN"
    if any(s.hard and s.severity in {"high", "critical"} for s in signals):
        return "DANGEROUS"
    return "SUSPICIOUS" if signals else "SAFE"


def outcome(risk: str) -> str:
    return {"SUSPICIOUS": "alert", "DANGEROUS": "alert", "SAFE": "clear"}.get(risk, "abstain")


@dataclass(frozen=True)
class Metrics:
    n: int
    tp: int
    fp: int
    tn: int
    fn: int
    abstain_scam: int
    abstain_normal: int
    precision: float | None
    recall: float | None
    fpr: float | None
    coverage: float | None


def _ratio(num: int, den: int) -> float | None:
    return None if den == 0 else round(num / den, 3)


def compute_metrics(rows: list[tuple[str, str]]) -> Metrics:
    """rows = (label in {scam, normal}, outcome in {alert, clear, abstain})."""
    count = {(label, out): 0 for label in ("scam", "normal") for out in ("alert", "clear", "abstain")}
    for label, out in rows:
        if (label, out) not in count:
            raise ValueError(f"unexpected row {(label, out)}")
        count[(label, out)] += 1
    tp, fn, a_pos = count[("scam", "alert")], count[("scam", "clear")], count[("scam", "abstain")]
    fp, tn, a_neg = count[("normal", "alert")], count[("normal", "clear")], count[("normal", "abstain")]
    n = len(rows)
    return Metrics(
        n=n,
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        abstain_scam=a_pos,
        abstain_normal=a_neg,
        precision=_ratio(tp, tp + fp),
        recall=_ratio(tp, tp + fn + a_pos),
        fpr=_ratio(fp, fp + tn + a_neg),
        coverage=_ratio(tp + fp + tn + fn, n),
    )


def evaluate(transcripts: dict[str, str] | None = None) -> dict[str, Any]:
    data = json.loads((FIXTURES / "cases.json").read_text(encoding="utf-8"))
    rows, details, invalid = [], [], []
    for case in data["cases"]:
        text = case["transcript"] if transcripts is None else transcripts.get(case["id"], "")
        signals = detect(text)
        risk = rule_only_risk(signals, text)
        detail = {
            "id": case["id"],
            "label": case["label"],
            "risk": risk,
            "outcome": outcome(risk),
            "codes": sorted(s.code for s in signals),
            "expected": sorted(case["expected_signals"]),
        }
        details.append(detail)
        if case["label"] in ("scam", "normal"):
            rows.append((case["label"], outcome(risk)))
        else:
            invalid.append(detail)
    return {
        "dataset_version": data["version"],
        "transcript_source": "fixture scripts" if transcripts is None else "provided transcripts",
        "layer": "rules only",
        "metrics": asdict(compute_metrics(rows)),
        "invalid_cases": invalid,
        "errors": [
            d
            for d in details
            if d["label"] in ("scam", "normal") and (d["outcome"] == "alert") != (d["label"] == "scam")
        ],
        "details": details,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--transcripts", type=Path, help="JSON object {case_id: transcript}")
    parser.add_argument("--out", type=Path, default=Path("evaluation-output") / "voice_scam_eval.json")
    args = parser.parse_args(argv)
    transcripts = json.loads(args.transcripts.read_text(encoding="utf-8")) if args.transcripts else None
    report = evaluate(transcripts)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    m = report["metrics"]
    sys.stdout.write(
        f"{report['layer']} | {report['transcript_source']} | dataset {report['dataset_version']}\n"
        f"N={m['n']} TP={m['tp']} FP={m['fp']} TN={m['tn']} FN={m['fn']} "
        f"A+={m['abstain_scam']} A-={m['abstain_normal']}\n"
        f"precision={m['precision']} recall={m['recall']} FPR={m['fpr']} coverage={m['coverage']}\n"
        f"errors={[e['id'] for e in report['errors']]} invalid={[(i['id'], i['risk']) for i in report['invalid_cases']]}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
