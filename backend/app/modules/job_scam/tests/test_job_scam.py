import asyncio
import json
import subprocess
import sys
import time
import unicodedata
from collections.abc import Callable
from typing import Any
from unittest.mock import patch

import pytest
from pydantic import BaseModel, ValidationError

from app.modules.job_scam import analyze
from app.modules.job_scam.demo import load_cases
from app.modules.job_scam.rules import RULES, detect_rules
from app.schemas.analysis import ExtractedEntities, ModuleResult, PreparedInput, Signal
from app.services.context import AnalysisBudget, AnalysisContext, AnalysisFailure


def prepared(text: str, **kwargs: Any) -> PreparedInput:
    return PreparedInput(
        input_type="job",
        text=text,
        extraction_source="user_text",
        extraction_complete=True,
        **kwargs,
    )


def synthetic_mask(text: str) -> str:
    """Known synthetic markers only; NOT a production privacy implementation."""
    return text.replace("0900000000", "[SĐT]").replace("000000", "[OTP]")


class FakeProvider:
    """In-memory response simulator; no real provider/modality is being tested."""

    def __init__(self, payload: object = None, error: Exception | None = None) -> None:
        self.payload = (
            payload if payload is not None else {"analysis_complete": True, "signals": []}
        )
        self.error = error
        self.calls = 0
        self.content = ""
        self.task = ""

    async def analyze_structured(
        self, task: str, content: str, response_schema: type[BaseModel], context: AnalysisContext
    ) -> object:
        context.budget.reserve_call()
        self.calls += 1
        self.content = content
        self.task = task
        if self.error is not None:
            raise self.error
        return self.payload


def context(provider: FakeProvider | None = None, **kwargs: Any) -> AnalysisContext:
    return AnalysisContext(
        mask_text=synthetic_mask,
        extract_entities=lambda _text: ExtractedEntities(),
        provider=provider,
        analysis_mode="MOCK",
        **kwargs,
    )


def run(text: str, ctx: AnalysisContext | None = None) -> ModuleResult:
    return asyncio.run(analyze(prepared(text), ctx or context()))


@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case["id"])
def test_synthetic_rule_fixtures(case: dict[str, Any]) -> None:
    result = run(case["text"])
    assert {signal.code for signal in result.signals} == set(case["expected_rule_codes"])
    assert result.analysis_mode == "MOCK"
    assert result.status == "PARTIAL"  # No fake AI success to make the demo green.
    assert not result.coverage_complete
    assert all(not signal.hard for signal in result.signals)
    assert "risk_level" not in result.model_dump()
    assert "risk_score" not in result.model_dump()


@pytest.mark.parametrize(
    "text",
    [
        "Tuyển dụng không yêu cầu đóng phí để nhận việc.",
        "Ứng viên không phải nạp tiền để làm nhiệm vụ nhận hoa hồng.",
        "Ứng viên không phải nạp 200.000 đồng để nhận nhiệm vụ.",
        "Nhà tuyển dụng không bao giờ yêu cầu cung cấp mã OTP.",
        "Cảnh báo: ứng viên cần đóng phí nhận việc là dấu hiệu lừa đảo.",
        "Công ty đóng phí đào tạo để ứng viên nhận việc.",
        "Công ty nạp tiền điện thoại cho nhân viên làm nhiệm vụ chăm sóc khách hàng.",
        "Tuyển nhân viên hỗ trợ. Có thể ứng tuyển qua Zalo hoặc email.",
        "Ứng viên cần nộp hồ sơ miễn phí để nhận việc.",
        "Ứng viên vui lòng nộp hồ sơ không mất phí ngay để nhận việc.",
        "Ứng viên gửi CV và không cần cung cấp mã OTP cho nhà tuyển dụng.",
        "Ứng viên gửi CV thay vì mật khẩu khi ứng tuyển.",
    ],
)
def test_negative_contexts_do_not_create_signals(text: str) -> None:
    assert detect_rules(text) == []


def test_negation_does_not_hide_later_payment_requirement() -> None:
    result = run("Không cần kinh nghiệm, ứng viên phải đóng phí để nhận việc.")
    assert {signal.code for signal in result.signals} == {"JOB_UPFRONT_FEE"}


