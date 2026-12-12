"""Scam Assistant/Job response adapters, reused by the canonical HTTP orchestration.

The HTTP lifecycle in api.analysis adds Phishing and persistence after extraction.
Standalone adapter callers can still use analyze_request without those stages.
"""

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal, cast

from app.modules.job_scam import taxcode
from app.modules.job_scam.domain import JobReport, JobSubmission
from app.modules.job_scam.local import URLS
from app.modules.job_scam.scorecard import assess_scorecard
from app.modules.job_scam.service import JobScamModule
from app.modules.scam_assistant.contracts import ModuleResult as AssistantResult
from app.modules.scam_assistant.guidance import build_guidance
from app.modules.scam_assistant.integration import analyze_shared, module_context
from app.modules.voice_scam.contracts import VoiceReport
from app.modules.voice_scam.worker import check_file, score_file
from app.schemas.analysis import (
    AnalysisMode,
    Entities,
    ErrorCode,
    ExtractionResult,
    ModuleResult,
    PreparedInput,
)
from app.schemas.http import AnalysisRequest, AnalysisResponse, ModuleExecution
from app.services.context import AnalysisContext
from app.services.media import validated_media
from app.services.preprocessing.files import FileLimits, UploadLike, ValidatedFile
from app.services.preprocessing.image import extract_image_text


async def analyze_voice_request(
    data: AnalysisRequest, context: AnalysisContext, upload: UploadLike
) -> AnalysisResponse:
    """Explicitly orchestrate independent acoustic and transcript-content checks.

    The detector never calls other detectors. Acoustic calibration is not complete,
    so no audio request may be promoted to SAFE or a verified authenticity verdict.
    """
    async with validated_media(upload, "audio", context, FileLimits()) as file:
        # Leave time for worker cleanup and response serialization within the HTTP deadline.
        gate = await check_file(file.path, min(18, context.budget.seconds_remaining() - 1))
        extracted, result = None, None
        if gate.error_code is None:
            async with asyncio.TaskGroup() as tasks:
                acoustic = tasks.create_task(
                    _voice_acoustic(file.path, min(25, context.budget.seconds_remaining() - 1))
                )
                extracted, result, limits = await _voice_content(data, context, file)
            report = acoustic.result()
            if report.error_code is not None:
                if not report.duration_seconds:
                    report.duration_seconds = gate.duration_seconds
                limits.insert(0, "Chưa thể xác thực giọng nói bằng model âm thanh.")
        else:
            report = gate
            limits = ["Bản ghi chưa qua kiểm tra âm thanh nên chưa phân tích lời nói."]

        scored = bool(report.segments or report.pilot_detection)
        mode: AnalysisMode = "REAL" if scored else "RULES_ONLY"
        if extracted is not None and extracted.analysis_mode != "RULES_ONLY":
            mode = extracted.analysis_mode
        response = AnalysisResponse(
            case_id=context.request_id,
            status="NEED_REVIEW",
            category="UNKNOWN",
            risk_level="UNKNOWN",
            analysis_mode=mode,
            signals=[],
            entities=Entities(),
            reasons_vi=[
                (
                    "Có dấu hiệu giọng tổng hợp theo ngưỡng pilot; hãy xác minh người gọi."
                    if report.pilot_detection and report.pilot_detection.decision == "SPOOF_LIKE"
                    else "Chưa thấy dấu hiệu giọng tổng hợp theo ngưỡng thử nghiệm; "
                    "vẫn cần xác minh người gọi."
                    if report.pilot_detection
                    else "Đã chạy model âm thanh thử nghiệm; chưa đủ căn cứ xác thực giọng nói."
                )
                if scored
                else "Chưa hoàn tất phân tích âm thanh."
            ],
            recommendations_vi=[
                "Gọi lại qua số đã biết để xác minh trước khi chuyển tiền hoặc cung cấp mã OTP."
            ],
            modules_run=["voice_scam"],
            module_statuses=[
                ModuleExecution(module="voice_scam", status="PARTIAL", error_code=None)
            ],
            limitations_vi=[*report.limitations_vi, *limits],
            voice_assessment=report,
        )
        if extracted is None or result is None:
            return response
        content_response = response_for(result, context)
        content_response.modules_run.insert(0, "voice_scam")
        content_response.module_statuses.insert(0, response.module_statuses[0])
        if not result.signals:
            content_response.risk_level = "UNKNOWN"
        else:
            content_response.category = "VOICE_SCAM"
        content_response.status = "PARTIAL" if result.signals else "NEED_REVIEW"
        content_response.voice_assessment = report
        modes = {response.analysis_mode, result.analysis_mode}
        content_response.analysis_mode = (
            "MOCK" if "MOCK" in modes else "REAL" if "REAL" in modes else "RULES_ONLY"
        )
        content_response.limitations_vi = list(
            dict.fromkeys(
                [
                    *content_response.limitations_vi,
                    *response.limitations_vi,
                    "Bằng chứng nội dung lấy từ nhận dạng lời nói, có thể chép sai; "
                    "nghe lại bản gốc.",
                ]
            )
        )[:20]
        return content_response


