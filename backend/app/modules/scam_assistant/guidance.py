"""Local explainability/next steps; optional helper, not an added API contract."""

from __future__ import annotations

from typing import TypedDict

from .catalog import PATTERNS
from .contracts import ModuleResult
from .evidence import safe_evidence
from .knowledge import load_knowledge, matched_scenarios, ranked_signals


class Guidance(TypedDict):
    reasons_vi: list[str]
    recommendations_vi: list[str]
    follow_up_questions_vi: list[str]
    background_sources: list[dict[str, str]]
    catalog_version: str
    scenario_ids: list[str]


def build_guidance(result: ModuleResult) -> Guidance:
    """The integrator may use reasons/actions in v1; other fields are internal.

    Background links explain general scam patterns. They never mean the user's
    account, sender or transaction was independently verified online.
    """
    knowledge = load_knowledge()
    signals = ranked_signals(result["signals"])
    codes = [signal["code"] for signal in signals]
    selected = [PATTERNS[code] for code in codes if code in PATTERNS]
    reasons = []
    for signal in signals[:3]:
        quote = safe_evidence(signal["evidence"])
        excerpt = quote if len(quote) <= 160 else quote[:157] + "…"
        reasons.append(f"“{excerpt}” — {knowledge.rules[signal['code']].why_vi}")
    actions = list(dict.fromkeys(knowledge.rules[code].verify_vi for code in codes))[:3]
    scenarios = matched_scenarios(signals)
    if scenarios and reasons:
        reasons[0] = f"Có điểm tương đồng với mẫu “{scenarios[0].title_vi}”: {reasons[0]}"
    if not reasons:
        reasons = [
            "Có tín hiệu cảnh báo nhưng chưa có trích dẫn hiển thị được để giải thích đầy đủ."
            if result["signals"]
            else "Chưa thấy dấu hiệu cảnh báo rõ trong phần nội dung đã xử lý."
            if result["coverage_complete"]
            else "Chưa có đủ dữ liệu hoặc chưa hoàn tất các bước phân tích cần thiết."
        ]
    if not actions:
        actions = [
            "Xác minh nguồn gửi bằng kênh chính thức đã biết trước khi làm theo yêu cầu nhạy cảm."
        ]
    follow_ups: list[str] = []
    if not result["coverage_complete"] or any(s["confidence"] == "low" for s in signals):
        follow_ups = list(dict.fromkeys(pattern.follow_up_vi for pattern in selected))[:2]
        if not follow_ups:
            follow_ups = [
                "Bạn có thể cung cấp phần nội dung rõ hơn và che thông tin riêng tư không?",
                "Người liên hệ đang yêu cầu bạn cung cấp thông tin hay thực hiện việc gì?",
            ]
    return {
        "reasons_vi": reasons,
        "recommendations_vi": actions,
        "follow_up_questions_vi": follow_ups,
        "catalog_version": knowledge.version,
        "scenario_ids": [scenario.id for scenario in scenarios],
        "background_sources": [
            {
                "id": source_id,
                **knowledge.sources[source_id].model_dump(),
                "kind": "background_guidance",
            }
            for source_id in dict.fromkeys(
                source_id for code in codes for source_id in knowledge.rules[code].source_ids
            )
        ],
    }
