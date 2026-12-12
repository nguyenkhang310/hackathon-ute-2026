import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from google.genai import errors, types
from pydantic import BaseModel

from app.modules.job_scam.ai import GeminiJobProvider, JobImageText
from app.modules.job_scam.semantic import JobSemanticAnalysis, build_content
from app.modules.job_scam.service import make_context
from app.services.context import AnalysisContext, AnalysisFailure


def test_sdk_configuration_actual_adapter_path_and_client_closes() -> None:
    async_client = AsyncMock()
    sdk = MagicMock()
    sdk.aio.__aenter__ = AsyncMock(return_value=async_client)
    sdk.aio.__aexit__ = AsyncMock(return_value=False)
    async_client.models.generate_content.return_value = SimpleNamespace(
        text='{"analysis_complete":true,"signals":[]}',
    )
    with patch("app.modules.job_scam.ai.genai.Client", return_value=sdk) as constructor:
        provider = GeminiJobProvider("synthetic-key", "configured-model")
        ctx = make_context(provider, external_ai_allowed=True)
        payload = asyncio.run(
            provider.analyze_structured(
                "analyze_job",
                build_content("OTP: 123456; a@example.org"),
                JobSemanticAnalysis,
                ctx,
            )
        )
    assert isinstance(payload, JobSemanticAnalysis)
    options = constructor.call_args.kwargs["http_options"]
    assert options.retry_options.attempts == 1
    assert 0 < options.timeout <= 30_000
    arguments = async_client.models.generate_content.call_args.kwargs
    assert arguments["model"] == "configured-model"
    assert "123456" not in arguments["contents"] and "a@example.org" not in arguments["contents"]
    config = arguments["config"]
    assert config.response_schema is JobSemanticAnalysis
    assert config.response_mime_type == "application/json"
    assert config.automatic_function_calling.disable is True
    assert not config.tools
    assert ctx.ai_budget.calls_used == 1
    sdk.aio.__aexit__.assert_awaited_once()


@pytest.mark.parametrize(
    "output",
    [
        {"analysis_complete": True, "signals": [], "risk_level": "SAFE"},
        {"analysis_complete": "true", "signals": []},
        {"analysis_complete": True, "signals": [{"code": "invented", "evidence": "hello"}]},
    ],
)
def test_invalid_output_never_retried_or_returned(output: object) -> None:
    request = AsyncMock(return_value=output)
    provider = GeminiJobProvider("synthetic-key", "model", request=request)
    ctx = make_context(provider, external_ai_allowed=True)
    with pytest.raises(AnalysisFailure, match="INVALID_PROVIDER_OUTPUT"):
        asyncio.run(
            provider.analyze_structured(
                "analyze_job", build_content("hello"), JobSemanticAnalysis, ctx
            )
        )
    assert request.await_count == ctx.ai_budget.calls_used == 1


def test_transient_retry_counts_every_attempt_and_stops_at_shared_budget() -> None:
    request = AsyncMock(
        side_effect=[
            errors.ServerError(503, {"error": {"message": "synthetic-private-marker"}}),
            {"analysis_complete": True, "signals": []},
        ]
    )
    provider = GeminiJobProvider("synthetic-key", "model", request=request)
    ctx = make_context(provider, external_ai_allowed=True)
    asyncio.run(
        provider.analyze_structured("analyze_job", build_content("hello"), JobSemanticAnalysis, ctx)
    )
    assert request.await_count == ctx.ai_budget.calls_used == 2
    ctx.ai_budget.max_calls = 2
    with pytest.raises(AnalysisFailure, match="BUDGET_EXCEEDED"):
        asyncio.run(
            provider.analyze_structured(
                "analyze_job", build_content("hello"), JobSemanticAnalysis, ctx
            )
        )
    assert request.await_count == 2


def test_nontransient_provider_error_is_safe_and_not_retried() -> None:
    request = AsyncMock(
        side_effect=errors.ClientError(
            400,
            {"error": {"message": "private-synthetic-data-and-key"}},
        )
    )
    provider = GeminiJobProvider("private-synthetic-key", "model", request=request)
    ctx = make_context(provider, external_ai_allowed=True)
    with pytest.raises(AnalysisFailure, match="^PROVIDER_UNAVAILABLE$") as caught:
        asyncio.run(
            provider.analyze_structured(
                "analyze_job", build_content("hello"), JobSemanticAnalysis, ctx
            )
        )
    assert "private-synthetic" not in str(caught.value) + repr(provider)
    assert request.await_count == ctx.ai_budget.calls_used == 1


