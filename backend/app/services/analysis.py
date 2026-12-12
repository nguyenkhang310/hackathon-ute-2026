"""Scam Assistant/Job response adapters, reused by the canonical HTTP orchestration.

The HTTP lifecycle in api.analysis adds Phishing and persistence after extraction.
Standalone adapter callers can still use analyze_request without those stages.
"""

from typing import Literal, cast

from app.modules.job_scam.domain import JobReport, JobSubmission
from app.modules.job_scam.service import JobScamModule
from app.modules.scam_assistant.contracts import ModuleResult as AssistantResult
from app.modules.scam_assistant.guidance import build_guidance
from app.modules.scam_assistant.integration import analyze_shared, module_context
from app.schemas.analysis import ErrorCode, ModuleResult, PreparedInput
from app.schemas.http import AnalysisRequest, AnalysisResponse, ModuleExecution
from app.services.context import AnalysisContext
from app.services.media import validated_media
from app.services.preprocessing.files import FileLimits, UploadLike
from app.services.preprocessing.image import extract_image_text


def response_for(
    result: ModuleResult, context: AnalysisContext, *, phishing_checked: bool = False
) -> AnalysisResponse:
    # A URL needs Phishing routing, not just Scam Assistant. Never SAFE while absent.
    missing_route = bool(result.entities.urls) and not phishing_checked
    complete = result.coverage_complete and not missing_route
    hard = any(signal.hard for signal in result.signals)
    risk: Literal["DANGEROUS", "SUSPICIOUS", "SAFE", "UNKNOWN"] = (
        "DANGEROUS"
        if hard
        else "SUSPICIOUS"
        if result.signals
        else ("SAFE" if complete and result.analysis_mode == "REAL" else "UNKNOWN")
    )
    guidance = build_guidance(cast(AssistantResult, result.model_dump()))
    limits = list(result.limitations_vi)
    if missing_route:
        limits.append(
            "Có liên kết nhưng chưa kết nối module Phishing; chưa kiểm tra độ tin cậy của liên kết."
        )
    limits.append("Chỉ đánh giá nội dung; chưa xác minh người gửi hoặc giao dịch.")
    return AnalysisResponse(
        case_id=context.request_id,
        status="ANALYZED" if complete else "PARTIAL" if result.signals else "NEED_REVIEW",
        category="GENERIC_SCAM" if result.signals else "UNKNOWN",
        risk_level=risk,
        analysis_mode=result.analysis_mode,
        signals=result.signals,
        reasons_vi=guidance["reasons_vi"],
        recommendations_vi=guidance["recommendations_vi"],
        entities=result.entities,
        modules_run=["scam_assistant"],
        module_statuses=[
            ModuleExecution(
                module=result.module, status=result.status, error_code=result.error_code
            )
        ],
        limitations_vi=limits,
    )


def job_response(
    report: JobReport, context: AnalysisContext, *, phishing_checked: bool = False
) -> AnalysisResponse:
    """Map Long's standalone JobReport onto the shared HTTP contract (Job Scam only, no fusion).

    Added by TK on 12/12 at the user's request so the web Job tab can run; Long/NK own the
    final orchestration. Live official-source fetching stays off here (catalog checks only).
    """
    result = report.module_result
    missing_route = bool(result.entities.urls) and not phishing_checked
    complete = result.coverage_complete and not missing_route
    risk = report.risk_level
    if risk == "SAFE" and not (complete and result.analysis_mode == "REAL" and not result.signals):
        risk = "UNKNOWN"  # Same floor as Scam Assistant: never SAFE on partial coverage.
    limits = list(result.limitations_vi)
    if missing_route:
        limits.append(
            "Có liên kết nhưng chưa kết nối module Phishing; chưa kiểm tra độ tin cậy của liên kết."
        )
    limits.append(
        "Đối chiếu doanh nghiệp chỉ dùng danh mục nguồn có sẵn, chưa đọc trang trực tiếp."
    )
    reasons = list(report.reasons_vi)
    company = report.facts.company_name
    if company and report.company_check.status == "CORROBORATED" and report.facts.application_urls:
        # Surface the positive channel check; it does not prove the posting itself is real.
        reasons = [
            f"Liên kết thuộc kênh tuyển dụng chính thức đã đối chiếu của {company}; "
            "chưa xác minh nội dung tin và người gửi.",
            *[r for r in reasons if r != "Chưa đủ dữ liệu để kết luận."],
        ]
    elif company and report.company_check.status == "MISMATCH":
        reasons = [
            f"Tin nhắc tới {company} nhưng liên kết/email không thuộc kênh chính thức "
            "đã đối chiếu.",
            *reasons,
        ]
    return AnalysisResponse(
        case_id=context.request_id,
        status="ANALYZED" if complete else "PARTIAL" if result.signals else "NEED_REVIEW",
        category="JOB_SCAM" if result.signals else "UNKNOWN",
        risk_level=risk,
        analysis_mode=result.analysis_mode,
        signals=result.signals,
        reasons_vi=list(dict.fromkeys(reasons))[:3],
        recommendations_vi=report.recommendations_vi,
        entities=result.entities,
        modules_run=["job_scam"],
        module_statuses=[
            ModuleExecution(
                module=result.module, status=result.status, error_code=result.error_code
            )
        ],
        limitations_vi=list(dict.fromkeys(limits))[:20],
    )