@pytest.mark.parametrize(
    "text,code",
    [
        (
            "Tuyển cộng tác viên. Bạn cần nạp tiền. Sau đó mới nhận nhiệm vụ.",
            "JOB_TASK_TOPUP",
        ),
        (
            "Tuyển cộng tác viên. Bạn phải nạp tiền, sau đó bạn mới được nhận nhiệm vụ.",
            "JOB_TASK_TOPUP",
        ),
        (
            "Để phòng tránh lừa đảo ứng viên phải đóng phí để nhận việc.",
            "JOB_UPFRONT_FEE",
        ),
    ],
)
def test_payment_context_regressions_produce_evidence(text: str, code: str) -> None:
    results = run(text).signals
    assert code in {s.code for s in results}
    assert all(s.evidence in text for s in results)


@pytest.mark.parametrize(
    "text",
    [
        "Ứng viên tự thanh toán phí công chứng hồ sơ tại cơ quan nhà nước.",
        "Ứng viên tự thanh toán phí công chứng hồ sơ ngay tại cơ quan nhà nước.",
        "Để phòng tránh lừa đảo ứng viên không phải đóng phí để nhận việc.",
        "Để phòng tránh lừa đảo hãy gọi tổng đài trước khi đóng phí nhận việc.",
        "Cảnh báo: ứng viên phải đóng phí nhận việc là dấu hiệu lừa đảo.",
        "Tuyển cộng tác viên. Bạn không cần nạp tiền. Sau đó mới nhận nhiệm vụ.",
        "Tuyển cộng tác viên. Bạn cần nạp tiền điện thoại để gọi điện. "
        "Công việc nhận nhiệm vụ mỗi sáng.",
        "Tuyển cộng tác viên. Bạn cần nạp tiền. Bạn không phải nhận nhiệm vụ.",
        "Tuyển cộng tác viên. Bạn cần nạp tiền. Một thông báo khác. Sau đó mới nhận nhiệm vụ.",
        "Tuyển cộng tác viên. Bạn cần nạp tiền.\n\nSau đó mới nhận nhiệm vụ.",
    ],
)
def test_context_fixes_preserve_negative_and_unrelated_cases(text: str) -> None:
    assert run(text).signals == []


def test_official_paperwork_mention_does_not_exempt_payment_to_recruiter() -> None:
    result = run(
        "Ứng viên tự thanh toán phí công chứng hồ sơ cho nhà tuyển dụng tại cơ quan nhà nước."
    )
    assert any(s.code == "JOB_UPFRONT_FEE" for s in result.signals)


def test_paperwork_payment_to_hr_is_not_self_paid_cost() -> None:
    result = run(
        "Ứng viên tự thanh toán phí công chứng hồ sơ cho phòng nhân sự tại cơ quan nhà nước."
    )
    assert any(s.code == "JOB_UPFRONT_FEE" for s in result.signals)


def test_adjacent_clause_inference_cannot_become_hard_by_configuration() -> None:
    result = run(
        "Tuyển cộng tác viên. Bạn cần nạp tiền. Sau đó mới nhận nhiệm vụ.",
        context(reviewed_hard_rules=frozenset({"JOB_TASK_TOPUP"})),
    )
    signal = next(s for s in result.signals if s.code == "JOB_TASK_TOPUP")
    assert signal.confidence == "medium"
    assert not signal.hard


def test_paperwork_cost_does_not_hide_a_separate_employment_fee() -> None:
    result = run(
        "Ứng viên tự thanh toán phí công chứng hồ sơ tại cơ quan nhà nước. "
        "Ứng viên phải đóng phí giữ chỗ để nhận việc."
    )
    assert any(s.code == "JOB_UPFRONT_FEE" for s in result.signals)


def test_requesting_cv_does_not_hide_an_additional_secret_request() -> None:
    result = run("Khi tuyển dụng, ứng viên cần gửi CV và mã OTP cho người tuyển.")
    assert {signal.code for signal in result.signals} == {"JOB_CREDENTIAL_REQUEST"}


@pytest.mark.parametrize(
    "transform", [str.upper, lambda value: unicodedata.normalize("NFD", value)]
)
def test_unicode_and_case_variants(transform: Callable[[str], str]) -> None:
    result = run(transform("Ứng viên phải đóng phí để nhận việc."))
    assert result.signals[0].code == "JOB_UPFRONT_FEE"