async def _voice_acoustic(path: Path, max_seconds: float) -> VoiceReport:
    try:
        return await score_file(path, max_seconds)
    except Exception:  # noqa: BLE001 - keep content warnings on unexpected worker faults.
        return VoiceReport(error_code="MODEL_UNAVAILABLE")


async def _voice_content(
    data: AnalysisRequest, context: AnalysisContext, file: ValidatedFile
) -> tuple[ExtractionResult | None, ModuleResult | None, list[str]]:
    if data.audio_processing != "external_ai":
        return None, None, ["Đang kiểm tra local; chưa phân tích nội dung lời nói."]
    method = getattr(context.provider, "transcribe_audio", None)
    if not callable(method) or not context.external_ai_allowed:
        return None, None, ["Chưa có dịch vụ nhận dạng lời nói hoặc quyền gửi bản ghi ra ngoài."]
    try:
        timeout = min(context.provider_timeout_seconds, context.budget.seconds_remaining() - 1)
        if timeout <= 0:
            raise TimeoutError
        async with asyncio.timeout(timeout):
            extracted = await method(file, context)
        if not isinstance(extracted, ExtractionResult):
            raise ValueError("Invalid extraction")
    except Exception:  # noqa: BLE001 - isolate provider failures without logging audio or SDK data.
        return None, None, ["Chưa nhận dạng được lời nói; kết quả còn thiếu."]

    limits = list(extracted.limitations_vi)
    if extracted.analysis_mode == "REAL":
        limits.append("Đã cho phép gửi bản ghi để nhận dạng lời nói; âm thanh chưa được che PII.")
    if not extracted.text or not extracted.text.strip() or extracted.has_speech is not True:
        limits.append("Chưa có lời nói đủ rõ để đánh giá nội dung.")
        return extracted, None, limits

    # Bound the optional semantic call while preserving the same case's call counter.
    remaining = max(0, context.budget.seconds_remaining() - 1)
    content_context = replace(
        context, provider_timeout_seconds=min(context.provider_timeout_seconds, remaining)
    )
    try:
        result = await analyze_shared(
            PreparedInput(
                input_type="audio",
                text=extracted.text,
                extraction_source="transcript",
                extraction_complete=extracted.complete,
                source=data.source,
            ),
            content_context,
        )
    except Exception:  # noqa: BLE001 - content analysis failures cannot erase acoustic results.
        limits.append("Chưa hoàn tất đánh giá nội dung lời nói.")
        return extracted, None, limits
    return extracted, result, limits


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


FREE_MAIL = frozenset({"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com"})
NO_SIGNAL_ADVICE = [
    "Hỏi tên công ty, địa chỉ và tra mã số thuế trước khi đi phỏng vấn.",
    "Phỏng vấn trực tiếp tại văn phòng; không gửi ảnh CCCD, mật khẩu hay mã OTP.",
    "Không đóng bất kỳ khoản phí, tiền cọc hay tiền nạp nào để được nhận việc.",
]


