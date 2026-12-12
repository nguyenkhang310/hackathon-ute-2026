"""ShipCODE SENTINAL Scam Assistant; no server, SDK client or database side effects."""

from .contracts import AssistantContext, PreparedText
from .detector import analyze, analyze_image
from .guidance import build_guidance

__all__ = [
    "AssistantContext",
    "PreparedText",
    "analyze",
    "analyze_image",
    "build_guidance",
]
