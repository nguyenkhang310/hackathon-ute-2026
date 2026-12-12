import asyncio
import io
import json
import wave
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import create_app
from app.modules.voice_scam import worker
from app.modules.voice_scam.contracts import VoiceReport
from app.modules.voice_scam.local import MAX_BYTES, VoiceError, read_audio_bytes
from app.schemas.analysis import ExtractionResult
from app.services.context import AnalysisFailure

OTP = "Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh tài khoản."


def wav_bytes():
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x00\x01" * 48000)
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
    def __init__(self, text=OTP, fail=False):
        self.text, self.fail, self.calls, self.paths = text, fail, [], []

    async def transcribe_audio(self, file, context):
        assert context.validated_file is file and context.external_ai_allowed
        self.paths.append(file.path)
        self.calls.append("asr")
        context.budget.reserve_call()
        if self.fail:
            raise AnalysisFailure("PROVIDER_UNAVAILABLE")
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


def send(client, **fields):
    return client.post(
        "/api/v1/analyze",
        data={"input_type": "audio", **fields},
        files={"file": ("recording.wav", wav_bytes(), "audio/wav")},
    )


def test_local_default_never_calls_external_provider_and_never_claims_safe():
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


def test_server_can_disable_external_audio_despite_request_consent():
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
    "text,fail", [(OTP, False), ("Chiều nay gặp nhau nhé.", False), (None, False), (OTP, True)]
)
def test_consented_asr_rules_failure_cleanup_and_no_safe(text, fail):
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


@pytest.mark.parametrize("code", ["SILENT_OR_TOO_QUIET", "AUDIO_TOO_SHORT", "MODEL_TIMEOUT"])
def test_bad_quality_or_model_failure_never_reaches_asr(code):
    provider = Provider()
    with patch("app.services.analysis.score_file", return_value=VoiceReport(error_code=code)):
        with TestClient(create_app(provider=provider)) as client:
            response = send(client, audio_processing="external_ai")
    assert response.json()["risk_level"] == "UNKNOWN"
    assert not provider.calls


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


def test_symlink_and_oversized_input_rejected(tmp_path):
    original = tmp_path / "original.wav"
    original.write_bytes(wav_bytes())
    link = tmp_path / "link.wav"
    link.symlink_to(original)
    with pytest.raises(VoiceError, match="AUDIO_UNREADABLE"):
        read_audio_bytes(link)
    with original.open("wb") as stream:
        stream.truncate(MAX_BYTES + 1)
    with pytest.raises(VoiceError, match="INVALID_AUDIO_SIZE"):
        read_audio_bytes(original)


def test_worker_unavailable_and_timeout_reaps_child(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "ROOT", tmp_path / "backend/app/modules/voice_scam")
    unavailable = asyncio.run(worker.score_file(Path("unused.wav")))
    assert unavailable.error_code == "MODEL_ENV_UNAVAILABLE"
    python = worker.ROOT / ".venv/bin/python"
    python.parent.mkdir(parents=True)
    python.touch()

    class Child:
        pid = 123456789
        returncode = None
        killed = False

        async def communicate(self):
            await asyncio.sleep(10)

        def kill(self):
            self.killed = True

        async def wait(self):
            self.returncode = -9

    child = Child()

    def kill_group(pid, sig):
        assert pid == child.pid and sig == worker.signal.SIGKILL
        child.kill()

    monkeypatch.setattr(worker.os, "killpg", kill_group)

    async def spawn(*args, **kwargs):
        assert "GEMINI_API_KEY" not in kwargs["env"]
        assert kwargs["start_new_session"] is True
        return child

    monkeypatch.setattr(worker.asyncio, "create_subprocess_exec", spawn)
    timed_out = asyncio.run(worker.score_file(Path("unused.wav"), max_seconds=0.001))
    assert timed_out.error_code == "MODEL_TIMEOUT" and child.killed
    assert child.returncode == -9


def test_assets_are_pinned_and_weights_not_committed():
    from app.modules.voice_scam.assets import MANIFEST, ROOT, verified_asset

    assert len(MANIFEST["revision"]) == 40
    for key in ("vendor/aasist.py", "vendor/LICENSE", "vendor/NOTICE", "aasist_l.json"):
        assert verified_asset(key).is_file()
    assert ".models/" in (ROOT / ".gitignore").read_text()
    json.dumps(report().model_dump(), allow_nan=False)
