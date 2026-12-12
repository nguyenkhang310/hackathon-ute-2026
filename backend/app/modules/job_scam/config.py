"""Operator-only Job CLI configuration; no file reads or environment changes on import."""

import io
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values
from pydantic import SecretStr

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_ENV_FILE = Path(__file__).resolve().parents[4] / ".env"
MAX_ENV_BYTES = 65_536


@dataclass(frozen=True)
class JobConfig:
    api_key: SecretStr = field(repr=False)
    model: str
    search_key: SecretStr = field(repr=False)

    def summary(self) -> dict[str, str | bool]:
        """Presence only; this is not a connectivity/modality/quota check."""
        return {
            "gemini_api_key_configured": bool(self.api_key.get_secret_value()),
            "gemini_model": self.model,
            "brave_search_key_configured": bool(self.search_key.get_secret_value()),
        }


def load_config(
    env_file: Path | None = None, *, environ: Mapping[str, str] | None = None
) -> JobConfig:
    path = DEFAULT_ENV_FILE if env_file is None else env_file
    values: dict[str, str | None] = {}
    try:
        with path.open("rb") as source:
            raw = source.read(MAX_ENV_BYTES + 1)
    except FileNotFoundError:
        if env_file is not None:
            raise ValueError("INPUT_OR_CONFIG_INVALID") from None
    else:
        if len(raw) > MAX_ENV_BYTES:
            raise ValueError("INPUT_OR_CONFIG_INVALID")
        values = dict(dotenv_values(stream=io.StringIO(raw.decode("utf-8-sig")), interpolate=False))
    # Shell env takes precedence, including explicit empty values. Never mutate os.environ.
    values.update(os.environ if environ is None else environ)
    model = (values.get("GEMINI_MODEL") or DEFAULT_MODEL).strip()
    if not re.fullmatch(r"(?:models/)?[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", model):
        raise ValueError("INPUT_OR_CONFIG_INVALID")
    secrets = [
        (values.get(name) or "").strip() for name in ("GEMINI_API_KEY", "BRAVE_SEARCH_API_KEY")
    ]
    if any(len(value) > 2048 or any(char.isspace() for char in value) for value in secrets):
        raise ValueError("INPUT_OR_CONFIG_INVALID")
    return JobConfig(api_key=SecretStr(secrets[0]), model=model, search_key=SecretStr(secrets[1]))
