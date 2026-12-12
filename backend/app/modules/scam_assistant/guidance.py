"""Local explainability/next steps; optional helper, not an added API contract."""

from __future__ import annotations

from typing import TypedDict

from .catalog import KNOWLEDGE_SOURCES, PATTERNS
from .contracts import ModuleResult


class Guidance(TypedDict):
    reasons_vi: list[str]
    recommendations_vi: list[str]
    follow_up_questions_vi: list[str]
    background_sources: list[dict[str, str]]


def build_guidance(result: ModuleResult) -> Guidance:
    """The integrator may use reasons/actions in v1; other fields are internal.

    Background links explain general scam patterns. They never mean the user's
    account, sender or transaction was independently verified online.
    """
    ranks = {"critical": 3, "high": 2, "medium": 1, "low": 0}
    signals = sorted(
        result["signals"],
        key=lambda signal: (signal["hard"], ranks[signal["severity"]]),
        reverse=True,
    )
    codes = list(dict.fromkeys(signal["code"] for signal in signals))
    selected = [PATTERNS[code] for code in codes if code in PATTERNS]
    reasons = [pattern.message_vi for pattern in selected][:3]
    actions = list(dict.fromkeys(pattern.action_vi for pattern in selected))[:3]
    if not reasons:
        reasons = [
            "Chưa thấy dấu hiệu cảnh báo rõ trong phần nội dung đã xử lý."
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
        "background_sources": [dict(source) for source in KNOWLEDGE_SOURCES] if selected else [],
    }