async def analyze_job_text(
    text: str, context: AnalysisContext, prepared: PreparedInput | None = None
) -> AnalysisResponse:
    report = await JobScamModule().assess(
        JobSubmission(text=text), context=context, prepared=prepared
    )
    return job_response(report, context)


async def analyze_request(
    data: AnalysisRequest,
    context: AnalysisContext,
    upload: UploadLike | None = None,
) -> AnalysisResponse:
    if data.input_type == "job" and data.text:
        return await analyze_job_text(data.text, context)
    if data.input_type == "image" and upload is not None and data.module_hint == "job_scam":
        async with validated_media(upload, "image", context, FileLimits()) as file:
            extracted = await extract_image_text(file, module_context(context))
        text = extracted["text"]
        if data.text and data.text.strip():
            text = (
                "NỘI DUNG NGƯỜI DÙNG NHẬP KÈM ẢNH:\n"
                + data.text.strip()
                + "\nCHỮ ĐỌC TỪ ẢNH:\n"
                + (text or "[Chưa đọc được]")
            )
        if not text or not text.strip():
            text = "[Chưa đọc được chữ trong ảnh]"
        text = text[:10_000]
        prepared = PreparedInput(
            input_type="image",
            text=text,
            extraction_source="ocr",
            extraction_complete=bool(extracted["complete"]) and len(text) < 10_000,
            source=data.source,
        )
        response = await analyze_job_text(text, context, prepared)
        response.limitations_vi = list(
            dict.fromkeys(
                [
                    *response.limitations_vi,
                    *extracted["limitations_vi"],
                    "Ảnh có thể bị đọc sai; đối chiếu bằng chứng với ảnh gốc.",
                ]
            )
        )[:20]
        return response
    if data.input_type == "image" and upload is not None:
        async with validated_media(upload, "image", context, FileLimits()) as file:
            extracted = await extract_image_text(file, module_context(context))
            # Preserve typed context with explicit provenance. Even when context
            # exists, unreadable/cropped OCR keeps the whole image case incomplete.
            text = extracted["text"]
            extra_limits = []
            complete = extracted["complete"]
            if data.text and data.text.strip():
                text = (
                    "NỘI DUNG NGƯỜI DÙNG NHẬP KÈM ẢNH:\n"
                    + data.text.strip()
                    + "\nCHỮ ĐỌC TỪ ẢNH:\n"
                    + (text or "[Chưa đọc được]")
                )
                extra_limits.append(
                    "Đã xét cả lời nhập kèm và chữ đọc từ ảnh; "
                    "lời nhập không xác minh nội dung ảnh."
                )
            if text and len(text) > 10_000:
                text, complete = text[:10_000], False
                extra_limits.append(
                    "Tổng nội dung vượt giới hạn; chỉ xét phần đầu, cần kiểm tra thêm."
                )
            prepared = PreparedInput(
                input_type="image",
                text=text,
                extraction_source="ocr",
                extraction_complete=complete,
                source=data.source,
            )
            result = await analyze_shared(prepared, context)
            result.limitations_vi = list(
                dict.fromkeys(
                    [
                        *result.limitations_vi,
                        *extracted["limitations_vi"],
                        *extra_limits,
                        "Ảnh có thể bị đọc sai; đối chiếu bằng chứng với ảnh gốc.",
                    ]
                )
            )[:20]
            if extracted["analysis_mode"] == "REAL":
                result.analysis_mode = "REAL"
            if extracted["error_code"] and not result.coverage_complete:
                # Codes have already passed the image adapter's allowlist.
                result.error_code = cast(ErrorCode, extracted["error_code"])
    else:
        result = await analyze_shared(
            PreparedInput(
                input_type="text",
                text=data.text,
                extraction_source="user_text",
                extraction_complete=True,
                source=data.source,
            ),
            context,
        )
    return response_for(result, context)
