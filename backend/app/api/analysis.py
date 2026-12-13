"""Strict HTTP transport and case lifecycle for the shared analysis endpoint."""

from __future__ import annotations

import asyncio
import json
import re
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
from app.schemas.http import AnalysisRequest, AnalysisResponse
from app.services.context import AnalysisContext, AnalysisFailure
from app.services.media import validated_media
from app.services.phishing_pipeline import analyze_phishing, public_text
from app.services.preprocessing.files import FileLimits, FileValidationError, UploadLike
from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import extract_entities, extract_entities_bounded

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
        if self.input_type == "url" or (self.input_type == "job" and self.url is not None):
            if self.url is None or not self.url.strip() or self.text is not None:
                raise ValueError("url required")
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


_REASSURING = re.compile(
    r"(?i)chưa thấy|chưa có đủ dữ liệu|không phát hiện|– thấp|chưa phát hiện", re.UNICODE
)


def _context(request: Request) -> AnalysisContext:
    provider = request.app.state.provider
    ai_defense = getattr(request.app.state, "ai_defense", None)
    return AnalysisContext(
        mask_text=mask_text,
        extract_entities=extract_entities,
        # AI Defense gateway (TK): same budget/tasks; policy events per AI call.
        provider=ai_defense.guard(provider, request) if ai_defense is not None else provider,
        analysis_mode=getattr(provider, "analysis_mode", "REAL" if provider else "RULES_ONLY"),
        external_ai_allowed=request.app.state.external_ai_allowed,
        reviewed_hard_rules=frozenset(
            {"SA_OTP_REQUEST", "SA_PASSWORD_REQUEST", "SA_ADVANCE_FEE_REWARD"}
        ),
    )


def _egress(request: Request, result: dict[str, Any]) -> dict[str, Any]:
    """AI Defense (TK): last check before web, app, extension and Telegram get a result."""
    ai_defense = getattr(request.app.state, "ai_defense", None)
    return ai_defense.egress(request, result) if ai_defense is not None else result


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
            "audio": "optional_local_unvalidated",
            "persistence": "configured" if state.database_configured else "not_configured",
        },
        "limitations_vi": ["Liveness không chứng minh model, database hoặc API ngoài đã sẵn sàng."],
    }


