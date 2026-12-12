"""Dependency injection for detectors. No provider client, masking or DB implementation."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol
from uuid import uuid4

from pydantic import BaseModel

from app.schemas.analysis import AnalysisMode, ErrorCode, ExtractedEntities, ModuleResult

if TYPE_CHECKING:
    from app.services.preprocessing.files import ValidatedFile


class AnalysisFailure(Exception):
    """Safe provider/helper failure; never put an SDK message or input in this exception."""

    def __init__(self, code: ErrorCode) -> None:
        self.code = code
        super().__init__(code)


@dataclass
class AnalysisBudget:
    """One shared counter/deadline per case, including provider retries.

    Provider adapters reserve each network attempt synchronously before awaiting I/O.
    All detector calls must use the same context on the same event loop.
    """

    max_calls: int = 3
    deadline: float = field(default_factory=lambda: time.monotonic() + 60)
    calls_used: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        if not 0 <= self.max_calls <= 3:
            raise ValueError("AI budget must be between zero and three attempts per case")

    def seconds_remaining(self) -> float:
        return max(0.0, self.deadline - time.monotonic())

    def reserve_call(self) -> None:
        if self.seconds_remaining() <= 0 or self.calls_used >= self.max_calls:
            raise AnalysisFailure("BUDGET_EXCEEDED")
        self.calls_used += 1


class StructuredProvider(Protocol):
    async def analyze_structured(
        self,
        task: str,
        content: str,
        response_schema: type[BaseModel],
        context: AnalysisContext,
    ) -> object:
        """Validate capabilities and reserve budget for every network attempt, including retry."""
        ...


@dataclass(kw_only=True)
class AnalysisContext:
    """Required helpers are injected by the orchestrator; there is no unsafe default masker."""

    mask_text: Callable[[str], str]
    extract_entities: Callable[[str], ExtractedEntities]
    provider: StructuredProvider | None = field(default=None, repr=False)
    analysis_mode: AnalysisMode = "RULES_ONLY"
    provider_timeout_seconds: float = 30.0
    budget: AnalysisBudget = field(default_factory=AnalysisBudget)
    request_id: str = field(default_factory=lambda: str(uuid4()))
    reviewed_hard_rules: frozenset[str] = frozenset()
    prepared_entities: ExtractedEntities | None = field(default=None, repr=False)
    external_ai_allowed: bool = False
    validated_file: ValidatedFile | None = field(default=None, repr=False)

    @property
    def ai_budget(self) -> AnalysisBudget:
        """Provider-facing alias: the SAME counter, never a second CallBudget(3)."""
        return self.budget

    @property
    def deadline_monotonic(self) -> float:
        return self.budget.deadline

    @property
    def privacy_filter(self) -> Callable[[str], str]:
        return self.mask_text

    @property
    def module_result_factory(self) -> type[ModuleResult]:
        """Transition bridge for N-02; new code imports ModuleResult directly."""
        return ModuleResult

    def get_validated_file(self, file_id: str) -> ValidatedFile:
        """Resolve only this case's active handle. No client paths or global registry."""
        current = self.validated_file
        if current is None or current.file_id != file_id:
            raise AnalysisFailure("EXTRACTION_FAILED")
        return current
