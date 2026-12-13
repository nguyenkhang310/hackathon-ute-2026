"""Server-side assistant configuration. Models and keys never come from HTTP input."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

# Official current Live model (Gemini API docs, checked 2026-12-13). Override with
# GEMINI_LIVE_MODEL in .env when the team moves to another documented model.
DEFAULT_LIVE_MODEL = "gemini-4-live"
LIVE_VOICES = {
    "vi": {"female": "Erinome", "male": "Iapetus"},
    "en": {"female": "Kore", "male": "Puck"},
}


@dataclass(frozen=True)
class AssistantConfig:
    keys: tuple[str, ...] = field(default=(), repr=False)
    chat_model: str = ""
    live_model: str = DEFAULT_LIVE_MODEL
    enabled: bool = False

    @property
    def chat_ready(self) -> bool:
        return self.enabled and bool(self.keys) and bool(self.chat_model)

    @property
    def live_ready(self) -> bool:
        return self.enabled and bool(self.keys) and bool(self.live_model)

    @classmethod
    def from_settings(cls, config: Mapping[str, str]) -> AssistantConfig:
        raw = config.get("GEMINI_API_KEYS") or config.get("GEMINI_API_KEY") or ""
        keys = tuple(dict.fromkeys(k.strip() for k in raw.split(",") if k.strip()))
        return cls(
            keys=keys,
            # Optional separate chat model (own quota); defaults to the shared model.
            chat_model=(
                config.get("GEMINI_ASSISTANT_MODEL") or config.get("GEMINI_MODEL") or ""
            ).strip(),
            live_model=(config.get("GEMINI_LIVE_MODEL") or DEFAULT_LIVE_MODEL).strip(),
            enabled=config.get("AI_PROVIDER", "").lower() == "gemini"
            and config.get("ASSISTANT_ENABLED", "true").lower() != "false",
        )