async def _analyze(prepared: PreparedInput, context: AnalysisContext) -> dict[str, Any]:
    """Route once after extraction, retaining the team's catalog and hard-rule floor."""
    from app.modules.scam_assistant.integration import analyze_shared
    from app.services.analysis import job_result, response_for

    try:
        context.prepared_entities = context.extract_entities(prepared.text or "")
    except ValueError:
        if prepared.input_type not in {"image", "qr"}:
            raise
        context.prepared_entities, _ = extract_entities_bounded(prepared.text or "")
        prepared.extraction_complete = False
    has_urls = bool(prepared.urls or context.prepared_entities.urls)
    job_route = prepared.input_type == "job" or prepared.module_hint == "job_scam"
    assistant_route = prepared.input_type == "text" or (
        prepared.input_type in {"image", "qr"}
        and not (prepared.extraction_source == "qr" and has_urls)
    )
    results: list[dict[str, Any]] = []
    if assistant_route:
        assistant = await analyze_shared(prepared, context)
        results.append(response_for(assistant, context, phishing_checked=has_urls).model_dump())
    if job_route:
        # Full run, then a rules-only rerun on any AI/timeout failure (services.analysis).
        job = await job_result(prepared, context, phishing_checked=has_urls)
        job["category"] = "JOB_SCAM"
        results.append(job)
    if has_urls or prepared.input_type == "url":
        results.append(await analyze_phishing(prepared, context))
    if not results:
        # An unreadable QR still reports the extraction gap, never a safe verdict.
        results.append(await analyze_phishing(prepared, context))

    # Prefer the Job/Assistant guidance while preserving every detector's risk floor.
    preferred = next((r for r in results if "job_scam" in r["modules_run"]), results[0])
    result = preferred.copy()
    order = {"SAFE": 0, "UNKNOWN": 1, "SUSPICIOUS": 2, "DANGEROUS": 3}
    result["risk_level"] = max((r["risk_level"] for r in results), key=order.__getitem__)
    # Detectors that raised the verdict above the preferred one must lead the explanation;
    # otherwise a DANGEROUS badge sits next to "no warning signs" text.
    escalated = sorted(
        (r for r in results if order[r["risk_level"]] > order[preferred["risk_level"]]),
        key=lambda r: order[r["risk_level"]],
        reverse=True,
    )
    result["modules_run"] = list(dict.fromkeys(m for r in results for m in r["modules_run"]))
    result["module_statuses"] = [s for r in results for s in r["module_statuses"]]
    signals = [s for r in results for s in r["signals"]]
    signals.sort(key=lambda s: (s["hard"], s["severity"] == "critical"), reverse=True)
    result["signals"] = signals[:200]
    for signal in result["signals"]:
        signal["evidence"] = public_text(signal["evidence"], context)[:320]
        signal["message_vi"] = public_text(signal["message_vi"], context)[:240]
    result["entities"] = {
        name: list(
            dict.fromkeys(public_text(v, context) for r in results for v in r["entities"][name])
        )
        for name in ("urls", "phones_masked", "bank_accounts_masked")
    }
    result["entities"]["urls"] = result["entities"]["urls"][:10]
    result["limitations_vi"] = list(dict.fromkeys(v for r in results for v in r["limitations_vi"]))
    if len(result["modules_run"]) > 1:
        result["category"] = "MULTI"
    modes = [r["analysis_mode"] for r in results]
    result["analysis_mode"] = (
        "MOCK" if "MOCK" in modes else "REAL" if "REAL" in modes else "RULES_ONLY"
    )
    if (
        result["risk_level"] == "UNKNOWN"
        and not result["signals"]
        and all(r["status"] == "NEED_REVIEW" for r in results)
    ):
        result["status"] = "NEED_REVIEW"
    elif any(r["status"] in {"PARTIAL", "ERROR"} for r in results) or any(
        s["status"] != "SUCCEEDED" for s in result["module_statuses"]
    ):
        result["status"] = "PARTIAL"
    elif result["risk_level"] == "UNKNOWN":
        result["status"] = "NEED_REVIEW"
    else:
        result["status"] = "ANALYZED"
    if result["risk_level"] == "SAFE" and result["status"] != "ANALYZED":
        result["risk_level"] = "UNKNOWN"
    for item in results:
        if item.get("phishing_details") is not None:
            result["phishing_details"] = item["phishing_details"]
            break
    if escalated:
        lead = {m for r in escalated for m in r["modules_run"]}
        result["reasons_vi"] = list(
            dict.fromkeys(
                [
                    *(s["message_vi"] for s in result["signals"] if s["module"] in lead),
                    *(public_text(v, context) for r in escalated for v in r["reasons_vi"]),
                    *(s["message_vi"] for s in result["signals"]),
                    # Keep the lower detector's concrete concerns, never its reassurance.
                    *(v for v in preferred["reasons_vi"] if not _REASSURING.search(v)),
                ]
            )
        )[:3]
        advice = [v for r in escalated for v in r["recommendations_vi"]]
        result["recommendations_vi"] = list(
            dict.fromkeys(advice or preferred["recommendations_vi"])
        )[:3]
    else:
        result["reasons_vi"] = list(
            dict.fromkeys([*result["reasons_vi"], *(s["message_vi"] for s in result["signals"])])
        )[:3]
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
        if result["risk_level"] == "SAFE":
            result["risk_level"] = "UNKNOWN"
        result["status"] = "PARTIAL"
        result["limitations_vi"].append("PERSISTENCE_UNAVAILABLE: chưa thể lưu kết quả phân tích.")