def test_zero_width_characters_do_not_hide_payment() -> None:
    assert detect_rules("Ứng viên phải đóng p\u200bhí để nhận việc.")[0].code == "JOB_UPFRONT_FEE"


def test_hard_requires_explicit_server_side_review() -> None:
    text = "Ứng viên phải đóng phí để nhận việc."
    assert not run(text).signals[0].hard
    result = run(text, context(reviewed_hard_rules=frozenset({"JOB_UPFRONT_FEE"})))
    assert result.signals[0].hard


def test_quoted_question_is_not_a_hard_request() -> None:
    ctx = context(reviewed_hard_rules=frozenset(RULES))
    result = run("Họ nhắn: “Ứng viên phải đóng phí để nhận việc”. Tôi có nên làm theo không?", ctx)
    assert result.signals
    assert not any(signal.hard for signal in result.signals)


def test_provider_failure_keeps_reviewed_rule_and_hides_exception_message() -> None:
    provider = FakeProvider(error=RuntimeError("SECRET test-key and raw payload"))
    result = run(
        "Ứng viên phải đóng phí để nhận việc.",
        context(provider, reviewed_hard_rules=frozenset({"JOB_UPFRONT_FEE"})),
    )
    assert result.status == "PARTIAL"
    assert result.signals[0].hard
    assert result.error_code == "PROVIDER_UNAVAILABLE"
    assert "SECRET" not in result.model_dump_json()
    assert provider.calls == 1


@pytest.mark.parametrize(
    "payload",
    [
        "not JSON",
        {"analysis_complete": "true", "signals": []},
        {"analysis_complete": True, "signals": [], "risk_score": 85},
        {
            "analysis_complete": True,
            "signals": [{"code": "JOB_UPFRONT_FEE", "evidence": "bịa chứng cứ"}],
        },
        {
            "analysis_complete": True,
            "signals": [{"code": "JOB_UPFRONT_FEE", "evidence": "Ứng viên", "hard": True}],
        },
        {"analysis_complete": True, "signals": [{"code": "UNKNOWN", "evidence": "Ứng viên"}]},
    ],
)
def test_untrusted_model_output_is_rejected_without_losing_rules(payload: object) -> None:
    result = run("Ứng viên phải đóng phí để nhận việc.", context(FakeProvider(payload)))
    assert result.error_code == "INVALID_PROVIDER_OUTPUT"
    assert not result.coverage_complete
    assert result.signals[0].source == "rule"


def test_model_cannot_turn_advisory_into_a_request() -> None:
    text = "Cảnh giác khi tuyển dụng yêu cầu đóng phí để nhận việc."
    payload = {
        "analysis_complete": True,
        "signals": [{"code": "JOB_UPFRONT_FEE", "evidence": "đóng phí để nhận việc"}],
    }
    result = run(text, context(FakeProvider(payload)))
    assert result.error_code == "INVALID_PROVIDER_OUTPUT"
    assert result.signals == []


def test_successful_simulated_semantics_has_mock_label_and_no_risk_decision() -> None:
    result = run("Tuyển lập trình viên làm API và kiểm thử.", context(FakeProvider()))
    assert result.status == "SUCCEEDED"
    assert result.coverage_complete
    assert result.analysis_mode == "MOCK"
    assert "risk_level" not in result.model_dump()


def test_model_signals_never_get_hard_even_with_reviewed_rule_codes() -> None:
    text = "Tuyển nhân viên: bạn cần gửi mật khẩu cho người tuyển."
    payload = {
        "analysis_complete": True,
        "signals": [{"code": "JOB_CREDENTIAL_REQUEST", "evidence": "gửi mật khẩu"}],
    }
    result = run(text, context(FakeProvider(payload), reviewed_hard_rules=frozenset(RULES)))
    model_signals = [signal for signal in result.signals if signal.source == "model"]
    assert model_signals and all(not signal.hard for signal in model_signals)


def test_sensitive_data_is_masked_before_provider_and_in_evidence() -> None:
    provider = FakeProvider()
    text = "Tuyển cộng tác viên: ứng viên phải gửi mã OTP 000000 cho 0900000000."
    result = run(text, context(provider))
    assert "0900000000" not in provider.content
    assert "000000" not in provider.content
    assert "0900000000" not in result.model_dump_json()
    assert "000000" not in result.model_dump_json()
    assert "[OTP]" in result.signals[0].evidence
    assert provider.task == "analyze_job"
    assert json.loads(provider.content)["untrusted_recruitment_text"]