def _no_signal_reasons(report: JobReport, text: str) -> tuple[list[str], list[str]]:
    """Explain what was checked when no warning fired; advice only, never a risk signal."""
    facts = report.facts
    if facts.application_urls and len(URLS.sub(" ", text).split()) <= 3:
        return [
            "Chỉ có đường link: hệ thống không tự mở link người dùng gửi để bảo vệ bạn, "
            "nên chưa đọc được nội dung tin.",
            "Hãy dán nội dung bài tuyển dụng hoặc chụp màn hình bài đăng rồi kiểm tra lại.",
        ], NO_SIGNAL_ADVICE
    reasons = [
        "Chưa thấy dấu hiệu lừa đảo rõ ràng: không có yêu cầu đóng phí, nạp tiền, "
        "mã OTP/mật khẩu hay ép chuyển tiền gấp."
    ]
    if not facts.company_name:
        reasons.append("Tin không nêu tên công ty nên chưa đối chiếu được nhà tuyển dụng.")
    personal = [d for d in facts.email_domains if d in FREE_MAIL]
    if personal:
        reasons.append(
            f"Tin nhận hồ sơ qua email cá nhân ({personal[0]}); nên xác minh công ty "
            "trước khi gửi thông tin cá nhân."
        )
    return reasons, NO_SIGNAL_ADVICE


