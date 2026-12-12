"""Composable Scam Assistant: rules first, shared provider, grounded signals only."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping

from .catalog import PATTERNS
from .contracts import (
    AssistantContext,
    Confidence,
    Entities,
    ModuleResult,
    PreparedInputLike,
    PreparedText,
    Signal,
    ValidatedFileLike,
    empty_entities,
)
from .evidence import safe_evidence, safety_redact, sanitize_url
from .model_output import Dumpable, InvalidModelOutput, parse_observation
from .normalization import quote_key
from .prompts import MODEL_LIMITATIONS, MODEL_SCHEMA, TASK_NAME, model_content
from .rules import detect_rules

_SAFE_ERRORS = frozenset(
    {
        "PROVIDER_UNAVAILABLE",
        "PROVIDER_TIMEOUT",
        "UNSUPPORTED_MODALITY",
        "INVALID_PROVIDER_OUTPUT",
        "BUDGET_EXCEEDED",
        "EXTRACTION_FAILED",
    }
)


def _result() -> ModuleResult:
    return {
        "module": "scam_assistant",
        "status": "PARTIAL",
        "coverage_complete": False,
        "signals": [],
        "entities": empty_entities(),
        "analysis_mode": "RULES_ONLY",
        "limitations_vi": [],
        "error_code": None,
    }


def _signal(
    code: str,
    evidence: str,
    source: str,
    context: AssistantContext,
    confidence: Confidence = "high",
    *,
    hard_allowed: bool = True,
) -> Signal:
    pattern = PATTERNS[code]
    return {
        "module": "scam_assistant",
        "code": code,
        "severity": pattern.severity,
        "hard": pattern.hard and hard_allowed if source == "rule" else False,
        "message_vi": pattern.message_vi,
        "evidence": safe_evidence(evidence, context.mask_text),
        "source": "rule" if source == "rule" else "model",
        "confidence": confidence,
        "contributors": [{"module": "scam_assistant", "source": source}],
    }


def _deduplicate(signals: list[Signal]) -> list[Signal]:
    output: dict[tuple[str, str], Signal] = {}
    for signal in signals:
        key = signal["code"], quote_key(signal["evidence"]).strip(" .!?;…")
        if key not in output:
            output[key] = signal
            continue
        existing = output[key]
        for contributor in signal["contributors"]:
            if contributor not in existing["contributors"]:
                existing["contributors"].append(contributor)
        # Preserve deterministic hard evidence; never let model data downgrade it.
        if signal["hard"]:
            existing["hard"] = True
            existing["source"] = "rule"
    return list(output.values())


def _entities(text: str, context: AssistantContext) -> tuple[Entities, bool]:
    if context.extract_entities is None:
        return empty_entities(), True  # Shared orchestrator may already extract them.
    try:
        raw = context.extract_entities(text)
        if isinstance(raw, Dumpable):
            raw = raw.model_dump()
        if not isinstance(raw, Mapping):
            return empty_entities(), False
        result = empty_entities()
        for key in ("urls", "phones_masked", "bank_accounts_masked"):
            values = raw.get(key, [])
            if not isinstance(values, list) or any(not isinstance(item, str) for item in values):
                return empty_entities(), False
            result[key] = list(
                dict.fromkeys(
                    sanitize_url(value)
                    if key == "urls"
                    else safe_evidence(value, context.mask_text)
                    for value in values[:20]
                )
            )
        return result, True
    except Exception:  # noqa: BLE001 - isolate an injected helper; never expose its exception text.
        return empty_entities(), False


def _safe_provider_error(error: Exception) -> str:
    code = getattr(error, "code", None)
    return code if isinstance(code, str) and code in _SAFE_ERRORS else "PROVIDER_UNAVAILABLE"


async def analyze(input_data: PreparedInputLike, context: AssistantContext) -> ModuleResult:
    """Analyze prepared text/OCR/transcript; no I/O except the injected provider.

    No public risk level/score is assigned here. Missing AI always leaves coverage
    incomplete so the shared Risk Fusion cannot interpret an outage as SAFE.
    """
    result = _result()
    text = input_data.text
    if not isinstance(text, str) or not text.strip():
        result["status"] = "NOT_SUPPORTED" if input_data.input_type == "url" else "PARTIAL"
        result["error_code"] = "EXTRACTION_FAILED"
        result["limitations_vi"] = [
            "Chưa có nội dung đọc được để phân tích; vui lòng gửi nội dung rõ hơn."
        ]
        return result
    if len(text) > context.text_max_chars:
        result["status"], result["error_code"] = "FAILED", "MODULE_FAILED"
        result["limitations_vi"] = ["Nội dung vượt giới hạn xử lý của module."]
        return result

    hits = detect_rules(text)
    result["signals"] = [
        _signal(hit.code, hit.evidence, "rule", context, hard_allowed=hit.hard_allowed)
        for hit in hits
    ]
    result["entities"], entities_ok = _entities(text, context)
    if not entities_ok:
        result["limitations_vi"].append(
            "Chưa hoàn tất xử lý thông tin định danh; không trả dữ liệu chưa che."
        )
    if input_data.extraction_source == "ocr":
        result["limitations_vi"].append(
            "Phân tích nội dung đọc từ ảnh, chưa xác minh danh tính hoặc giao dịch."
        )
    if context.provider is None or context.analysis_mode == "RULES_ONLY":
        result["error_code"] = "PROVIDER_UNAVAILABLE"
        result["limitations_vi"].append(
            "Chưa hoàn tất phân tích AI; kết quả hiện chỉ dựa trên các dấu hiệu quy tắc."
        )
        return result
    if context.mask_text is None:
        result["error_code"] = "MODULE_FAILED"
        result["limitations_vi"].append(
            "Chưa có bộ lọc riêng tư; module chưa gửi nội dung sang AI."
        )
        return result
    try:
        masked = context.mask_text(text)
        if not isinstance(masked, str) or not masked.strip():
            raise ValueError("Invalid privacy output")
        masked = safety_redact(masked)
    except Exception:  # noqa: BLE001 - privacy must fail closed even if a shared callback crashes.
        result["error_code"] = "MODULE_FAILED"
        result["limitations_vi"].append(
            "Chưa hoàn tất che thông tin riêng tư; module chưa gửi nội dung sang AI."
        )
        return result

    result["analysis_mode"] = context.analysis_mode
    try:
        async with asyncio.timeout(context.timeout_seconds):
            payload = await context.provider.analyze_structured(
                task=TASK_NAME,
                content=model_content(masked, [hit.code for hit in hits]),
                response_schema=MODEL_SCHEMA,
                context=context.shared_context,
            )
        observation = parse_observation(payload, masked)
    except InvalidModelOutput:
        result["error_code"] = "INVALID_PROVIDER_OUTPUT"
        result["limitations_vi"].append(
            "Phản hồi AI không đáp ứng yêu cầu dữ liệu hoặc bằng chứng."
        )
        return result
    except TimeoutError:
        result["error_code"] = "PROVIDER_TIMEOUT"
        result["limitations_vi"].append(
            "Phân tích AI quá thời gian; các dấu hiệu quy tắc vẫn được giữ lại."
        )
        return result
    except Exception as error:  # noqa: BLE001 - provider boundary; sanitized code only, no exception log.
        result["error_code"] = _safe_provider_error(error)
        result["limitations_vi"].append("Chưa hoàn tất phân tích AI; vẫn giữ các bằng chứng đã có.")
        return result

    result["signals"].extend(
        _signal(candidate.code, candidate.quote, "model", context, candidate.confidence)
        for candidate in observation.candidates
    )
    result["signals"] = _deduplicate(result["signals"])
    result["limitations_vi"].extend(observation.limitations)
    complete = (
        input_data.extraction_complete
        and observation.assessment != "insufficient_evidence"
        and observation.rejected_count == 0
        and entities_ok
        and MODEL_LIMITATIONS["ambiguous_context"] not in observation.limitations
    )
    result["coverage_complete"] = bool(complete)
    result["status"] = "SUCCEEDED" if complete else "PARTIAL"
    if observation.rejected_count:
        result["error_code"] = "INVALID_PROVIDER_OUTPUT"
        result["limitations_vi"].append(
            "Một số dẫn chứng AI không khớp nội dung hoặc bỏ qua ngữ cảnh phủ định."
        )
    elif not complete:
        result["limitations_vi"].append("Chưa có đủ dữ liệu hoặc ngữ cảnh để hoàn tất đánh giá.")
    if context.analysis_mode == "MOCK":
        result["limitations_vi"].append(
            "Đang dùng provider giả lập; chưa chứng minh phân tích AI thật."
        )
    result["limitations_vi"] = list(dict.fromkeys(result["limitations_vi"]))
    return result


async def analyze_image(file: ValidatedFileLike, context: AssistantContext) -> ModuleResult:
    """Convenience composition: Gemini image extraction then the same text detector.

    The orchestrator can call image.extract_image_text once instead and share the
    PreparedInput with Job/Phishing, avoiding another OCR call for each module.
    """
    from app.services.preprocessing.image import extract_image_text

    extracted = await extract_image_text(file, context)
    prepared = PreparedText(
        text=extracted["text"],
        input_type="image",
        extraction_source="ocr",
        extraction_complete=extracted["complete"],
    )
    result = await analyze(prepared, context)
    if extracted["analysis_mode"] == "MOCK" or (
        extracted["analysis_mode"] == "REAL" and result["analysis_mode"] == "RULES_ONLY"
    ):
        # Vision may have run even when no readable text reaches the detector.
        # Preserve that stage's mode instead of hiding a real extraction call.
        result["analysis_mode"] = extracted["analysis_mode"]
    result["limitations_vi"] = list(
        dict.fromkeys(extracted["limitations_vi"] + result["limitations_vi"])
    )
    if extracted["error_code"] is not None and result["error_code"] in {
        None,
        "EXTRACTION_FAILED",
    }:
        result["error_code"] = extracted["error_code"]
    return result
