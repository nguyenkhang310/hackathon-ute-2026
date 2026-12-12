"""Phishing rules adapter; shared-schema construction belongs to integration."""

from collections.abc import Mapping
from typing import Any, cast

from app.modules.phishing.rules import URLValidationError, analyze_url
from app.schemas.analysis import ModuleResult, PreparedInput
from app.services.context import AnalysisContext
from app.services.preprocessing.text import MAX_TEXT_CHARS, MAX_URLS, extract_entities

_LIMITATIONS = [
    "Chỉ kiểm tra chuỗi URL tại chỗ; không truy cập website hoặc theo chuyển hướng.",
    "Chưa dùng model, reputation hoặc danh mục thương hiệu/shortener đã xác minh.",
    "Không có cảnh báo không đồng nghĩa URL hoặc nội dung website an toàn.",
]


class SharedSchemaUnavailable(RuntimeError):
    """Integration must supply the actual shared ModuleResult constructor."""

    def __init__(self) -> None:
        super().__init__("Chưa kết nối schema ModuleResult chung.")


def _get(value: object, key: str, default: Any = None) -> Any:
    return value.get(key, default) if isinstance(value, Mapping) else getattr(value, key, default)


def _result(status: str, *, complete: bool = False, error: str | None = None) -> dict[str, Any]:
    return {
        "module": "phishing",
        "status": status,
        "coverage_complete": complete,
        "signals": [],
        "entities": {"urls": [], "phones_masked": [], "bank_accounts_masked": []},
        "analysis_mode": "RULES_ONLY",
        "limitations_vi": list(_LIMITATIONS),
        "error_code": error,
    }


def analyze_standalone(input_data: object) -> dict[str, Any]:
    """Execute real local rules and return a plain payload, NOT a shared ModuleResult.

    This entrypoint also supports standalone verification. The async entrypoint
    binds it to Long's shared ModuleResult. No final risk_level is calculated.
    """
    input_type = _get(input_data, "input_type")
    if not isinstance(input_type, str) or input_type not in {
        "text",
        "url",
        "image",
        "qr",
        "audio",
        "job",
    }:
        return _result("NOT_SUPPORTED")
    text = _get(input_data, "text")
    candidates = _get(input_data, "urls", [])
    extraction_complete = _get(input_data, "extraction_complete", False)
    if type(extraction_complete) is not bool:
        return _result("FAILED", error="MODULE_FAILED")
    if not isinstance(candidates, list) or len(candidates) > MAX_URLS:
        return _result("FAILED", error="MODULE_FAILED")
    if text is not None and (not isinstance(text, str) or len(text) > MAX_TEXT_CHARS):
        return _result("FAILED", error="MODULE_FAILED")
    result = _result("SUCCEEDED")
    try:
        extracted = extract_entities(text or "")
    except ValueError:
        return _result("FAILED", error="MODULE_FAILED")
    result["entities"]["phones_masked"] = extracted.phones_masked
    result["entities"]["bank_accounts_masked"] = extracted.bank_accounts_masked
    # Explicitly supplied PreparedInput.urls is canonical; otherwise inspect text.
    candidates = candidates if candidates else extracted.urls
    if not candidates:
        if input_type == "url":
            return _result("FAILED", error="MODULE_FAILED")
        if input_type == "qr" and not extraction_complete:
            result.update(status="PARTIAL", error_code="QR_UNREADABLE")
        elif not extraction_complete:
            result.update(status="PARTIAL", error_code="EXTRACTION_FAILED")
        else:
            result.update(status="NOT_SUPPORTED")
        result["limitations_vi"].append("Không có URL đã trích xuất để kiểm tra.")
        return result
    failures = 0
    successes = 0
    seen = set()
    for raw in candidates:
        try:
            observed = analyze_url(raw)
        except URLValidationError:
            failures += 1
            continue
        successes += 1
        if observed["url"] not in result["entities"]["urls"]:
            result["entities"]["urls"].append(observed["url"])
        for signal in observed["signals"]:
            key = (signal["code"], signal["evidence"])
            if key not in seen:
                seen.add(key)
                result["signals"].append(signal)
    if failures:
        result.update(status="PARTIAL" if successes else "FAILED", error_code="MODULE_FAILED")
        result["limitations_vi"].append(
            "Có URL không hợp lệ hoặc scheme chưa hỗ trợ; không phân tích phần đó."
        )
    elif not extraction_complete:
        result.update(status="PARTIAL", error_code="EXTRACTION_FAILED")
        result["limitations_vi"].append(
            "Bước trích xuất chưa hoàn tất; kết quả chỉ áp dụng cho URL đã có."
        )
    else:
        result["coverage_complete"] = True
    if len(result["signals"]) > 64:
        # ModuleResult caps signals at 64 even though input accepts 100 URLs.
        # Keep bounded evidence and report the omitted findings explicitly.
        result["signals"] = result["signals"][:64]
        result.update(status="PARTIAL", coverage_complete=False)
        result["error_code"] = result["error_code"] or "MODULE_FAILED"
        result["limitations_vi"].append(
            "Vượt giới hạn 64 tín hiệu trả về; cần xem xét thêm các URL còn lại."
        )
    return result


async def analyze(input_data: "PreparedInput", context: "AnalysisContext") -> "ModuleResult":
    """Construct the real shared result through a trusted integration factory.

    Long wires context.module_result_factory = ModuleResult (or an adapter taking
    keyword fields). It must validate against his actual shared schema. This hook
    never accepts an HTTP/client-provided callable and never silently returns dict.
    """
    factory = _get(context, "module_result_factory")
    if not callable(factory):
        raise SharedSchemaUnavailable()
    return cast(ModuleResult, factory(**analyze_standalone(input_data)))