async def _finish(
    request: Request,
    prepared: PreparedInput,
    context: AnalysisContext,
    extraction: ExtractionResult | None = None,
    *,
    posting_note: str | None = None,
    image_ocr: bool = False,
    posting_method: Literal["HTML", "JSONLD", "GEMINI", "UNREADABLE"] | None = None,
) -> dict[str, Any]:
    result = await _analyze(prepared, context)
    if image_ocr and extraction:
        # Retain the OCR overflow guard without guessing brand/logo authenticity.
        _, urls_complete = extract_entities_bounded(extraction.text or "")
        if not urls_complete:
            result["status"] = "PARTIAL"
            if result["risk_level"] == "SAFE":
                result["risk_level"] = "UNKNOWN"
            result["limitations_vi"].append(
                "Ảnh có quá nhiều URL; chỉ giữ 100 URL đầu, chưa đối chiếu hết."
            )
    if "scam_assistant" in result.get("modules_run", ()):
        from app.modules.scam_assistant.receipt import assess_receipt

        receipt = assess_receipt(
            prepared.text or "", extraction_complete=prepared.extraction_complete
        )
        if receipt is not None:
            result["receipt_assessment"] = receipt.model_dump()
            if result["risk_level"] == "SAFE":
                result["risk_level"] = "UNKNOWN"
                result["status"] = "NEED_REVIEW"
            if not result["signals"]:
                document = (
                    "biên lai chuyển tiền"
                    if receipt.document_type == "transfer_receipt"
                    else "hóa đơn"
                )
                result["reasons_vi"] = [
                    f"Đã đọc được nội dung {document}; chưa xác minh tính xác thực."
                ]
            result["recommendations_vi"] = [
                "Tự mở ứng dụng ngân hàng để kiểm tra tiền vào; "
                "với hóa đơn, đối chiếu đơn vị phát hành qua kênh chính thức.",
                *result["recommendations_vi"],
            ][:3]
            result["limitations_vi"].append(
                "Chỉ nhận diện nội dung chứng từ; chưa xác minh tiền đã vào, "
                "hóa đơn hợp lệ hoặc ảnh có bị chỉnh sửa."
            )
    if extraction is not None:
        result["limitations_vi"].extend(extraction.limitations_vi)
        if extraction.analysis_mode == "MOCK":
            result["analysis_mode"] = "MOCK"
        elif extraction.analysis_mode == "REAL" and result["analysis_mode"] != "MOCK":
            result["analysis_mode"] = "REAL"
        if not extraction.complete:
            result["status"] = "PARTIAL" if prepared.text or result["signals"] else "NEED_REVIEW"
            if result["risk_level"] == "SAFE":
                result["risk_level"] = "UNKNOWN"
            for status in result["module_statuses"]:
                if status["status"] == "SUCCEEDED":
                    status["status"] = "PARTIAL"
                if extraction.error_code is not None and status["error_code"] in {
                    None,
                    "EXTRACTION_FAILED",
                }:
                    status["error_code"] = extraction.error_code
            if prepared.input_type == "image":
                if extraction.text and extraction.text.strip():
                    reason = "Chỉ đọc được một phần chữ trong ảnh; kết quả có thể thiếu cảnh báo."
                    advice = (
                        "Chụp rõ toàn bộ ảnh hoặc nhập thêm phần chữ còn thiếu rồi kiểm tra lại."
                    )
                elif (
                    request.app.state.external_ai_allowed
                    and not request.app.state.allow_external_media
                ):
                    reason = "Chưa đọc được chữ trong ảnh vì dịch vụ đọc ảnh đang tắt."
                    advice = (
                        "Nhập nội dung trong ảnh hoặc nhờ người vận hành bật dịch vụ đọc ảnh "
                        "rồi thử lại."
                    )
                elif extraction.error_code == "PROVIDER_UNAVAILABLE":
                    reason = "Chưa đọc được chữ trong ảnh vì dịch vụ đọc ảnh chưa sẵn sàng."
                    advice = "Thử lại sau hoặc nhập nội dung trong ảnh để kiểm tra bằng chữ."
                elif extraction.error_code in {"PROVIDER_TIMEOUT", "BUDGET_EXCEEDED"}:
                    reason = (
                        "Đọc ảnh quá thời gian hoặc hết lượt xử lý; ảnh chưa được phân tích đầy đủ."
                    )
                    advice = "Thử lại hoặc nhập nội dung trong ảnh để kiểm tra bằng chữ."
                else:
                    reason = "Chưa đọc được nội dung đủ rõ từ ảnh."
                    advice = (
                        "Chụp ảnh rõ hơn, đủ khung hoặc nhập nội dung trong ảnh rồi kiểm tra lại."
                    )
                result["reasons_vi"] = (
                    [*result["reasons_vi"][:2], reason] if result["signals"] else [reason]
                )[:3]
                result["recommendations_vi"] = [advice, *result["recommendations_vi"]][:3]
            elif prepared.input_type == "qr" and not (prepared.text or "").strip():
                # Say what actually happened instead of a generic "not enough data".
                result["reasons_vi"] = ["Không đọc được mã QR trong ảnh."]
                result["recommendations_vi"] = [
                    "Chụp lại rõ, đủ khung mã QR hoặc dán trực tiếp liên kết để kiểm tra.",
                    *result["recommendations_vi"],
                ][:3]
    if posting_note and extraction:
        reasons = result["reasons_vi"]
        if (
            extraction.text
            or result["signals"]
            or any("kênh tuyển dụng chính thức đã đối chiếu" in r for r in reasons)
        ):
            result["reasons_vi"] = [*reasons[:2], posting_note]
        else:
            result["reasons_vi"] = [
                posting_note,
                "Dán nội dung hoặc chụp màn hình rõ chữ để kiểm tra lại.",
            ]
        if not extraction.text:
            result["recommendations_vi"] = [
                *result["recommendations_vi"][:2],
                "Dán nội dung hoặc chụp màn hình rõ chữ để kiểm tra lại.",
            ]
            if result["risk_level"] == "UNKNOWN":
                result["status"] = "NEED_REVIEW"
    if isinstance(result.get("job_details"), dict):
        result["job_details"]["read_method"] = posting_method or (
            "IMAGE" if prepared.input_type == "image" else "CONTENT"
        )
        if posting_note:
            result["job_details"]["read_note_vi"] = public_text(posting_note, context)
    for field in ("reasons_vi", "recommendations_vi", "limitations_vi"):
        result[field] = list(dict.fromkeys(public_text(v, context) for v in result[field]))
    await _persist(request, prepared, result)
    validated = AnalysisResponse.model_validate(result)
    ai_defense = getattr(getattr(getattr(request, "app", None), "state", None), "ai_defense", None)
    if ai_defense is not None:  # Immutable masked snapshot for agent proposals (TK).
        ai_defense.observe(request, validated.model_dump())
    return validated.model_dump(
        exclude={"phishing_details"} if validated.phishing_details is None else set()
    )


