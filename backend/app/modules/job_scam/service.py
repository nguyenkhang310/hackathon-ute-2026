"""Standalone Job Scam pipeline and a compatible bound-method integration entrypoint."""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from urllib.parse import urldefrag

from pydantic import BaseModel

from app.modules.job_scam.detector import analyze as analyze_content
from app.modules.job_scam.domain import JobFacts, JobReport, JobSubmission, VerificationCheck
from app.modules.job_scam.local import extract_entities, extract_facts, mask_text, redact_url
from app.modules.job_scam.semantic import JobSemanticAnalysis
from app.modules.job_scam.sources import OfficialSourceClient, public_host
from app.modules.job_scam.verification import ReferenceCatalog, verify
from app.schemas.analysis import ModuleResult, PreparedInput
from app.services.context import AnalysisContext, AnalysisFailure, StructuredProvider

SourceFactory = Callable[[frozenset[str], float], OfficialSourceClient]


class CapturingProvider:
    """Per-case capture of validated structured facts, never a second AI call."""

    def __init__(self, provider: StructuredProvider) -> None:
        self.provider = provider
        self.result: JobSemanticAnalysis | None = None

    async def analyze_structured(
        self, task: str, content: str, response_schema: type[BaseModel], context: AnalysisContext
    ) -> object:
        payload = await self.provider.analyze_structured(task, content, response_schema, context)
        self.result = JobSemanticAnalysis.model_validate(
            payload.model_dump() if isinstance(payload, BaseModel) else payload
        )
        return self.result


def make_context(
    provider: StructuredProvider | None = None,
    *,
    external_ai_allowed: bool = False,
) -> AnalysisContext:
    return AnalysisContext(
        mask_text=mask_text,
        extract_entities=extract_entities,
        provider=provider,
        analysis_mode=(
            "MOCK"
            if getattr(provider, "simulated", False)
            else ("REAL" if provider is not None else "RULES_ONLY")
        ),
        external_ai_allowed=external_ai_allowed,
    )


