"""L-03 module entrypoint. Dependencies belong to the shared backend owners."""

import asyncio
import unicodedata

from pydantic import BaseModel, ValidationError

from app.modules.job_scam.rules import (
    RULES,
    clauses,
    detect_rules,
    is_advisory,
    strong_demand,
)
from app.modules.job_scam.semantic import JobSemanticAnalysis, RuleReview, fit_content
from app.schemas.analysis import (
    AnalysisMode,
    Entities,
    ErrorCode,
    ModuleResult,
    PreparedInput,
    Signal,
)
from app.services.context import AnalysisContext, AnalysisFailure


def _projected(text: str) -> str | None:
    """Same text projection the shared provider sends to the model (None if unavailable)."""
    try:
        from app.services.ai_provider.provider import prepare_text_content
        from app.services.preprocessing.privacy import mask_text as shared_mask

        return prepare_text_content(text, shared_mask)
    except Exception:
        return None


_UNVERIFIED = "Chưa xác minh doanh nghiệp, danh tính người tuyển dụng hoặc nguồn đăng tin."
_FAILURE_MESSAGES: dict[ErrorCode, str] = {
    "PROVIDER_UNAVAILABLE": "Chưa thực hiện được phân tích AI; vẫn giữ các dấu hiệu từ rule.",
    "PROVIDER_TIMEOUT": "Phân tích AI quá thời gian; vẫn giữ các dấu hiệu từ rule.",
    "UNSUPPORTED_MODALITY": "Provider chưa hỗ trợ dữ liệu cần phân tích.",
    "INVALID_PROVIDER_OUTPUT": "Kết quả AI không hợp lệ hoặc bằng chứng không khớp nội dung.",
    "BUDGET_EXCEEDED": "Đã hết thời gian hoặc ngân sách gọi AI của lần phân tích.",
    "EXTRACTION_FAILED": "Nội dung trích xuất chưa đầy đủ để hoàn tất phân tích.",
    "NO_SPEECH_DETECTED": "Chưa có lời nói để phân tích.",
    "QR_UNREADABLE": "Chưa đọc được nội dung QR.",
    "MODULE_TIMEOUT": "Module chưa hoàn tất trong thời gian cho phép.",
    "MODULE_FAILED": "Một bước xử lý của module chưa hoàn tất; cần kiểm tra lại.",
    "PERSISTENCE_UNAVAILABLE": "Chưa thể lưu kết quả phân tích.",
}


def _masked(text: str, context: AnalysisContext) -> str:
    value = context.mask_text(text)
    if not isinstance(value, str) or not value.strip():
        raise AnalysisFailure("MODULE_FAILED")
    return value


def _failure(context: AnalysisContext, code: ErrorCode) -> ModuleResult:
    return ModuleResult(
        module="job_scam",
        status="FAILED",
        coverage_complete=False,
        analysis_mode="MOCK" if context.analysis_mode == "MOCK" else "RULES_ONLY",
        limitations_vi=[_FAILURE_MESSAGES[code], _UNVERIFIED],
        error_code=code,
    )