async def _job_posting_link(
    request: Request, fields: TextRequest, context: AnalysisContext, url: str
) -> dict[str, Any]:
    from app.modules.job_scam.posting_page import (
        GEMINI_FALLBACK_ERRORS,
        is_job_text,
        public_fallback_url,
        read_posting,
    )
    from app.modules.job_scam.sources import SourceFailure

    method: Literal["HTML", "JSONLD", "GEMINI", "UNREADABLE"] = "UNREADABLE"
    try:
        page = await read_posting(url, context.budget.seconds_remaining())
        extracted = page.text
        method = "JSONLD" if page.structured else "HTML"
        note = (
            f"Đã đọc dữ liệu tuyển dụng có cấu trúc từ {page.host}."
            if page.structured
            else f"Đã đọc nội dung bài đăng công khai từ {page.host}."
        )
        if page.truncated:
            note += " Chỉ kiểm tra 10.000 ký tự đầu."
    except SourceFailure as exc:
        extracted = None
        note = {
            "SOURCE_RESTRICTED": "Trang mạng xã hội này cần dán nội dung hoặc ảnh chụp bài đăng.",
            "SOURCE_ACCESS_DENIED": "Trang đăng tin từ chối tải nội dung tự động. "
            "Hãy dán phần mô tả hoặc tải ảnh chụp bài đăng.",
        }.get(
            str(exc),
            "Chưa đọc được nội dung tuyển dụng từ link này. Hãy dán nội dung hoặc ảnh chụp.",
        )
        reader = getattr(context.provider, "read_job_posting", None)
        if (
            fields.url is not None
            and str(exc) in GEMINI_FALLBACK_ERRORS
            and context.analysis_mode == "REAL"
            and context.external_ai_allowed
            and callable(reader)
        ):
            try:
                safe_url = await public_fallback_url(url)
                candidate = await reader(safe_url, context)
                if not isinstance(candidate, str) or not is_job_text(candidate):
                    raise AnalysisFailure("EXTRACTION_FAILED")
                extracted = candidate[:10_000]
                method = "GEMINI"
                note = (
                    "Gemini đã truy xuất đúng URL. Đối chiếu đoạn trích với bài gốc trước khi dùng."
                )
            except SourceFailure:
                pass  # URL contains a query, is not a public posting link or failed DNS checks.
            except AnalysisFailure as failure:
                note = (
                    "Gemini chưa sẵn sàng hoặc hết hạn mức. Hãy dán nội dung hoặc ảnh chụp."
                    if failure.code in {"PROVIDER_UNAVAILABLE", "BUDGET_EXCEEDED"}
                    else "Gemini chưa đọc được bài. Hãy dán nội dung hoặc ảnh chụp."
                )
    context.analysis_mode = "RULES_ONLY"
    context.provider = None  # No second AI call for content analysis or URL explanation.
    return await _finish(
        request,
        PreparedInput(
            input_type="job",
            text=extracted or url,  # Keep existing official-channel checks when extraction fails.
            urls=[url] if len(url) <= 2048 else [],
            extraction_source="url",
            extraction_complete=False,
            module_hint="job_scam",
            source=fields.source,
            language=fields.language,
        ),
        context,
        ExtractionResult(
            text=extracted,
            complete=False,  # Extracted HTML does not verify all content or the sender.
            analysis_mode="REAL" if method == "GEMINI" else "RULES_ONLY",
            error_code=None if extracted else "EXTRACTION_FAILED",
            limitations_vi=[note],
        ),
        posting_note=note,
        posting_method=method,
    )