class JobScamModule:
    """Owns no HTTP server/database; all external adapters can be injected/replaced."""

    def __init__(
        self,
        *,
        catalog: ReferenceCatalog | None = None,
        source_factory: SourceFactory | None = None,
    ) -> None:
        self.catalog = catalog if catalog is not None else ReferenceCatalog.load()
        self.source_factory = source_factory

    async def analyze(self, input_data: PreparedInput, context: AnalysisContext) -> ModuleResult:
        """Register this bound method in the shared registry; no public contract change."""
        if input_data.input_type == "url" or not input_data.text or not input_data.text.strip():
            return await analyze_content(input_data, context)
        report = await self.assess(
            JobSubmission(text=input_data.text), context=context, prepared=input_data
        )
        return report.module_result

    async def assess(
        self,
        submission: JobSubmission,
        *,
        context: AnalysisContext | None = None,
        prepared: PreparedInput | None = None,
    ) -> JobReport:
        if prepared is not None and prepared.text != submission.text:
            # Facts and evidence must describe the same input, including after OCR.
            raise ValueError("INPUT_INVALID")
        ctx = context if context is not None else make_context()
        data = prepared or PreparedInput(
            input_type="job",
            text=submission.text,
            extraction_source="user_text",
            extraction_complete=True,
        )
        facts = extract_facts(submission.text, submission.company_name, submission.job_title)
        if facts.company_name is None:
            known = self.catalog.find(None, submission.text)
            if known is not None:
                facts.company_name = known.name
        # Do not mutate the caller's context/provider: other modules can run concurrently.
        capture = CapturingProvider(ctx.provider) if ctx.provider is not None else None
        content_context = replace(ctx, provider=capture, prepared_entities=ctx.prepared_entities)
        result = await analyze_content(data, content_context)
        if capture and capture.result and result.error_code is None and capture.result.facts:
            names = capture.result.facts
            facts.company_name = facts.company_name or names.company_name
            facts.job_title = facts.job_title or names.job_title
        client: OfficialSourceClient | None = None
        if self.source_factory is not None:
            hosts = frozenset(
                public_host(url)
                for profile in self.catalog.profiles
                for url in profile.careers_urls
            )
            # Catalog validation guarantees nonempty HTTPS host names.
            client = self.source_factory(hosts, ctx.deadline_monotonic)
        try:
            async with asyncio.timeout(ctx.budget.seconds_remaining()):
                company, job, evidence_signals = await verify(facts, self.catalog, client)
        except TimeoutError:
            company = VerificationCheck(summary_vi="Đã hết thời gian đối chiếu doanh nghiệp.")
            job = VerificationCheck(summary_vi="Đã hết thời gian đối chiếu tin tuyển dụng.")
            evidence_signals = []
        values = result.model_dump()
        values["signals"] = (result.signals + evidence_signals)[:64]
        required_complete = (
            result.coverage_complete
            and company.status != "UNKNOWN"
            and job.status != "UNKNOWN"
            and job.posting_url is not None
            # A matching role title alone does not authenticate the submitted posting.
            and any(
                urldefrag(candidate)[0] == urldefrag(job.posting_url)[0]
                for candidate in facts.application_urls
            )
        )
        values["coverage_complete"] = required_complete
        values["status"] = (
            "SUCCEEDED"
            if required_complete
            else ("FAILED" if result.status == "FAILED" else "PARTIAL")
        )
        if client is not None and client.mode == "MOCK":
            values["analysis_mode"] = "MOCK"
        values["limitations_vi"] = list(
            dict.fromkeys(result.limitations_vi + company.limitations_vi + job.limitations_vi)
        )[:20]
        if not required_complete:
            values["limitations_vi"] = list(
                dict.fromkeys(
                    [
                        *values["limitations_vi"],
                        "Chưa đối chiếu đầy đủ bài đang kiểm tra với đường dẫn tin chính thức.",
                    ]
                )
            )[:20]
        if values["analysis_mode"] == "MOCK":
            values["limitations_vi"] = list(
                dict.fromkeys(
                    [
                        *values["limitations_vi"],
                        "Có bước giả lập; chỉ dùng kiểm thử, không kết luận cho dữ liệu thật.",
                    ]
                )
            )[:20]
        # Revalidate instead of model_copy(update=...) bypassing the shared contract.
        merged = ModuleResult.model_validate(values)
        return self._report(merged, facts, company, job, ctx)

    @staticmethod
    def _report(
        result: ModuleResult,
        facts: JobFacts,
        company: VerificationCheck,
        job: VerificationCheck,
        context: AnalysisContext,
    ) -> JobReport:
        risk = "UNKNOWN"
        if any(s.hard for s in result.signals):
            risk = "DANGEROUS"
        elif result.signals:
            risk = "SUSPICIOUS"
        elif result.coverage_complete and result.analysis_mode != "MOCK":
            risk = "SAFE"
        recommendations = ["Xác minh lại qua website hoặc bộ phận tuyển dụng chính thức."]
        if result.signals:
            recommendations.insert(0, "Tạm dừng chuyển tiền và cung cấp OTP/mật khẩu.")
        if company.status == "UNKNOWN" or job.status == "UNKNOWN":
            recommendations.append(
                "Yêu cầu đường dẫn tin tuyển dụng chính thức trước khi tiếp tục."
            )
        try:
            safe_facts = JobFacts.model_validate(
                {
                    **facts.model_dump(),
                    "company_name": context.mask_text(facts.company_name)
                    if facts.company_name
                    else None,
                    "job_title": context.mask_text(facts.job_title) if facts.job_title else None,
                    "application_urls": [redact_url(u) for u in facts.application_urls],
                    "company_website": redact_url(facts.company_website)
                    if facts.company_website
                    else None,
                }
            )
        except Exception:
            # A broken injected privacy helper must not escape or expose the original facts.
            safe_facts = JobFacts()
            result = ModuleResult.model_validate(
                {
                    **result.model_dump(),
                    "status": "PARTIAL",
                    "coverage_complete": False,
                    "error_code": "MODULE_FAILED",
                    "limitations_vi": [
                        "Chưa che được facts; thông tin gốc không được trả về.",
                        *result.limitations_vi,
                    ][:20],
                }
            )
            if risk == "SAFE":
                risk = "UNKNOWN"
        return JobReport.model_validate(
            {
                "module_result": result,
                "facts": safe_facts,
                "company_check": company,
                "job_check": job,
                "risk_level": risk,
                "reasons_vi": list(dict.fromkeys(s.message_vi for s in result.signals))[:3]
                or [
                    "Chưa thấy dấu hiệu rõ ràng."
                    if risk == "SAFE"
                    else "Chưa đủ dữ liệu để kết luận."
                ],
                "recommendations_vi": recommendations[:3],
            }
        )

    async def assess_image(self, path: Path, context: AnalysisContext) -> JobReport:
        from app.modules.job_scam.ai import GeminiJobProvider
        from app.modules.job_scam.image import read_image_bytes

        if not context.external_ai_allowed or not isinstance(context.provider, GeminiJobProvider):
            raise AnalysisFailure("UNSUPPORTED_MODALITY")
        data, media_type = await asyncio.to_thread(read_image_bytes, path)
        extracted = await context.provider.read_image(data, media_type, context)
        if not extracted.text or not extracted.text.strip():
            raise AnalysisFailure("EXTRACTION_FAILED")
        submission = JobSubmission(text=extracted.text)
        report = await self.assess(
            submission,
            context=context,
            prepared=PreparedInput(
                input_type="image",
                text=extracted.text,
                extraction_source="ocr",
                extraction_complete=extracted.complete,
            ),
        )
        # Successful real OCR remains a real stage even if semantic analysis later fails.
        if context.analysis_mode == "REAL" and report.module_result.analysis_mode != "MOCK":
            report.module_result.analysis_mode = "REAL"
        return report
