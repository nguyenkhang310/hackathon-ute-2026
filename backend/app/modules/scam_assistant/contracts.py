"""Internal dependency-injection types matching docs/api.md, not a second HTTP schema.

The integrator may supply its Pydantic PreparedInput by attribute access. The
module returns a plain ModuleResult mapping that the shared schema can validate.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from math import isfinite
from pathlib import Path
from typing import Literal, Protocol, TypedDict

from app.services.preprocessing.privacy import mask_text as shared_mask_text

AnalysisMode = Literal["REAL", "RULES_ONLY", "MOCK"]
ModuleStatus = Literal["SUCCEEDED", "PARTIAL", "FAILED", "NOT_SUPPORTED"]
Severity = Literal["low", "medium", "high", "critical"]
Confidence = Literal["low", "medium", "high"]


class Contributor(TypedDict):
    module: str
    source: str


class Signal(TypedDict):
    module: str
    code: str
    severity: Severity
    hard: bool
    message_vi: str
    evidence: str
    source: Literal["rule", "model", "reputation"]
    confidence: Confidence
    contributors: list[Contributor]


class Entities(TypedDict):
    urls: list[str]
    phones_masked: list[str]
    bank_accounts_masked: list[str]


class ModuleResult(TypedDict):
    module: str
    status: ModuleStatus
    coverage_complete: bool
    signals: list[Signal]
    entities: Entities
    analysis_mode: AnalysisMode
    limitations_vi: list[str]
    error_code: str | None


class ExtractionResult(TypedDict):
    text: str | None
    complete: bool
    analysis_mode: AnalysisMode
    limitations_vi: list[str]
    error_code: str | None


class PreparedInputLike(Protocol):
    @property
    def input_type(self) -> str: ...

    @property
    def text(self) -> str | None: ...

    @property
    def extraction_complete(self) -> bool: ...

    @property
    def extraction_source(self) -> str | None: ...


class ValidatedFileLike(Protocol):
    """Server-owned upload validated by TK-01; never a client-supplied path."""

    @property
    def media_type(self) -> str: ...

    @property
    def size_bytes(self) -> int: ...

    @property
    def path(self) -> Path: ...

    @property
    def width(self) -> int | None: ...

    @property
    def height(self) -> int | None: ...


class StructuredProvider(Protocol):
    async def analyze_structured(
        self,
        task: str,
        content: object,
        response_schema: Mapping[str, object],
        context: object,
    ) -> object: ...

    async def extract_image_text(self, file: ValidatedFileLike, context: object) -> object: ...


@dataclass(frozen=True, slots=True)
class PreparedText:
    """Convenience input for tests/CLI; the shared PreparedInput also works."""

    text: str | None = field(repr=False)
    input_type: str = "text"
    extraction_complete: bool = True
    extraction_source: str | None = "user_text"


@dataclass(frozen=True, slots=True)
class AssistantContext:
    """Per-case module adapter; forward provider_context to preserve shared budgets.

    The runtime SDK belongs to N-01. No key/model/environment is read here.
    REAL/MOCK is a server setting, never derived from model output or HTTP input.
    """

    provider: StructuredProvider | None = field(default=None, repr=False)
    analysis_mode: AnalysisMode = "RULES_ONLY"
    mask_text: Callable[[str], str] | None = field(default=shared_mask_text, repr=False)
    extract_entities: Callable[[str], object] | None = field(default=None, repr=False)
    provider_context: object | None = field(default=None, repr=False)
    timeout_seconds: float = 30.0
    text_max_chars: int = 10_000
    image_max_bytes: int = 10 * 1024 * 1024
    image_max_pixels: int = 20_000_000

    def __post_init__(self) -> None:
        if self.analysis_mode not in {"REAL", "RULES_ONLY", "MOCK"}:
            raise ValueError("Unsupported server analysis mode.")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isfinite(self.timeout_seconds)
            or not 0 < self.timeout_seconds <= 30
        ):
            raise ValueError("Timeout must be greater than zero and at most 30 seconds per call.")
        if type(self.text_max_chars) is not int or not 1 <= self.text_max_chars <= 10_000:
            raise ValueError("Invalid text size limit.")
        if any(
            type(value) is not int or value < 1
            for value in (self.image_max_bytes, self.image_max_pixels)
        ):
            raise ValueError("Invalid image limit.")
        if self.image_max_bytes > 10 * 1024 * 1024 or self.image_max_pixels > 20_000_000:
            raise ValueError("Image limits must not exceed the shared upload policy.")

    @property
    def shared_context(self) -> object:
        return self.provider_context if self.provider_context is not None else self


def empty_entities() -> Entities:
    return {"urls": [], "phones_masked": [], "bank_accounts_masked": []}
