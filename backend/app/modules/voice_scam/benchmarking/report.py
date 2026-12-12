"""Readable report of observed results; absent metrics remain unavailable."""

import json
from typing import Any


def percent(value: object) -> str:
    return f"{100 * value:.2f}%" if isinstance(value, (int, float)) else "N/A"


def markdown(report: dict[str, Any]) -> str:
    lines = [
        "# ShipCODE SENTINAL — Audio benchmark",
        "",
        f"Status: {report['status']}",
        "",
        "Pilot report only. This does not certify speaker identity, Vietnamese accuracy "
        "in production, or that content is safe.",
        "",
    ]
    if report.get("reason"):
        lines += [str(report["reason"]), ""]
    if "threshold" in report:
        lines += [
            f"Threshold: {report['threshold']:.8g} (higher score means spoof).",
            "Chosen using calibration/raw only; evaluation/stress did not tune it.",
            "",
        ]
    lines += [
        "| Condition | Attempted | Scored | Coverage | EER | AUC | False alarm | Miss |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for condition, result in report.get("evaluation", {}).items():
        auc = result.get("roc_auc")
        auc_text = f"{auc:.4f}" if isinstance(auc, (int, float)) else "N/A"
        lines.append(
            f"| {condition} | {result['attempted']} | {result['scored']} | "
            f"{percent(result['coverage'])} | {percent(result.get('eer'))} | {auc_text} | "
            f"{percent(result.get('false_alarm_rate'))} | {percent(result.get('miss_rate'))} |"
        )
        if result.get("score_orientation_warning"):
            lines += [
                "",
                f"Warning ({condition}): AUC < 0.5. Inspect score direction, labels "
                "and domain shift; do not flip signs using held-out answers.",
                "",
            ]
    lines += [
        "",
        "## Provenance",
        "",
        "```json",
        json.dumps(report.get("provenance", {}), ensure_ascii=False, indent=2),
        "```",
        "",
        "See report.json for class coverage, errors, subgroup and matched-pair "
        "results. Unknown metadata was not inferred by AI.",
        "",
    ]
    return "\n".join(lines)
