import asyncio
import io
import json
import shutil
import wave
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.datastructures import Headers, UploadFile

from app.api.analysis import _context
from app.main import create_app
from app.modules.voice_scam.contracts import VoiceReport
from app.modules.voice_scam.local import MAX_BYTES, VoiceError, read_audio_bytes
from app.schemas.analysis import ExtractedEntities, ExtractionResult
from app.schemas.http import AnalysisRequest
from app.services.analysis import analyze_voice_request
from app.services.context import AnalysisContext, AnalysisFailure

OTP = "Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh tài khoản."


def wav_bytes(sample=b"\x00\x01", frames=48000):
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        audio.writeframes(sample * frames)
    return output.getvalue()


def report():
    return VoiceReport.model_validate(
        {
            "status": "SCORED_UNVALIDATED",
            "duration_seconds": 3.0,
            "segments": [
                {
                    "start_seconds": 0.0,
                    "end_seconds": 3.0,
                    "spoof_logit": 2.0,
                    "bonafide_logit": -1.0,
                    "model_preference": "SPOOF_LIKE",
                }
            ],
        }
    )


class Provider:
    def __init__(self, text=OTP, fail=None):
        self.text, self.fail, self.calls, self.paths = text, fail, [], []

    async def transcribe_audio(self, file, context):
        assert context.validated_file is file and context.external_ai_allowed
        self.paths.append(file.path)
        self.calls.append("asr")
        context.budget.reserve_call()
        if self.fail:
            raise self.fail
        return ExtractionResult(
            text=self.text,
            complete=bool(self.text),
            has_speech=bool(self.text),
            analysis_mode="REAL",
        )

    async def analyze_structured(self, task, content, response_schema, context):
        assert task == "analyze_scam"
        self.calls.append("semantic")
        context.budget.reserve_call()
        return {"assessment": "no_clear_signals", "signals": [], "limitations": []}


def send(client, *, content=None, **fields):
    return client.post(
        "/api/v1/analyze",
        data={"input_type": "audio", **fields},
        files={"file": ("recording.wav", wav_bytes() if content is None else content, "audio/wav")},
    )


@pytest.fixture
def passed_audio_check():
    with patch("app.services.analysis.check_file", return_value=VoiceReport(duration_seconds=3)):
        yield


def test_local_default_never_calls_external_provider_and_never_claims_safe(passed_audio_check):
    provider = Provider()
    with patch("app.services.analysis.score_file", return_value=report()):
        with TestClient(create_app(provider=provider)) as client:
            response = send(client)
    assert response.status_code == 200
    data = response.json()
    assert data["risk_level"] == "UNKNOWN" and data["status"] == "NEED_REVIEW"
    assert data["voice_assessment"]["authenticity"] == "UNKNOWN"
    assert data["voice_assessment"]["vietnamese_validated"] is False
    assert not provider.calls
    assert response.headers["cache-control"] == "no-store"


def test_server_can_disable_external_audio_despite_request_consent(passed_audio_check):
    provider = Provider()
    with patch("app.services.analysis.score_file", return_value=report()):
        with TestClient(
            create_app(provider=provider, settings={"ALLOW_EXTERNAL_MEDIA": "false"})
        ) as client:
            response = send(client, audio_processing="external_ai")
    assert response.status_code == 200 and response.json()["risk_level"] == "UNKNOWN"
    assert not provider.calls


def test_one_voice_slot_rejects_second_job_before_starting_worker():
    application = create_app()
    application.state.voice_slots = asyncio.Semaphore(0)
    with patch("app.services.analysis.score_file") as score:
        with TestClient(application) as client:
            response = send(client)
    assert response.status_code == 429
    score.assert_not_called()


@pytest.mark.parametrize(
    "text,fail",
    [
        (OTP, None),
        ("Chiều nay gặp nhau nhé.", None),
        (None, None),
        (OTP, AnalysisFailure("PROVIDER_UNAVAILABLE")),
        (OTP, RuntimeError("private diagnostic")),
    ],
)
def test_consented_asr_rules_failure_cleanup_and_no_safe(text, fail, passed_audio_check):
    provider = Provider(text, fail)
    with patch("app.services.analysis.score_file", return_value=report()):
        with TestClient(create_app(provider=provider)) as client:
            response = send(client, audio_processing="external_ai")
    assert response.status_code == 200
    data = response.json()
    assert data["risk_level"] == ("DANGEROUS" if text == OTP and not fail else "UNKNOWN")
    assert provider.calls[0] == "asr"
    assert len(provider.calls) <= 2
    assert all(not path.exists() for path in provider.paths)
    assert data["voice_assessment"]["status"] == "SCORED_UNVALIDATED"
    assert "transcript" not in data
    assert "private diagnostic" not in response.text