async def analyze(input_data: PreparedInput, context: AnalysisContext) -> ModuleResult:
    """Run local rules and at most one call to the injected shared provider.

    No SDK client, HTTP route, OCR, URL fetching, persistence or risk fusion here.
    The provider owns retries and must reserve the shared budget for every attempt.
    Hard flags default off until the owner explicitly reviews a server-side rule code.
    """
    if input_data.input_type == "url":
        return ModuleResult(
            module="job_scam",
            status="NOT_SUPPORTED",
            coverage_complete=False,
            analysis_mode="MOCK" if context.analysis_mode == "MOCK" else "RULES_ONLY",
            limitations_vi=["URL đơn lẻ cần module Phishing; chưa có nội dung tuyển dụng."],
        )
    if not input_data.text or not input_data.text.strip():
        return _failure(context, "EXTRACTION_FAILED")

    text = unicodedata.normalize("NFC", input_data.text)
    findings = detect_rules(text)
    signals: list[Signal] = []
    limitations = [_UNVERIFIED]
    error: ErrorCode | None = None
    mode: AnalysisMode = "MOCK" if context.analysis_mode == "MOCK" else "RULES_ONLY"

    try:
        masked_text = _masked(text, context)
        for finding in findings:
            definition = RULES[finding.code]
            signals.append(
                Signal(
                    module="job_scam",
                    code=finding.code,
                    severity=definition.severity,
                    hard=(
                        definition.hard_eligible
                        and finding.code in context.reviewed_hard_rules
                        and not finding.quoted_for_review
                        and not finding.requires_review
                    ),
                    message_vi=definition.message_vi,
                    # Mask the full excerpt BEFORE truncation, to avoid partial identifiers.
                    evidence=_masked(finding.evidence, context).strip()[:320],
                    source="rule",
                    confidence=(
                        "medium" if finding.quoted_for_review or finding.requires_review else "high"
                    ),
                )
            )
    except Exception:
        # A failed privacy dependency must never fall back to raw input/evidence.
        return _failure(context, "MODULE_FAILED")

    entities = Entities()
    try:
        extracted = context.prepared_entities
        if extracted is None:
            extracted = context.extract_entities(text)
            context.prepared_entities = extracted
        entities = Entities(
            urls=list(dict.fromkeys(_masked(url, context) for url in extracted.urls)),
            phones_masked=list(dict.fromkeys(_masked(v, context) for v in extracted.phones_masked)),
            bank_accounts_masked=list(
                dict.fromkeys(_masked(v, context) for v in extracted.bank_accounts_masked)
            ),
        )
    except Exception:
        error = "MODULE_FAILED"
        limitations.append("Chưa trích xuất được đầy đủ thực thể; không trả dữ liệu chưa che.")

    semantic_complete = False
    if context.analysis_mode == "RULES_ONLY":
        limitations.append("Chỉ chạy rule; chưa hoàn tất bước phân tích ngữ nghĩa bằng AI.")
    elif context.provider is None or (
        context.analysis_mode == "REAL" and not context.external_ai_allowed
    ):
        error = error or "PROVIDER_UNAVAILABLE"
        limitations.append(_FAILURE_MESSAGES["PROVIDER_UNAVAILABLE"])
    else:
        try:
            timeout = min(context.provider_timeout_seconds, context.budget.seconds_remaining())
            if timeout <= 0 or context.budget.calls_used >= context.budget.max_calls:
                raise AnalysisFailure("BUDGET_EXCEEDED")
            # The AI reviews every keyword finding (they can misread salary/duty sentences).
            review_keys = [(s.code, s.evidence) for s in signals if s.source == "rule"]
            content, shortened = fit_content(masked_text, review_keys)
            if shortened:
                limitations.append("Tin quá dài; AI chỉ đọc được phần đầu của tin.")
            async with asyncio.timeout(timeout):
                payload = await context.provider.analyze_structured(
                    task="analyze_job",
                    content=content,
                    response_schema=JobSemanticAnalysis,
                    context=context,
                )
            if isinstance(payload, BaseModel):
                payload = payload.model_dump()
            parsed = JobSemanticAnalysis.model_validate(payload)
            # The model reads the provider projection (long digit runs such as amounts
            # become [NUMBER_MASKED]); verbatim quotes are grounded against either form.
            projected = _projected(masked_text)
            grounds = (masked_text, projected) if projected else (masked_text,)
            if parsed.facts is not None:
                for value in (parsed.facts.company_name, parsed.facts.job_title):
                    if value is not None and not any(value in g for g in grounds):
                        raise AnalysisFailure("INVALID_PROVIDER_OUTPUT")
            # Validate ALL evidence before accepting any model signals.
            for item in parsed.signals:
                if not any(item.evidence in g for g in grounds) or is_advisory(item.evidence):
                    raise AnalysisFailure("INVALID_PROVIDER_OUTPUT")
                if any(
                    item.evidence in clause and is_advisory(clause)
                    for g in grounds
                    for clause in clauses(g)
                ):
                    raise AnalysisFailure("INVALID_PROVIDER_OUTPUT")
            # Apply reviews: a keyword finding the AI reads as "not a demand on the candidate"
            # is dropped and disclosed, unless it is an unambiguous demand (strong pattern).
            # Reviews may quote the projected evidence; map it back to the rule's own key.
            sent: dict[tuple[str, str], tuple[str, str]] = {key: key for key in review_keys}
            for code, evidence in review_keys:
                shown = _projected(evidence)
                if shown:
                    sent.setdefault((code, shown), (code, evidence))
            verdicts: dict[tuple[str, str], RuleReview] = {
                sent[(r.code, r.evidence)]: r
                for r in parsed.rule_reviews
                if (r.code, r.evidence) in sent
            }
            kept: list[Signal] = []
            for signal in signals:
                review = verdicts.get((signal.code, signal.evidence))
                if (
                    review is not None
                    and review.verdict == "NOT_A_DEMAND"
                    and not strong_demand(signal.evidence)
                ):
                    reason = _masked(review.reason_vi, context).strip()[:140]
                    limitations.append(
                        f"AI đã xem lại tín hiệu từ khóa “{RULES[signal.code].message_vi}” "
                        f"ở câu “{signal.evidence[:100]}”: không phải yêu cầu ứng viên "
                        f"({reason}); đã bỏ."
                    )
                    continue
                kept.append(signal)
            signals = kept
            for item in parsed.signals:
                definition = RULES[item.code]
                # Keep rule and model provenance; shared Risk Fusion deduplicates contributors.
                signals.append(
                    Signal(
                        module="job_scam",
                        code=item.code,
                        severity=definition.severity,
                        hard=False,
                        message_vi=definition.message_vi,
                        evidence=_masked(item.evidence, context).strip()[:320],
                        source="model",
                        confidence="medium",
                    )
                )
            semantic_complete = parsed.analysis_complete
            if context.analysis_mode == "REAL":
                mode = "REAL"
            if not semantic_complete:
                limitations.append("AI chưa đủ dữ liệu để hoàn tất phân tích ngữ nghĩa.")
        except TimeoutError:
            error = error or "PROVIDER_TIMEOUT"
            limitations.append(_FAILURE_MESSAGES["PROVIDER_TIMEOUT"])
        except ValidationError:
            error = error or "INVALID_PROVIDER_OUTPUT"
            limitations.append(_FAILURE_MESSAGES["INVALID_PROVIDER_OUTPUT"])
        except AnalysisFailure as exc:
            error = error or exc.code
            limitations.append(_FAILURE_MESSAGES[exc.code])
        except Exception:
            error = error or "PROVIDER_UNAVAILABLE"
            limitations.append(_FAILURE_MESSAGES["PROVIDER_UNAVAILABLE"])

    if not input_data.extraction_complete:
        error = error or "EXTRACTION_FAILED"
        limitations.append(_FAILURE_MESSAGES["EXTRACTION_FAILED"])
    complete = input_data.extraction_complete and semantic_complete and error is None
    if mode == "MOCK":
        limitations.append("Có bước dùng dữ liệu/helper/provider giả lập; chưa phải kết luận thật.")
    return ModuleResult(
        module="job_scam",
        status="SUCCEEDED" if complete else "PARTIAL",
        coverage_complete=complete,
        signals=signals,
        entities=entities,
        analysis_mode=mode,
        limitations_vi=list(dict.fromkeys(limitations)),
        error_code=error,
    )
