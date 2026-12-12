"""Strict HTTP transport and case lifecycle for the shared analysis endpoint."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Literal, Self, cast
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as MultipartHTTPException

from app.database.models import AnalysisCase, ModuleExecution
from app.database.models import Signal as StoredSignal
from app.modules.phishing.qr import decode_qr
from app.modules.phishing.rules import validate_url
from app.schemas.analysis import ExtractionResult, ModuleName, PreparedInput
from app.services.context import AnalysisContext, AnalysisFailure
from app.services.media import validated_media
from app.services.phishing_pipeline import analyze_phishing, public_text
from app.services.preprocessing.files import FileLimits, FileValidationError, UploadLike
from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import extract_entities

router = APIRouter(prefix="/api/v1")


class TextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    input_type: Literal["text", "url", "job"]
    text: str | None = Field(default=None, max_length=10_000, repr=False)
    url: str | None = Field(default=None, max_length=2048, repr=False)
    module_hint: ModuleName | None = None
    source: Literal["web", "manual"] = "web"
    language: Literal["vi"] = "vi"

    @model_validator(mode="after")
    def validate_content(self) -> Self:
        if self.module_hint == "voice_scam":
            raise ValueError("unsupported hint")
        if self.input_type == "url":
            if self.url is None or not self.url.strip() or self.text is not None:
                raise ValueError("url required")
            if self.module_hint not in {None, "phishing"}:
                raise ValueError("conflicting hint")
            validate_url(self.url)
        elif self.text is None or not self.text.strip() or self.url is not None:
            raise ValueError("text required")
        return self


class MediaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    input_type: Literal["image", "qr"]
    text: str | None = Field(default=None, max_length=10_000, repr=False)
    module_hint: ModuleName | None = None
    source: Literal["web", "manual"] = "web"
    language: Literal["vi"] = "vi"

    @model_validator(mode="after")
    def validate_hint(self) -> Self:
        if self.module_hint == "voice_scam":
            raise ValueError("unsupported hint")
        return self


def _failure(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message_vi": message})


def _json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _context(request: Request) -> AnalysisContext:
    provider = request.app.state.provider
    return AnalysisContext(
        mask_text=mask_text,
        extract_entities=extract_entities,
        provider=provider,
        analysis_mode=getattr(provider, "analysis_mode", "RULES_ONLY"),
        external_ai_allowed=request.app.state.external_ai_allowed,
    )


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    """Liveness only: do not call DB, provider, model inference or threat services."""
    state = request.app.state
    return {
        "status": "ok",
        "service": "ShipCODE SENTINAL",
        "version": "0.1.0",
        "capabilities": {
            "phishing_rules": "available",
            "local_ml": "not_verified",
            "threat_intelligence": "configured" if state.threat_configured else "not_configured",
            "gemini": "configured" if state.provider is not None else "not_configured",
            "image_ocr": "enabled" if state.allow_external_media else "disabled",
            "qr": "local_optional",
            "audio": "not_supported",
            "persistence": "configured" if state.database_configured else "not_configured",
        },
        "limitations_vi": ["Liveness không chứng minh model, database hoặc API ngoài đã sẵn sàng."],
    }


async def _job_result(prepared: PreparedInput, context: AnalysisContext) -> dict[str, Any]:
    """Bind the existing content detector; never enable its standalone source fetcher."""
    from app.modules.job_scam.detector import analyze

    async with asyncio.timeout(min(35, context.budget.seconds_remaining())):
        result = await analyze(prepared, context)
    return result.model_dump()


async def _analyze(prepared: PreparedInput, context: AnalysisContext) -> dict[str, Any]:
    context.prepared_entities = context.extract_entities(prepared.text or "")
    result = await analyze_phishing(prepared, context)
    if prepared.input_type == "job" or prepared.module_hint == "job_scam":
        try:
            job = await _job_result(prepared, context)
        except Exception:
            job = {
                "status": "FAILED",
                "error_code": "MODULE_FAILED",
                "signals": [],
                "entities": {},
                "limitations_vi": ["Module tuyển dụng chưa hoàn tất."],
                "analysis_mode": "RULES_ONLY",
            }
        # A Job submission without URLs does not claim the Phishing module ran.
        if not prepared.urls and not context.prepared_entities.urls:
            result["modules_run"] = []
            result["module_statuses"] = []
            result.pop("phishing_details", None)
            result["limitations_vi"] = []
        result["modules_run"].append("job_scam")
        result["module_statuses"].append(
            {
                "module": "job_scam",
                "status": job["status"],
                "error_code": job["error_code"],
            }
        )
        result["signals"].extend(job["signals"])
        result["signals"] = result["signals"][:200]
        for signal in result["signals"]:
            signal["evidence"] = public_text(signal["evidence"], context)[:320]
            signal["message_vi"] = public_text(signal["message_vi"], context)[:240]
        for name in ("urls", "phones_masked", "bank_accounts_masked"):
            result["entities"][name] = list(
                dict.fromkeys(
                    [
                        *result["entities"][name],
                        *(public_text(v, context) for v in job["entities"].get(name, [])),
                    ]
                )
            )
        result["category"] = "MULTI" if len(result["modules_run"]) > 1 else "JOB_SCAM"
        if result["risk_level"] != "DANGEROUS" and job["signals"]:
            result["risk_level"] = "SUSPICIOUS"
        if job["analysis_mode"] == "REAL":
            result["analysis_mode"] = "REAL"
        elif job["analysis_mode"] == "MOCK":
            result["analysis_mode"] = "MOCK"
        partial = any(v["status"] != "SUCCEEDED" for v in result["module_statuses"])
        result["status"] = (
            "PARTIAL"
            if partial
            else ("NEED_REVIEW" if result["risk_level"] == "UNKNOWN" else "ANALYZED")
        )
        result["limitations_vi"].extend(public_text(v, context) for v in job["limitations_vi"])
        result["reasons_vi"] = [s["message_vi"] for s in result["signals"][:3]] or [
            "Chưa đủ bằng chứng để đánh giá nội dung tuyển dụng."
        ]
    elif not prepared.urls and not context.prepared_entities.urls and prepared.extraction_complete:
        result["modules_run"] = []
        result["module_statuses"] = [
            {
                "module": "scam_assistant",
                "status": "NOT_SUPPORTED",
                "error_code": None,
            }
        ]
        result["status"] = "NEED_REVIEW"
        result.pop("phishing_details", None)
        result["limitations_vi"].append("Scam Assistant chưa được nối vào HTTP trong đợt này.")
    return result


async def _persist(request: Request, prepared: PreparedInput, result: dict[str, Any]) -> None:
    repository = request.app.state.repository
    if repository is None and not request.app.state.database_configured:
        result["limitations_vi"].append("Chưa cấu hình lưu kết quả; không có lịch sử công khai.")
        return
    try:
        if repository is None:
            raise AnalysisFailure("PERSISTENCE_UNAVAILABLE")
        case_id = UUID(result["case_id"])
        case = AnalysisCase(
            id=case_id,
            input_type=prepared.input_type,
            status=result["status"],
            category=result["category"],
            risk_level=result["risk_level"],
            risk_score=None,
            analysis_mode=result["analysis_mode"],
            entities_masked=result["entities"],
        )
        signals = [
            StoredSignal(
                case_id=case_id,
                module=s["module"],
                code=s["code"],
                severity=s["severity"],
                hard=s["hard"],
                source=s["source"],
                confidence=s["confidence"],
                message_vi=s["message_vi"],
                evidence_masked=s["evidence"],
                contributors=s["contributors"],
            )
            for s in result["signals"]
        ]
        executions = [
            ModuleExecution(
                case_id=case_id,
                module=s["module"],
                status=s["status"],
                safe_error_code=s["error_code"],
            )
            for s in result["module_statuses"]
        ]
        async with asyncio.timeout(8):
            await repository.save_analysis(case, signals, executions)
    except Exception:
        result["status"] = "PARTIAL"
        result["limitations_vi"].append("PERSISTENCE_UNAVAILABLE: chưa thể lưu kết quả phân tích.")


async def _finish(
    request: Request,
    prepared: PreparedInput,
    context: AnalysisContext,
    extraction: ExtractionResult | None = None,
) -> dict[str, Any]:
    result = await _analyze(prepared, context)
    if extraction is not None:
        result["limitations_vi"].extend(extraction.limitations_vi)
        if extraction.analysis_mode == "REAL":
            result["analysis_mode"] = "REAL"
        if not extraction.complete:
            result["status"] = "PARTIAL"
            for status in result["module_statuses"]:
                status.update(status="PARTIAL", error_code=extraction.error_code)
    result["limitations_vi"] = list(dict.fromkeys(result["limitations_vi"]))
    await _persist(request, prepared, result)
    return result


async def _media(request: Request, context: AnalysisContext) -> dict[str, Any]:
    try:
        async with request.form(max_files=1, max_fields=6, max_part_size=42_000) as form:
            pairs = list(form.multi_items())
            if len({k for k, _ in pairs}) != len(pairs):
                raise ValueError("duplicate form fields")
            values = dict(pairs)
            if values.get("input_type") in {"audio", "voice", "video"}:
                raise _failure(415, "UNSUPPORTED_MODALITY", "Audio/Voice/video hiện chưa hỗ trợ.")
            upload = values.pop("file", None)
            if not isinstance(upload, UploadFile) or any(
                not isinstance(v, str) for v in values.values()
            ):
                raise ValueError("one file required")
            fields = MediaRequest.model_validate(values)
            # UploadFile exposes read-only MIME; the helper only reads it.
            async with validated_media(
                cast(UploadLike, upload),
                fields.input_type,
                context,
                FileLimits(),
            ) as file:
                extraction = await decode_qr(file, context)
                if not extraction.complete and fields.input_type == "image":
                    provider = context.provider
                    if request.app.state.allow_external_media and provider is not None:
                        # External media permission is server-controlled and default-off.
                        try:
                            async with asyncio.timeout(min(30, context.budget.seconds_remaining())):
                                extractor = getattr(provider, "extract_image_text", None)
                                if not callable(extractor):
                                    raise AnalysisFailure("EXTRACTION_FAILED")
                                extraction = ExtractionResult.model_validate(
                                    await extractor(file, context)
                                )
                        except Exception:
                            extraction = ExtractionResult(
                                complete=False,
                                analysis_mode="RULES_ONLY",
                                error_code="EXTRACTION_FAILED",
                                limitations_vi=["OCR chưa khả dụng; không tạo nội dung thay thế."],
                            )
                    else:
                        extraction = ExtractionResult(
                            complete=False,
                            analysis_mode="RULES_ONLY",
                            error_code="EXTRACTION_FAILED",
                            limitations_vi=["OCR ngoài đang tắt; ảnh chỉ được thử giải QR local."],
                        )
                content = "\n".join(v for v in (extraction.text, fields.text) if v)
                if len(content) > 10_000:
                    raise ValueError("extracted text too long")
                entities = extract_entities(content)
                prepared = PreparedInput(
                    input_type=fields.input_type,
                    text=content or None,
                    urls=entities.urls,
                    file_id=file.file_id,
                    extraction_source="qr" if extraction.analysis_mode == "RULES_ONLY" else "ocr",
                    extraction_complete=extraction.complete,
                    module_hint=fields.module_hint,
                    source=fields.source,
                    language=fields.language,
                )
                return await _finish(request, prepared, context, extraction)
    except HTTPException:
        raise
    except MultipartHTTPException:
        raise _failure(422, "INVALID_INPUT", "Cấu trúc multipart không hợp lệ.") from None
    except FileValidationError as exc:
        raise _failure(exc.http_status, exc.code, exc.message_vi) from None
    except (ValidationError, ValueError):
        raise _failure(422, "INVALID_INPUT", "Dữ liệu hoặc trường tải lên không hợp lệ.") from None


@router.post("/analyze")
async def analyze(request: Request) -> dict[str, Any]:
    semaphore = request.app.state.analysis_slots
    try:
        async with asyncio.timeout(1):
            await semaphore.acquire()
    except TimeoutError:
        raise _failure(429, "RATE_LIMITED", "Hệ thống đang bận, vui lòng thử lại sau.") from None
    try:
        async with asyncio.timeout(60):
            context = _context(request)
            content_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
            if content_type == "multipart/form-data":
                return await _media(request, context)
            if content_type != "application/json":
                raise _failure(415, "UNSUPPORTED_MEDIA_TYPE", "Chỉ nhận JSON hoặc multipart.")
            try:
                raw = json.loads(await request.body(), object_pairs_hook=_json_object)
                if (
                    isinstance(raw, dict)
                    and isinstance(raw.get("input_type"), str)
                    and raw["input_type"] in {"audio", "voice", "video"}
                ):
                    raise _failure(
                        415, "UNSUPPORTED_MODALITY", "Audio/Voice/video hiện chưa hỗ trợ."
                    )
                fields = TextRequest.model_validate(raw)
                text = fields.url if fields.input_type == "url" else fields.text
                entities = extract_entities(text or "")
                prepared = PreparedInput(
                    input_type=fields.input_type,
                    text=text,
                    urls=[fields.url] if fields.url is not None else entities.urls,
                    extraction_source="url" if fields.input_type == "url" else "user_text",
                    extraction_complete=True,
                    module_hint=fields.module_hint,
                    source=fields.source,
                    language=fields.language,
                )
            except (ValidationError, ValueError, UnicodeDecodeError):
                raise _failure(422, "INVALID_INPUT", "Nội dung đầu vào không hợp lệ.") from None
            return await _finish(request, prepared, context)
    except HTTPException:
        raise
    except TimeoutError:
        raise _failure(504, "ANALYSIS_TIMEOUT", "Phân tích quá thời gian, hãy thử lại.") from None
    except Exception:
        raise _failure(
            503, "ANALYSIS_UNAVAILABLE", "Tạm thời chưa thể phân tích nội dung."
        ) from None
    finally:
        semaphore.release()
