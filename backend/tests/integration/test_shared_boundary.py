"""Long/TK integration only; no claim of N-01, N-02, N-03 or OCR/ASR completion."""

import asyncio
import io
import time
import wave
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.modules.job_scam import analyze
from app.schemas.analysis import ExtractedEntities, ExtractionResult, ModuleResult, PreparedInput
from app.services.context import AnalysisBudget, AnalysisContext, AnalysisFailure
from app.services.media import validated_media
from app.services.preprocessing.audio import SpeechPresence, speech_presence
from app.services.preprocessing.files import FileLimits, FileValidationError
from app.services.preprocessing.privacy import mask_text


def make_context() -> AnalysisContext:
    # N-02 source is unavailable: stub ONLY the entity dependency, explicitly.
    return AnalysisContext(mask_text=mask_text, extract_entities=lambda _: ExtractedEntities())


def test_provider_aliases_share_one_counter_deadline_and_privacy_filter() -> None:
    ctx = make_context()
    assert ctx.ai_budget is ctx.budget
    assert ctx.deadline_monotonic == ctx.budget.deadline
    assert ctx.privacy_filter is mask_text
    assert not ctx.external_ai_allowed
    ctx.ai_budget.reserve_call()  # initial attempt
    ctx.ai_budget.reserve_call()  # retry, not a fresh module budget
    ctx.budget.reserve_call()  # different module, SAME case
    with pytest.raises(AnalysisFailure, match="BUDGET_EXCEEDED"):
        ctx.ai_budget.reserve_call()
    assert ctx.budget.calls_used == 3
    assert make_context().budget.calls_used == 0  # next case has its own counter


@pytest.mark.parametrize("max_calls", [-1, 4])
def test_case_budget_cannot_exceed_global_cap(max_calls: int) -> None:
    with pytest.raises(ValueError):
        AnalysisBudget(max_calls=max_calls)


def test_expired_shared_deadline_blocks_provider_attempt() -> None:
    ctx = make_context()
    ctx.budget.deadline = time.monotonic() - 1
    with pytest.raises(AnalysisFailure, match="BUDGET_EXCEEDED"):
        ctx.ai_budget.reserve_call()
    assert ctx.budget.calls_used == 0


def test_transition_factory_returns_the_shared_pydantic_type() -> None:
    ctx = make_context()
    result = ctx.module_result_factory(
        module="phishing",
        status="SUCCEEDED",
        coverage_complete=True,
        analysis_mode="RULES_ONLY",
    )
    assert type(result) is ModuleResult
    with pytest.raises(ValidationError):
        ctx.module_result_factory(
            module="phishing",
            status="SUCCEEDED",
            coverage_complete=False,
            analysis_mode="RULES_ONLY",
        )


def test_job_uses_tk_masking_on_real_text_boundary() -> None:
    text = "Ứng viên phải gửi mã OTP 123456 cho nhà tuyển dụng, liên hệ 0912345678."
    result = asyncio.run(
        analyze(
            PreparedInput(input_type="job", text=text, extraction_complete=True), make_context()
        )
    )
    assert result.signals
    assert result.status == "PARTIAL"  # no semantic provider or production entity helper
    output = result.model_dump_json()
    assert "123456" not in output
    assert "0912345678" not in output
    assert "OTP" in output


def test_real_provider_is_not_called_without_external_permission() -> None:
    class ForbiddenProvider:
        calls = 0

        async def analyze_structured(self, *args: object, **kwargs: object) -> object:
            self.calls += 1
            pytest.fail("External provider ran without explicit server permission")

    provider = ForbiddenProvider()
    ctx = make_context()
    ctx.analysis_mode = "REAL"
    ctx.provider = provider
    result = asyncio.run(
        analyze(PreparedInput(input_type="job", text="Tuyển lập trình viên."), ctx)
    )
    assert provider.calls == 0
    assert result.error_code == "PROVIDER_UNAVAILABLE"
    assert not result.coverage_complete


@pytest.mark.parametrize(
    "kwargs",
    [
        {"text": None, "complete": True},
        {"text": " ", "complete": True},
        {"text": "hallucinated", "complete": True, "has_speech": False},
        {"text": "hallucinated", "complete": False, "has_speech": False},
        {"text": "readable", "complete": True, "error_code": "EXTRACTION_FAILED"},
    ],
)
def test_extraction_rejects_false_completion(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ExtractionResult.model_validate({"analysis_mode": "RULES_ONLY", **kwargs})


class MemoryUpload:
    filename: str | None = "synthetic.wav"
    content_type: str | None = "audio/wav"

    def __init__(self, data: bytes) -> None:
        self.stream = io.BytesIO(data)

    async def read(self, size: int = -1) -> bytes:
        return self.stream.read(size)


def silent_upload() -> MemoryUpload:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(b"\x00\x00" * 8000)
    return MemoryUpload(buf.getvalue())


@pytest.mark.parametrize("exit_mode", ["success", "exception", "cancel"])
def test_media_handle_cleanup_and_silence_before_any_provider(
    tmp_path: Path, exit_mode: str
) -> None:
    ctx = make_context()
    paths: list[Path] = []
    handles: list[str] = []

    async def scenario() -> None:
        async with validated_media(
            silent_upload(), "audio", ctx, FileLimits(), temp_dir=tmp_path
        ) as f:
            paths.append(f.path)
            handles.append(f.file_id)
            assert f.path.exists()
            assert ctx.get_validated_file(f.file_id) is f
            with pytest.raises(AnalysisFailure):
                ctx.get_validated_file("another-case-handle")
            assert speech_presence(f) == SpeechPresence.SILENT
            # Schema TK can return before ASR: silence must never become a transcript.
            result = ExtractionResult(
                complete=False,
                analysis_mode="RULES_ONLY",
                has_speech=False,
                error_code="NO_SPEECH_DETECTED",
            )
            assert result.text is None
            if exit_mode == "exception":
                raise RuntimeError("synthetic processing failure")
            if exit_mode == "cancel":
                raise asyncio.CancelledError

    if exit_mode == "success":
        asyncio.run(scenario())
    else:
        with pytest.raises(RuntimeError if exit_mode == "exception" else asyncio.CancelledError):
            asyncio.run(scenario())
    assert paths and all(not path.exists() for path in paths)
    assert ctx.validated_file is None
    with pytest.raises(AnalysisFailure):
        ctx.get_validated_file(handles[0])
    assert ctx.budget.calls_used == 0
    assert list(tmp_path.iterdir()) == []


def test_invalid_media_never_binds_handle(tmp_path: Path) -> None:
    ctx = make_context()

    async def scenario() -> None:
        async with validated_media(
            MemoryUpload(b"not audio"), "audio", ctx, FileLimits(), temp_dir=tmp_path
        ):
            pytest.fail("Invalid file reached media consumer")

    with pytest.raises(FileValidationError):
        asyncio.run(scenario())
    assert ctx.validated_file is None
    assert list(tmp_path.iterdir()) == []