def test_mask_failure_never_falls_back_to_raw_text() -> None:
    ctx = context(FakeProvider())
    ctx.mask_text = lambda _text: (_ for _ in ()).throw(ValueError("raw SECRET"))
    result = run("Ứng viên phải gửi mã OTP 000000 để nhận việc.", ctx)
    assert result.status == "FAILED"
    assert result.signals == []
    assert "000000" not in result.model_dump_json()
    assert "SECRET" not in result.model_dump_json()


def test_entity_helper_failure_preserves_masked_rule_results() -> None:
    ctx = context(FakeProvider())
    ctx.extract_entities = lambda _text: (_ for _ in ()).throw(ValueError("private path"))
    result = run("Ứng viên phải đóng phí để nhận việc.", ctx)
    assert result.status == "PARTIAL"
    assert result.signals
    assert result.entities.urls == []
    assert "private path" not in result.model_dump_json()


def test_orchestrator_prepared_entities_are_reused_and_redacted() -> None:
    ctx = context()
    ctx.prepared_entities = ExtractedEntities(
        urls=["https://jobs.example/?otp=000000"], phones_masked=["0900000000"]
    )
    ctx.extract_entities = lambda _text: (_ for _ in ()).throw(
        AssertionError("Extraction must not repeat")
    )
    result = run("Ứng viên phải đóng phí để nhận việc.", ctx)
    assert result.entities.phones_masked == ["[SĐT]"]
    assert result.entities.urls == ["https://jobs.example/?otp=[OTP]"]
    assert result.error_code == "PROVIDER_UNAVAILABLE"


def test_entity_helper_runs_once_per_case_context() -> None:
    calls = 0

    def extract(_text: str) -> ExtractedEntities:
        nonlocal calls
        calls += 1
        return ExtractedEntities()

    ctx = context()
    ctx.extract_entities = extract
    run("Tuyển lập trình viên.", ctx)
    run("Tuyển lập trình viên.", ctx)
    assert calls == 1


def test_expired_or_exhausted_budget_skips_provider() -> None:
    for budget in [AnalysisBudget(max_calls=0), AnalysisBudget(deadline=time.monotonic() - 1)]:
        provider = FakeProvider()
        result = run("Ứng viên phải đóng phí để nhận việc.", context(provider, budget=budget))
        assert result.error_code == "BUDGET_EXCEEDED"
        assert provider.calls == 0


def test_shared_budget_counts_multiple_detector_attempts() -> None:
    provider = FakeProvider()
    ctx = context(provider, budget=AnalysisBudget(max_calls=1))
    assert run("Tuyển lập trình viên.", ctx).coverage_complete
    assert run("Tuyển lập trình viên.", ctx).error_code == "BUDGET_EXCEEDED"
    assert provider.calls == 1


def test_timeout_cancels_provider_and_preserves_rule() -> None:
    class SlowProvider(FakeProvider):
        cancelled = False

        async def analyze_structured(
            self,
            task: str,
            content: str,
            response_schema: type[BaseModel],
            context: AnalysisContext,
        ) -> object:
            context.budget.reserve_call()
            self.calls += 1
            try:
                await asyncio.sleep(5)
            finally:
                self.cancelled = True
            return self.payload

    provider = SlowProvider()
    result = run(
        "Ứng viên phải đóng phí để nhận việc.", context(provider, provider_timeout_seconds=0.01)
    )
    assert result.error_code == "PROVIDER_TIMEOUT"
    assert result.signals
    assert provider.cancelled
    assert provider.calls == 1


def test_rules_only_is_incomplete_even_without_alerts() -> None:
    ctx = AnalysisContext(
        mask_text=synthetic_mask, extract_entities=lambda _text: ExtractedEntities()
    )
    result = run("Tuyển lập trình viên có kinh nghiệm.", ctx)
    assert result.analysis_mode == "RULES_ONLY"
    assert result.status == "PARTIAL"
    assert not result.coverage_complete