async def _media(request: Request, context: AnalysisContext) -> dict[str, Any]:
    try:
        async with request.form(max_files=1, max_fields=6, max_part_size=42_000) as form:
            pairs = list(form.multi_items())
            if len({k for k, _ in pairs}) != len(pairs):
                raise ValueError("duplicate form fields")
            values = dict(pairs)
            if values.get("input_type") in {"voice", "video"}:
                raise _failure(415, "UNSUPPORTED_MODALITY", "Audio/Voice/video hiện chưa hỗ trợ.")
            upload = values.pop("file", None)
            if not isinstance(upload, UploadFile) or any(
                not isinstance(v, str) for v in values.values()
            ):
                raise ValueError("one file required")
            if values.get("input_type") == "audio":
                from app.services.analysis import analyze_voice_request

                audio_fields = AnalysisRequest.model_validate(values)
                if audio_fields.module_hint not in {None, "voice_scam"}:
                    raise _failure(415, "UNSUPPORTED_MODALITY", "Gợi ý module không phù hợp audio.")
                context.external_ai_allowed = (
                    context.external_ai_allowed
                    and request.app.state.allow_external_media
                    and audio_fields.audio_processing == "external_ai"
                )
                semaphore = request.app.state.voice_slots
                if semaphore.locked():
                    raise _failure(429, "RATE_LIMITED", "Đang xử lý bản ghi khác, vui lòng chờ.")
                async with semaphore:
                    result = await analyze_voice_request(
                        audio_fields, context, cast(UploadLike, upload)
                    )
                result.limitations_vi.append(
                    "Voice thử nghiệm chưa lưu kết quả; liên kết trong lời nói chưa qua Phishing."
                )
                return result.model_dump(exclude={"phishing_details"})
            fields = MediaRequest.model_validate(values)
            # UploadFile exposes read-only MIME; the helper only reads it.
            async with validated_media(
                cast(UploadLike, upload),
                fields.input_type,
                context,
                FileLimits(),
            ) as file:
                extraction = await decode_qr(file, context)
                decoded_qr = extraction.complete
                if not extraction.complete and fields.input_type == "image":
                    provider = context.provider
                    if request.app.state.allow_external_media and provider is not None:
                        # External media permission is server-controlled and default-off.
                        try:
                            async with asyncio.timeout(min(30, context.budget.seconds_remaining())):
                                from app.modules.scam_assistant.integration import module_context
                                from app.services.preprocessing.image import extract_image_text

                                extraction = ExtractionResult.model_validate(
                                    await extract_image_text(file, module_context(context))
                                )
                        except TimeoutError:
                            extraction = ExtractionResult(
                                complete=False,
                                analysis_mode=context.analysis_mode,
                                error_code="PROVIDER_TIMEOUT",
                                limitations_vi=[
                                    "Đọc ảnh quá thời gian; chưa có nội dung thay thế."
                                ],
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
                            error_code="PROVIDER_UNAVAILABLE",
                            limitations_vi=[
                                "OCR ngoài chưa khả dụng; ảnh chỉ được thử giải QR local."
                            ],
                        )
                content = extraction.text or ""
                extra_limits = []
                if fields.text and fields.text.strip():
                    content = (
                        "NỘI DUNG NGƯỜI DÙNG NHẬP KÈM ẢNH:\n"
                        + fields.text.strip()
                        + "\nCHỮ ĐỌC TỪ ẢNH:\n"
                        + (content or "[Chưa đọc được]")
                    )
                    extra_limits.append(
                        "Đã xét cả lời nhập kèm và chữ đọc từ ảnh; "
                        "lời nhập không xác minh nội dung ảnh."
                    )
                if len(content) > 10_000:
                    content = content[:10_000]
                    extraction.complete = False
                    extra_limits.append("Tổng nội dung vượt giới hạn; chỉ xét phần đầu.")
                extraction.limitations_vi.extend(extra_limits)
                entities, urls_complete = extract_entities_bounded(content)
                if not urls_complete:
                    extraction.complete = False
                    extraction.limitations_vi.append(
                        "Ảnh có quá nhiều URL; chỉ giữ 100 URL đầu, chưa phân tích hết."
                    )
                prepared = PreparedInput(
                    input_type=fields.input_type,
                    text=content or None,
                    urls=entities.urls,
                    file_id=file.file_id,
                    extraction_source=(
                        "user_text"
                        if fields.text and fields.text.strip()
                        else "qr"
                        if decoded_qr
                        else "ocr"
                    ),
                    extraction_complete=extraction.complete,
                    module_hint=fields.module_hint,
                    source=fields.source,
                    language=fields.language,
                )
                return await _finish(
                    request,
                    prepared,
                    context,
                    extraction,
                    image_ocr=fields.input_type == "image" and not decoded_qr,
                )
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
                return _egress(request, await _media(request, context))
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
                if fields.input_type == "job" and fields.module_hint not in {None, "job_scam"}:
                    raise _failure(
                        415, "UNSUPPORTED_MODALITY", "Gợi ý module không phù hợp tuyển dụng."
                    )
                if fields.input_type == "url" and fields.module_hint not in {None, "phishing"}:
                    raise _failure(415, "UNSUPPORTED_MODALITY", "Gợi ý module không phù hợp URL.")
                text = fields.url if fields.url is not None else fields.text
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
            except (ValidationError, ValueError, UnicodeDecodeError, RecursionError):
                raise _failure(422, "INVALID_INPUT", "Nội dung đầu vào không hợp lệ.") from None
            if (
                fields.input_type == "job"
                and text
                and re.fullmatch(r"https?://\S+", text.strip(), re.I)
            ):
                return _egress(
                    request, await _job_posting_link(request, fields, context, text.strip())
                )
            return _egress(request, await _finish(request, prepared, context))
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