def test_invalid_upload_never_reaches_quality_gate_model_or_asr():
    provider = Provider()
    with (
        patch("app.services.analysis.check_file") as check,
        patch("app.services.analysis.score_file") as score,
        TestClient(create_app(provider=provider)) as client,
    ):
        response = send(client, content=b"not a WAV", audio_processing="external_ai")
    assert response.status_code == 415
    check.assert_not_awaited()
    score.assert_not_awaited()
    assert not provider.calls


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="Decoder integration requires ffmpeg")
@pytest.mark.parametrize(
    "content,code",
    [
        (wav_bytes(b"\x00\x00"), "SILENT_OR_TOO_QUIET"),
        (wav_bytes(frames=16000), "AUDIO_TOO_SHORT"),
        (wav_bytes(b"\xff\x7f"), "AUDIO_CLIPPED"),
        (wav_bytes(), None),
    ],
    ids=["silent", "short", "clipped", "normal"],
)
def test_real_quality_gate_before_acoustic_and_asr(content, code):
    provider = Provider()
    with (
        patch("app.services.analysis.score_file", return_value=report()) as score,
        TestClient(create_app(provider=provider)) as client,
    ):
        response = send(client, content=content, audio_processing="external_ai")
    assert response.status_code == 200
    assert response.json()["voice_assessment"]["error_code"] == code
    if code is None:
        assert provider.calls[0] == "asr"
        score.assert_awaited_once()
        assert all(not path.exists() for path in provider.paths)
        return
    assert response.json()["risk_level"] == "UNKNOWN"
    score.assert_not_awaited()
    assert not provider.calls


@pytest.mark.parametrize(
    "code,unexpected",
    [
        ("MODEL_ENV_UNAVAILABLE", False),
        ("MODEL_CHECKSUM_MISMATCH", False),
        ("MODEL_UNAVAILABLE", False),
        ("MODEL_TIMEOUT", False),
        ("MODEL_UNAVAILABLE", True),
    ],
)
def test_acoustic_failure_keeps_consented_asr(code, unexpected, passed_audio_check):
    provider = Provider()
    with (
        patch(
            "app.services.analysis.score_file",
            return_value=VoiceReport(error_code=code),
            side_effect=RuntimeError("private diagnostic") if unexpected else None,
        ),
        TestClient(create_app(provider=provider)) as client,
    ):
        response = send(client, audio_processing="external_ai")
    assert response.status_code == 200
    data = response.json()
    assert data["risk_level"] == "DANGEROUS" and data["status"] == "PARTIAL"
    assert data["voice_assessment"]["authenticity"] == "UNKNOWN"
    assert data["voice_assessment"]["error_code"] == code
    assert data["voice_assessment"]["duration_seconds"] == 3.0
    assert "private diagnostic" not in response.text
    assert provider.calls[0] == "asr"
    assert all(not path.exists() for path in provider.paths)


def test_acoustic_worker_does_not_block_asr(passed_audio_check):
    asr_active = asyncio.Event()

    class ConcurrentProvider(Provider):
        async def transcribe_audio(self, file, context):
            asr_active.set()
            return await super().transcribe_audio(file, context)

    async def score(path, _max_seconds):
        await asyncio.wait_for(asr_active.wait(), timeout=1)
        assert path.is_file()
        return report()

    provider = ConcurrentProvider()
    with (
        patch("app.services.analysis.score_file", side_effect=score),
        TestClient(create_app(provider=provider)) as client,
    ):
        response = send(client, audio_processing="external_ai")
    assert response.status_code == 200
    assert response.json()["risk_level"] == "DANGEROUS"
    assert all(not path.exists() for path in provider.paths)


def test_asr_timeout_preserves_acoustic_and_cleans_upload(passed_audio_check):
    class SlowProvider(Provider):
        cancelled = False

        async def transcribe_audio(self, file, context):
            self.paths.append(file.path)
            assert file.path.is_file()
            try:
                await asyncio.Event().wait()
            finally:
                self.cancelled = True

    def short_provider_timeout(request):
        context = _context(request)
        context.provider_timeout_seconds = 0.02
        return context

    provider = SlowProvider()
    with (
        patch("app.services.analysis.score_file", return_value=report()),
        patch("app.api.analysis._context", side_effect=short_provider_timeout),
        TestClient(create_app(provider=provider)) as client,
    ):
        response = send(client, audio_processing="external_ai")
    assert response.status_code == 200
    data = response.json()
    assert data["risk_level"] == "UNKNOWN"
    assert data["voice_assessment"]["segments"]
    assert provider.cancelled
    assert provider.paths and all(not path.exists() for path in provider.paths)


