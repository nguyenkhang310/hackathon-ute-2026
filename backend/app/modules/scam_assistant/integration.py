"""Bind NK's detector to the pulled shared schemas/context/provider, without HTTP/DB."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.analysis import ContractModel, ModuleResult, PreparedInput
from app.services.ai_provider.provider import prepare_text_content
from app.services.context import AnalysisContext

from .catalog import PATTERNS
from .contracts import AssistantContext
from .detector import analyze
from .knowledge import load_knowledge
from .prompts import INSTRUCTIONS_VI


class Candidate(ContractModel):
    code: str = Field(
        json_schema_extra={"enum": list(PATTERNS)},
        description="Chọn một mã trong catalog: "
        + "; ".join(
            f"{code}: {rule.condition_vi} Không đủ: {rule.insufficient_alone_vi}"
            for code, rule in load_knowledge().rules.items()
        ),
    )
    quote: str = Field(
        min_length=6,
        max_length=320,
        description=(
            "Trích nguyên văn, bao gồm hành động liên quan và phủ định nếu có; không bịa chữ."
        ),
    )
    confidence: Literal["low", "medium", "high"]


class Observation(ContractModel):
    model_config = {
        **ContractModel.model_config,
        "json_schema_extra": {"description": INSTRUCTIONS_VI},
    }
    assessment: Literal["has_signals", "no_clear_signals", "insufficient_evidence"]
    signals: list[Candidate] = Field(max_length=12)
    limitations: list[Literal["ambiguous_context", "unverified_identity", "unverified_payment"]] = (
        Field(max_length=3)
    )


class SharedProviderAdapter:
    """Protocol conversion only; SDK/client/key/budget remain in the common provider."""

    def __init__(self, context: AnalysisContext) -> None:
        self.context = context

    async def analyze_structured(
        self, task: str, content: object, response_schema: object, context: object
    ) -> object:
        if (
            not isinstance(content, dict)
            or not isinstance(content.get("message"), str)
            or self.context.provider is None
        ):
            raise ValueError("Invalid prepared request")
        return await self.context.provider.analyze_structured(
            "analyze_scam", content["message"], Observation, self.context
        )

    async def extract_image_text(self, file: object, context: object) -> object:
        from app.services.context import AnalysisFailure

        method = getattr(self.context.provider, "extract_image_text", None)
        if not callable(method):
            raise AnalysisFailure("UNSUPPORTED_MODALITY")
        return await method(file, self.context)


def module_context(context: AnalysisContext) -> AssistantContext:
    def model_mask(text: str) -> str:
        # Must be identical to the provider's idempotent text projection. Model
        # quotes are checked against the actual redacted message, never raw input.
        return prepare_text_content(text, context.mask_text)

    return AssistantContext(
        provider=SharedProviderAdapter(context) if context.provider is not None else None,
        analysis_mode=context.analysis_mode,
        mask_text=model_mask,
        extract_entities=context.extract_entities,
        provider_context=context,
        timeout_seconds=context.provider_timeout_seconds,
    )


async def analyze_shared(input_data: PreparedInput, context: AnalysisContext) -> ModuleResult:
    raw = await analyze(input_data, module_context(context))
    # Shared hard-rule configuration is server-owned; do not accept it from HTTP.
    for signal in raw["signals"]:
        signal["hard"] = signal["hard"] and signal["code"] in context.reviewed_hard_rules
    if len(raw["signals"]) > 64:
        raw["signals"] = sorted(
            raw["signals"], key=lambda s: (s["hard"], s["severity"] == "critical"), reverse=True
        )[:64]
        raw["status"], raw["coverage_complete"], raw["error_code"] = (
            "PARTIAL",
            False,
            "MODULE_FAILED",
        )
        raw["limitations_vi"].append(
            "Nội dung có nhiều dấu hiệu; kết quả đã giới hạn, cần xem xét thêm."
        )
    return ModuleResult.model_validate(raw)