def job_response(
    report: JobReport,
    context: AnalysisContext,
    text: str = "",
    *,
    phishing_checked: bool = False,
    tax: taxcode.TaxLookup | None = None,
) -> AnalysisResponse:
    """Map Long's standalone JobReport onto the shared HTTP contract (Job Scam only, no fusion).

    Added by TK on 12/12 at the user's request so the web Job tab can run; Long/NK own the
    final orchestration. Live official-source fetching stays off here (catalog checks only).
    """
    result = report.module_result
    # TK scorecard: fixed published criteria over Long's signals + deterministic checks.
    try:
        assessment = assess_scorecard(text, report, tax=tax) if text.strip() else None
    except Exception:
        assessment = None  # The detector's own result still answers without the scorecard.
    card = assessment.scorecard if assessment else None
    dismissed = assessment.dismissed_signals if assessment else []
    kept = [s for s in result.signals if s not in dismissed]
    signals = [*kept, *(assessment.extra_signals if assessment else [])][:200]
    missing_route = bool(result.entities.urls) and not phishing_checked
    complete = result.coverage_complete and not missing_route
    risk = report.risk_level
    if dismissed and risk == "SUSPICIOUS" and not signals:
        risk = "UNKNOWN"  # Only dismissed keyword matches had raised it.
    if signals and risk in {"SAFE", "UNKNOWN"}:
        risk = "SUSPICIOUS"  # D-06: any signal is at least SUSPICIOUS; extras are never hard.
    if risk == "SAFE" and not (complete and result.analysis_mode == "REAL" and not signals):
        risk = "UNKNOWN"  # Same floor as Scam Assistant: never SAFE on partial coverage.
    limits = list(result.limitations_vi)
    if missing_route:
        limits.append(
            "Có liên kết nhưng chưa kết nối module Phishing; chưa kiểm tra độ tin cậy của liên kết."
        )
    limits.append(
        "Đối chiếu doanh nghiệp chỉ dùng danh mục nguồn có sẵn, chưa đọc trang trực tiếp."
    )
    if card and card.risk_index is not None:
        limits.append(card.index_note_vi)
    for signal in dismissed:
        limits.append(
            f"Đã bỏ qua tín hiệu từ khóa “{signal.message_vi}” vì câu “{signal.evidence[:120]}” "
            "mô tả nhiệm vụ công việc, không phải yêu cầu ứng viên trả tiền."
        )
    dropped = {signal.message_vi for signal in dismissed}
    reasons = [r for r in report.reasons_vi if r not in dropped]
    recommendations = list(report.recommendations_vi)
    company = report.facts.company_name
    scored = assessment is not None and card is not None and card.band != "INSUFFICIENT"
    if scored and assessment is not None:
        reasons = [
            *assessment.reasons_vi,
            *[r for r in reasons if r != "Chưa đủ dữ liệu để kết luận."],
        ]
        risky = any(c.status == "HIT" and c.points > 0 for c in assessment.scorecard.criteria)
        if not signals and card.risk_index == 0 and not risky:
            present = [
                field.label_vi.lower() for field in card.information_gap.fields if field.present
            ]
            missing = [
                field.label_vi.lower() for field in card.information_gap.fields if not field.present
            ]
            coverage = []
            if present:
                coverage.append("đã thấy " + ", ".join(present))
            if missing:
                coverage.append("chưa thấy " + ", ".join(missing))
            checked = {criterion.code: criterion for criterion in card.criteria}
            absent = [
                label
                for code, label in (
                    ("FEE", "yêu cầu đóng phí/đặt cọc"),
                    ("TOPUP", "nạp tiền để làm nhiệm vụ"),
                    ("CREDENTIAL", "xin OTP/mật khẩu"),
                    ("DOCUMENT_HOLD", "giữ giấy tờ gốc"),
                    ("INCOME_PROMISE", "hứa thu nhập dễ dàng"),
                )
                if code in checked and checked[code].status == "CLEAR"
            ]
            reasons = ["Trong tin: " + "; ".join(coverage) + "."] if coverage else []
            if absent:
                reasons.append("Trong phần đã đọc, chưa thấy " + ", ".join(absent) + ".")
            reasons.append("Chưa xác minh bài đăng và người tuyển với nguồn chính thức.")
            recommendations = [
                "Nếu muốn ứng tuyển, tự vào trang tuyển dụng từ website chính thức "
                "của công ty và tìm đúng vị trí."
            ]
        elif signals:
            recommendations = assessment.recommendations_vi
        else:
            # No warning: one advice for the missing information, then the safety basics.
            own = assessment.recommendations_vi[:1] if risky else []
            recommendations = list(dict.fromkeys([*own, NO_SIGNAL_ADVICE[2], *NO_SIGNAL_ADVICE]))
    elif not signals and report.company_check.status != "CORROBORATED":
        reasons, recommendations = _no_signal_reasons(report, text)
    if company and report.company_check.status == "CORROBORATED" and report.facts.application_urls:
        # Surface the positive channel check; it does not prove the posting itself is real.
        official = (
            f"Liên kết thuộc kênh tuyển dụng chính thức đã đối chiếu của {company}; "
            "chưa xác minh nội dung tin và người gửi."
        )
        rest = [r for r in reasons if r != "Chưa đủ dữ liệu để kết luận."]
        reasons = [*rest[:1], official, *rest[1:]] if scored else [official, *rest]
    elif company and report.company_check.status == "MISMATCH":
        mismatch = (
            f"Tin nhắc tới {company} nhưng liên kết/email không thuộc kênh chính thức đã đối chiếu."
        )
        reasons = [*reasons[:1], mismatch, *reasons[1:]] if scored else [mismatch, *reasons]
    return AnalysisResponse(
        case_id=context.request_id,
        status="ANALYZED" if complete else "PARTIAL" if signals else "NEED_REVIEW",
        category="JOB_SCAM" if signals else "UNKNOWN",
        risk_level=risk,
        analysis_mode=result.analysis_mode,
        signals=signals,
        reasons_vi=list(dict.fromkeys(reasons))[:3],
        recommendations_vi=recommendations[:3],
        entities=result.entities,
        modules_run=["job_scam"],
        module_statuses=[
            ModuleExecution(
                module=result.module, status=result.status, error_code=result.error_code
            )
        ],
        limitations_vi=list(dict.fromkeys(limits))[:20],
        job_details=card.model_dump(mode="json") if card else None,
    )


JOB_AI_FALLBACK_NOTE = (
    "Bước phân tích AI lỗi, hết hạn mức hoặc quá thời gian; kết quả dựa trên luật và "
    "bộ tiêu chí công khai."
)