def test_permission_task_deadline_and_budget_prevent_network() -> None:
    request = AsyncMock()
    provider = GeminiJobProvider("synthetic-key", "model", request=request)
    ctx = make_context(provider)
    with pytest.raises(AnalysisFailure, match="PROVIDER_UNAVAILABLE"):
        asyncio.run(
            provider.analyze_structured(
                "analyze_job", build_content("hello"), JobSemanticAnalysis, ctx
            )
        )
    ctx.external_ai_allowed = True
    with pytest.raises(AnalysisFailure, match="UNSUPPORTED_MODALITY"):
        asyncio.run(
            provider.analyze_structured(
                "analyze_voice", build_content("hello"), JobSemanticAnalysis, ctx
            )
        )
    ctx.ai_budget.deadline = time.monotonic() - 1
    with pytest.raises(AnalysisFailure, match="BUDGET_EXCEEDED"):
        asyncio.run(
            provider.analyze_structured(
                "analyze_job", build_content("hello"), JobSemanticAnalysis, ctx
            )
        )
    assert request.await_count == ctx.ai_budget.calls_used == 0


def test_provider_timeout_and_cancellation_are_distinct() -> None:
    cancelled = []

    async def slow(content: object, schema: type[BaseModel], context: AnalysisContext) -> object:
        try:
            await asyncio.sleep(30)
            return None
        finally:
            cancelled.append(True)

    provider = GeminiJobProvider("synthetic-key", "model", request=slow)
    ctx = make_context(provider, external_ai_allowed=True)
    ctx.provider_timeout_seconds = 0.01
    with pytest.raises(AnalysisFailure, match="PROVIDER_TIMEOUT"):
        asyncio.run(
            provider.analyze_structured(
                "analyze_job", build_content("hello"), JobSemanticAnalysis, ctx
            )
        )
    assert cancelled == [True]
    request = AsyncMock(side_effect=asyncio.CancelledError)
    provider = GeminiJobProvider("synthetic-key", "model", request=request)
    ctx = make_context(provider, external_ai_allowed=True)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(
            provider.analyze_structured(
                "analyze_job", build_content("hello"), JobSemanticAnalysis, ctx
            )
        )


def test_ocr_uses_binary_parts_without_conflating_with_structured_text_task() -> None:
    request = AsyncMock(return_value={"text": "Synthetic text", "complete": True})
    provider = GeminiJobProvider("synthetic-key", "model", request=request)
    ctx = make_context(provider, external_ai_allowed=True)
    result = asyncio.run(provider.read_image(b"validated-synthetic-bytes", "image/png", ctx))
    assert isinstance(result, JobImageText)
    content, schema, used_ctx = request.call_args.args
    assert isinstance(content, types.Content)
    assert content.parts is not None
    inline = content.parts[1].inline_data
    assert inline is not None
    assert inline.data == b"validated-synthetic-bytes"
    assert inline.mime_type == "image/png"
    assert schema is JobImageText and used_ctx.ai_budget is ctx.ai_budget


@pytest.mark.parametrize("content", ["not json", "[]", "{}", '{"untrusted_recruitment_text": 1}'])
def test_malformed_task_payload_fails_before_network(content: str) -> None:
    request = AsyncMock()
    provider = GeminiJobProvider("synthetic-key", "model", request=request)
    ctx = make_context(provider, external_ai_allowed=True)
    with pytest.raises(AnalysisFailure, match="INVALID_PROVIDER_OUTPUT"):
        asyncio.run(provider.analyze_structured("analyze_job", content, JobSemanticAnalysis, ctx))
    assert request.await_count == 0


def test_privacy_does_not_modify_task_policy_or_break_json() -> None:
    request = AsyncMock(return_value={"analysis_complete": True, "signals": []})
    provider = GeminiJobProvider("synthetic-key", "model", request=request)
    ctx = make_context(provider, external_ai_allowed=True)
    asyncio.run(
        provider.analyze_structured(
            "analyze_job", build_content("Gửi OTP: 123-456"), JobSemanticAnalysis, ctx
        )
    )
    data = json.loads(request.call_args.args[0])
    assert data["task_policy_vi"] == json.loads(build_content(""))["task_policy_vi"]
    assert data["untrusted_recruitment_text"] == "Gửi OTP: ***"


def test_provider_uses_injected_filter_without_changing_evidence_format() -> None:
    request = AsyncMock(return_value={"analysis_complete": True, "signals": []})
    provider = GeminiJobProvider("synthetic-key", "model", request=request)
    ctx = make_context(provider, external_ai_allowed=True)
    ctx.mask_text = lambda text: text.replace("123456", "[OTP]")
    asyncio.run(
        provider.analyze_structured(
            "analyze_job", build_content("OTP: 123456"), JobSemanticAnalysis, ctx
        )
    )
    assert json.loads(request.call_args.args[0])["untrusted_recruitment_text"] == "OTP: [OTP]"