def test_cancellation_awaits_acoustic_and_asr_before_removing_upload(passed_audio_check):
    async def scenario():
        asr_started, acoustic_started = asyncio.Event(), asyncio.Event()
        cleaned = []

        class WaitingProvider(Provider):
            async def transcribe_audio(self, file, context):
                self.paths.append(file.path)
                asr_started.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    assert file.path.is_file()
                    cleaned.append("asr")

        async def score(path, _max_seconds):
            acoustic_started.set()
            try:
                await asyncio.Event().wait()
            finally:
                assert path.is_file()
                cleaned.append("acoustic")

        provider = WaitingProvider()
        context = AnalysisContext(
            mask_text=lambda text: text,
            extract_entities=lambda _: ExtractedEntities(),
            provider=provider,
            external_ai_allowed=True,
        )
        upload = UploadFile(
            io.BytesIO(wav_bytes()),
            filename="recording.wav",
            headers=Headers({"content-type": "audio/wav"}),
        )
        fields = AnalysisRequest(input_type="audio", audio_processing="external_ai")
        with patch("app.services.analysis.score_file", side_effect=score):
            async with asyncio.TaskGroup() as tasks:
                request = tasks.create_task(analyze_voice_request(fields, context, upload))
                await asyncio.wait_for(asr_started.wait(), timeout=3)
                await asyncio.wait_for(acoustic_started.wait(), timeout=3)
                request.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await request
        await upload.close()
        assert sorted(cleaned) == ["acoustic", "asr"]
        assert context.validated_file is None
        assert provider.paths and all(not path.exists() for path in provider.paths)

    asyncio.run(scenario())


@pytest.mark.parametrize("consent", ["true", "yes", "", "false"])
def test_consent_accepts_only_documented_literal(consent):
    with TestClient(create_app()) as client:
        assert send(client, audio_processing=consent).status_code == 422


def test_model_must_not_claim_vietnamese_validation_or_fabricate_preference():
    data = report().model_dump()
    for update in [
        {"vietnamese_validated": True},
        {"authenticity": "FAKE"},
        {"revision": "untrusted"},
        {"segments": []},
    ]:
        with pytest.raises(ValidationError):
            VoiceReport.model_validate({**data, **update})
    data["segments"][0]["model_preference"] = "BONAFIDE_LIKE"
    with pytest.raises(ValidationError):
        VoiceReport.model_validate(data)


@pytest.mark.parametrize(
    "data",
    [
        {"text": "invented words", "complete": True, "has_speech": False},
        {"text": None, "complete": True, "has_speech": True},
        {"text": "  ", "complete": True, "has_speech": True},
    ],
)
def test_asr_requires_actual_speech_and_nonempty_text(data):
    with pytest.raises(ValidationError):
        ExtractionResult.model_validate({**data, "analysis_mode": "REAL"})


@pytest.mark.parametrize(
    "suffix,content,code",
    [
        (".wav", b"", "INVALID_AUDIO_SIZE"),
        (".wav", b"https://private.invalid", "AUDIO_TYPE_MISMATCH"),
        (".ogg", b"OggS", "UNSUPPORTED_AUDIO"),
        (".mp3", wav_bytes(), "AUDIO_TYPE_MISMATCH"),
    ],
)
def test_rejects_wrong_types_before_decoder(tmp_path, suffix, content, code):
    path = tmp_path / ("input" + suffix)
    path.write_bytes(content)
    with pytest.raises(VoiceError, match=code):
        read_audio_bytes(path)


def test_symlink_input_rejected(tmp_path):
    original = tmp_path / "original.wav"
    original.write_bytes(wav_bytes())
    link = tmp_path / "link.wav"
    try:
        link.symlink_to(original)
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        pytest.skip("Windows account lacks the privilege to create a symlink fixture")
    with pytest.raises(VoiceError, match="AUDIO_UNREADABLE"):
        read_audio_bytes(link)


def test_oversized_input_rejected(tmp_path):
    original = tmp_path / "oversized.wav"
    with original.open("wb") as stream:
        stream.truncate(MAX_BYTES + 1)
    with pytest.raises(VoiceError, match="INVALID_AUDIO_SIZE"):
        read_audio_bytes(original)


def test_assets_are_pinned_and_weights_not_committed():
    from app.modules.voice_scam.assets import MANIFEST, ROOT, verified_asset

    assert len(MANIFEST["revision"]) == 40
    for key in ("vendor/aasist.py", "vendor/LICENSE", "vendor/NOTICE", "aasist_l.json"):
        assert verified_asset(key).is_file()
    assert ".models/" in (ROOT / ".gitignore").read_text()
    json.dumps(report().model_dump(), allow_nan=False)