def test_real_mode_without_provider_does_not_silently_become_mock() -> None:
    ctx = context()
    ctx.analysis_mode = "REAL"
    result = run("Tuyển lập trình viên.", ctx)
    assert result.error_code == "PROVIDER_UNAVAILABLE"
    assert result.analysis_mode == "RULES_ONLY"
    assert not result.coverage_complete


@pytest.mark.parametrize(
    "input_type,origin", [("image", "ocr"), ("audio", "transcript"), ("qr", "qr")]
)
def test_preprocessed_text_uses_the_same_detector(input_type: str, origin: str) -> None:
    data = PreparedInput.model_validate(
        {
            "input_type": input_type,
            "text": "Ứng viên phải đóng phí để nhận việc.",
            "extraction_source": origin,
            "extraction_complete": True,
        }
    )
    result = asyncio.run(analyze(data, context()))
    assert result.signals[0].code == "JOB_UPFRONT_FEE"


def test_partial_extraction_cannot_claim_complete_coverage() -> None:
    data = PreparedInput(input_type="image", text="Ứng viên phải đóng phí để nhận việc.")
    result = asyncio.run(analyze(data, context(FakeProvider())))
    assert result.status == "PARTIAL"
    assert result.error_code == "EXTRACTION_FAILED"
    assert result.signals


def test_empty_extraction_does_not_invoke_model() -> None:
    provider = FakeProvider()
    result = asyncio.run(analyze(PreparedInput(input_type="image"), context(provider)))
    assert result.status == "FAILED"
    assert result.error_code == "EXTRACTION_FAILED"
    assert provider.calls == 0


def test_standalone_url_is_left_to_phishing_without_network_access() -> None:
    async def check() -> ModuleResult:
        # Enter after Windows creates the event loop's own loopback socket pair.
        with patch("socket.socket.connect", side_effect=AssertionError("Network must not be used")):
            return await analyze(
                PreparedInput(input_type="url", urls=["https://jobs.example"]), context()
            )

    result = asyncio.run(check())
    assert result.status == "NOT_SUPPORTED"


def test_embedded_url_does_not_trigger_network_fetch() -> None:
    async def check() -> ModuleResult:
        with patch("socket.socket.connect", side_effect=AssertionError("Network must not be used")):
            return await analyze(
                prepared("Tuyển nhân viên tại https://jobs.example/apply."), context()
            )

    assert asyncio.run(check()).status == "PARTIAL"


def test_rule_and_model_provenance_is_kept_for_shared_fusion() -> None:
    text = "Ứng viên phải đóng phí để nhận việc."
    provider = FakeProvider(
        {"analysis_complete": True, "signals": [{"code": "JOB_UPFRONT_FEE", "evidence": text}]}
    )
    result = run(text, context(provider))
    assert {signal.source for signal in result.signals} == {"rule", "model"}


def test_contract_rejects_model_hard_wrong_types_and_extra_risk_fields() -> None:
    signal = run("Ứng viên phải đóng phí để nhận việc.").signals[0].model_dump()
    with pytest.raises(ValidationError):
        Signal.model_validate({**signal, "source": "model", "hard": True})
    with pytest.raises(ValidationError):
        Signal.model_validate({**signal, "hard": "false"})
    with pytest.raises(ValidationError):
        PreparedInput.model_validate({"input_type": "job", "text": "x", "risk_level": "SAFE"})
    with pytest.raises(ValidationError):
        prepared("x" * 10_001)


def test_provider_safe_error_mapping() -> None:
    result = run(
        "Ứng viên phải đóng phí để nhận việc.",
        context(FakeProvider(error=AnalysisFailure("BUDGET_EXCEEDED"))),
    )
    assert result.error_code == "BUDGET_EXCEEDED"
    assert result.signals


@pytest.mark.parametrize("case_id,count", [("JS-02", 0), ("JS-13", 1)])
def test_cli_outputs_vietnamese_and_valid_mock_result(case_id: str, count: int) -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "app.modules.job_scam.demo", "--case", case_id],
        capture_output=True,
        encoding="utf-8",
        timeout=10,
        check=True,
    )
    banner, payload = completed.stdout.split("\n", 1)
    assert "DỮ LIỆU GIẢ LẬP" in banner
    result = ModuleResult.model_validate_json(payload)
    assert result.analysis_mode == "MOCK"
    assert result.status == "PARTIAL"
    assert len(result.signals) == count