def job_unavailable(context: AnalysisContext, *, empty: bool) -> dict[str, Any]:
    """Last resort only: empty input, or both the full and the rules-only runs failed."""
    return {
        "case_id": context.request_id,
        "status": "NEED_REVIEW",
        "category": "JOB_SCAM",
        "risk_level": "UNKNOWN",
        "risk_score": None,
        "analysis_mode": context.analysis_mode,
        "signals": [],
        "reasons_vi": [
            "Chưa có nội dung tuyển dụng để kiểm tra."
            if empty
            else "Hệ thống gặp lỗi khi phân tích tin tuyển dụng này."
        ],
        "recommendations_vi": [
            "Dán nội dung bài tuyển dụng hoặc chụp màn hình rõ chữ rồi kiểm tra lại."
            if empty
            else "Thử lại sau ít phút; trong lúc chờ, không chuyển tiền hay gửi giấy tờ.",
            NO_SIGNAL_ADVICE[2],
        ],
        "entities": {"urls": [], "phones_masked": [], "bank_accounts_masked": []},
        "modules_run": ["job_scam"],
        "module_statuses": [
            {
                "module": "job_scam",
                "status": "PARTIAL",
                "error_code": "EXTRACTION_FAILED" if empty else "MODULE_FAILED",
            }
        ],
        "limitations_vi": ["Module tuyển dụng chưa hoàn tất; kết quả module khác được giữ."],
    }


async def _tax_lookup(report: JobReport) -> taxcode.TaxLookup | None:
    """Verify the posted tax code (VietQR); None when absent, disabled or unavailable."""
    code = report.facts.tax_code
    if not code:
        return None
    try:
        async with asyncio.timeout(5):
            return await taxcode.lookup(code)
    except Exception:
        return None


async def job_result(
    prepared: PreparedInput, context: AnalysisContext, *, phishing_checked: bool = False
) -> dict[str, Any]:
    """Always return a scored Job result when there is text (TK, 12/12).

    1) full run (rules + AI when configured); 2) on any failure (AI error, quota, timeout)
    a rules-only rerun, so the deterministic scorecard still answers; 3) a clear error.
    JobSubmission strips whitespace and assess() requires prepared.text to match exactly,
    so both get the same stripped text.
    """
    text = (prepared.text or "").strip()
    if not text:
        return job_unavailable(context, empty=True)
    job_input = prepared.model_copy(update={"text": text})
    try:
        async with asyncio.timeout(min(35, context.budget.seconds_remaining())):
            report = await JobScamModule().assess(
                JobSubmission(text=text), context=context, prepared=job_input
            )
        tax = await _tax_lookup(report)
        return job_response(
            report, context, text, phishing_checked=phishing_checked, tax=tax
        ).model_dump()
    except Exception:
        pass  # Fall through to the rules-only run; never surface internals.
    try:
        async with asyncio.timeout(10):
            report = await JobScamModule().assess(JobSubmission(text=text))  # no AI provider
        tax = await _tax_lookup(report)
        response = job_response(report, context, text, phishing_checked=phishing_checked, tax=tax)
        response.limitations_vi = list(
            dict.fromkeys([JOB_AI_FALLBACK_NOTE, *response.limitations_vi])
        )[:20]
        return response.model_dump()
    except Exception:
        return job_unavailable(context, empty=False)


async def analyze_job_text(
    text: str, context: AnalysisContext, prepared: PreparedInput | None = None
) -> AnalysisResponse:
    data = prepared or PreparedInput(
        input_type="job", text=text, extraction_source="user_text", extraction_complete=True
    )
    if data.text != text:
        data = data.model_copy(update={"text": text})
    return AnalysisResponse.model_validate(await job_result(data, context))


async def analyze_request(
    data: AnalysisRequest,
    context: AnalysisContext,
    upload: UploadLike | None = None,
) -> AnalysisResponse:
    if data.input_type == "audio" and upload is not None:
        return await analyze_voice_request(data, context, upload)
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
