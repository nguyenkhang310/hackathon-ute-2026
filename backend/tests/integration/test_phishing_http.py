"""Offline HTTP wiring evidence. Mocks do not establish real ML/TI/AI accuracy."""

from __future__ import annotations

import asyncio
import json
import struct
import zlib
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from app import main
from app.api import analysis
from app.schemas.analysis import ExtractionResult
from app.services import phishing_pipeline as pipeline


def _prediction(probability: float = 0.05) -> dict[str, Any]:
    return {
        "status": "ok",
        "probability_phishing": probability,
        "threshold": 0.5,
        "predicted_phishing": probability >= 0.5,
        "model_id": "synthetic-test-v1",
    }


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("PHISHING_GEMINI_EXPLANATIONS", "false")
    monkeypatch.setattr(pipeline, "predict_local", lambda _: _prediction())

    async def no_match(_: str) -> dict[str, Any]:
        return {
            "status": "NO_MATCH",
            "provider": "synthetic-test",
            "checked_at": "2026-12-12T00:00:00Z",
            "threat_types": [],
            "limitations_vi": ["Fixture kiểm thử; không phải tra cứu thật."],
        }

    monkeypatch.setattr(pipeline, "lookup_threat", no_match)
    return main.create_app(load_environment=False, settings={})


def call(app, method: str = "POST", path: str = "/api/v1/analyze", **kwargs):
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(run())


def test_health_does_not_infer_or_claim_readiness(app, monkeypatch):
    def forbidden(_: str):
        pytest.fail("health must not infer")

    monkeypatch.setattr(pipeline, "predict_local", forbidden)
    response = call(app, "GET", "/api/v1/health")
    assert response.status_code == 200
    assert response.json()["capabilities"]["local_ml"] == "not_verified"
    # NK-V01 exposes optional uncalibrated audio; health still must not load/infer it.
    assert response.json()["capabilities"]["audio"] == "optional_local_unvalidated"


def test_complete_negative_url_assessment_reports_no_detected_risk(app):
    response = call(app, json={"input_type": "url", "url": "https://ordinary.example"})
    result = response.json()
    assert response.status_code == 200
    assert result["status"] == "ANALYZED"
    assert result["risk_level"] == "SAFE"
    assert result["signals"] == []
    assert "Chưa phát hiện rủi ro" in result["reasons_vi"][0]
    assert result["risk_score"] is None
    assert result["analysis_mode"] == "REAL"
    assert result["modules_run"] == ["phishing"]
    assert len(result["phishing_details"]["stages"]) == 4


@pytest.mark.parametrize("ti_status", ["UNAVAILABLE", "SKIPPED_SENSITIVE", "NOT_CONFIGURED"])
def test_clean_url_cannot_be_safe_when_threat_lookup_is_incomplete(app, monkeypatch, ti_status):
    async def incomplete(_: str):
        return {"status": ti_status}

    monkeypatch.setattr(pipeline, "lookup_threat", incomplete)
    result = call(app, json={"input_type": "url", "url": "https://ordinary.example"}).json()
    assert result["risk_level"] == "UNKNOWN" and result["status"] == "PARTIAL"
    assert result["signals"] == []


def test_clean_url_cannot_be_safe_without_model(app, monkeypatch):
    monkeypatch.setattr(pipeline, "predict_local", lambda _: {"status": "unavailable"})
    result = call(app, json={"input_type": "url", "url": "https://ordinary.example"}).json()
    assert result["risk_level"] == "UNKNOWN" and result["status"] == "PARTIAL"
    assert result["analysis_mode"] == "RULES_ONLY"


def test_url_persistence_failure_downgrades_clean_result(app):
    class BrokenRepository:
        async def save_analysis(self, *args):
            raise RuntimeError("private-database-secret")

    app.state.database_configured = True
    app.state.repository = BrokenRepository()
    response = call(app, json={"input_type": "url", "url": "https://ordinary.example"})
    assert response.json()["risk_level"] == "UNKNOWN"
    assert response.json()["status"] == "PARTIAL"
    assert "private-database-secret" not in response.text


@pytest.mark.parametrize(
    "payload",
    [
        {"input_type": "text", "text": "  "},
        {"input_type": "url", "url": "javascript:alert(1)"},
        {"input_type": "url", "url": "https://ordinary.example", "external_ai_allowed": True},
        {"input_type": "url", "url": "https://ordinary.example", "module_hint": "voice_scam"},
        {"input_type": "text", "text": 42},
        {"input_type": ["url"], "url": "https://ordinary.example"},
        {"input_type": "text", "text": "x" * 10_001},
    ],
)
def test_strict_invalid_inputs_do_not_echo_payload(app, payload):
    response = call(app, json=payload)
    assert response.status_code == 422
    assert set(response.json()) == {"error"}
    assert "input" not in response.json()["error"]
    assert "javascript:" not in response.text


def test_duplicate_json_rejected(app):
    response = call(
        app,
        content=b'{"input_type":"url","input_type":"text","text":"hello"}',
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422


def test_pii_and_url_path_removed_from_response_and_database(app):
    saved = []

    class Repository:
        async def save_analysis(self, case, signals, executions):
            saved.append((case, signals, executions))

    app.state.repository = Repository()
    app.state.database_configured = True
    response = call(
        app,
        json={
            "input_type": "text",
            "text": "SĐT 0912345678, OTP: 123456 https://user:secret@127.0.0.1/privateToken?token=keyX",
        },
    )
    assert response.status_code == 200
    assert response.json()["risk_level"] == "SUSPICIOUS"
    serialized = response.text + str(saved[0][0].entities_masked)
    for value in ("0912345678", "123456", "privateToken", "keyX", "user:secret"):
        assert value not in serialized
    assert response.json()["entities"]["urls"] == ["https://127.0.0.1"]
    assert all("privateToken" not in s.evidence_masked for s in saved[0][1])


def test_ml_positive_yields_suspicious_without_hard(app, monkeypatch):
    monkeypatch.setattr(pipeline, "predict_local", lambda _: _prediction(0.91))
    result = call(app, json={"input_type": "url", "url": "https://ordinary.example"}).json()
    assert result["risk_level"] == "SUSPICIOUS"
    assert result["phishing_details"]["ml"]["probability_phishing"] == 0.91
    assert all(not s["hard"] for s in result["signals"])


@pytest.mark.parametrize("label", ["token", "api_key", "secret", "Authorization"])
def test_rule_only_http_output_redacts_assigned_secrets(app, label):
    secret = "synthetic-private-value"
    response = call(
        app,
        json={
            "input_type": "text",
            "text": f"Gửi mã OTP cho tôi, {label}={secret} để xác minh.",
        },
    )
    result = response.json()
    assert response.status_code == 200
    assert result["analysis_mode"] == "RULES_ONLY"
    assert any(signal["code"] == "SA_OTP_REQUEST" for signal in result["signals"])
    assert secret not in response.text
    assert all(secret not in signal["evidence"] for signal in result["signals"])


@pytest.mark.parametrize("input_type", ["text", "image"])
@pytest.mark.parametrize("url", ["www.example.com/private-path", "example.com/private-path"])
def test_schemeless_public_domain_routes_text_and_ocr_to_phishing(
    app, monkeypatch, input_type, url
):
    text = f"Kiểm tra đường dẫn {url}?token=synthetic-private-query"
    seen_urls = []

    def predict(url):
        seen_urls.append(url)
        return _prediction()

    async def unreadable(*args):
        return ExtractionResult(
            complete=False,
            analysis_mode="RULES_ONLY",
            error_code="QR_UNREADABLE",
        )

    class Provider:
        async def extract_image_text(self, file, context):
            return {
                "text": text,
                "complete": True,
                "analysis_mode": "REAL",
                "limitations_vi": [],
                "error_code": None,
            }

        async def analyze_structured(self, task, content, schema, context):
            return {"assessment": "no_clear_signals", "signals": [], "limitations": []}

    monkeypatch.setattr(pipeline, "predict_local", predict)
    monkeypatch.setattr(analysis, "decode_qr", unreadable)
    app.state.provider = Provider()
    app.state.external_ai_allowed = True
    app.state.allow_external_media = True
    if input_type == "image":
        response = call(
            app,
            data={"input_type": "image"},
            files={"file": ("image.png", _tiny_png(), "image/png")},
        )
    else:
        response = call(app, json={"input_type": "text", "text": text})
    result = response.json()
    assert response.status_code == 200
    assert set(result["modules_run"]) == {"scam_assistant", "phishing"}
    assert len(seen_urls) == 1 and seen_urls[0].startswith("https://")
    assert result["entities"]["urls"] == [f"https://{url.split('/')[0]}"]
    assert "private-path" not in response.text
    assert "synthetic-private-query" not in response.text


@pytest.mark.parametrize("text", ["Email alice@example.com", "Phiên bản 1.2.3", "Tệp report.pdf"])
def test_email_version_and_filename_do_not_route_to_phishing(app, text):
    response = call(app, json={"input_type": "text", "text": text})
    result = response.json()
    assert response.status_code == 200
    assert result["modules_run"] == ["scam_assistant"]
    assert result["entities"]["urls"] == []
    assert "phishing_details" not in result


def test_ti_match_is_dangerous_but_never_hard(app, monkeypatch):
    async def match(_: str):
        return {"status": "MATCH", "provider": "synthetic-test", "threat_types": ["MALWARE"]}

    monkeypatch.setattr(pipeline, "lookup_threat", match)
    result = call(app, json={"input_type": "url", "url": "https://ordinary.example"}).json()
    assert result["risk_level"] == "DANGEROUS"
    assert result["signals"][-1]["source"] == "reputation"
    assert not result["signals"][-1]["hard"]


def test_ti_and_gemini_outage_retains_local_model(app, monkeypatch):
    async def unavailable(_: str):
        return {"status": "UNAVAILABLE"}

    class Provider:
        async def analyze_structured(self, *args):
            raise RuntimeError("private-secret must not escape")

    monkeypatch.setattr(pipeline, "lookup_threat", unavailable)
    monkeypatch.setattr(pipeline, "predict_local", lambda _: _prediction(0.9))
    monkeypatch.setenv("PHISHING_GEMINI_EXPLANATIONS", "true")
    app.state.provider = Provider()
    app.state.external_ai_allowed = True
    response = call(app, json={"input_type": "url", "url": "https://ordinary.example"})
    result = response.json()
    assert response.status_code == 200
    assert result["risk_level"] == "SUSPICIOUS"
    assert result["status"] == "PARTIAL"
    assert result["phishing_details"]["stages"][-1]["status"] == "unavailable"
    assert "private-secret" not in response.text


def test_unavailable_local_model_retains_rules(app, monkeypatch):
    monkeypatch.setattr(pipeline, "predict_local", lambda _: {"status": "unavailable"})
    result = call(app, json={"input_type": "url", "url": "https://127.0.0.1"}).json()
    assert result["risk_level"] == "SUSPICIOUS"
    assert result["analysis_mode"] == "RULES_ONLY"
    assert result["status"] == "PARTIAL"


@pytest.mark.parametrize("kind", ["audio", "voice", "video"])
def test_voice_formats_rejected(app, kind):
    assert call(app, json={"input_type": kind}).status_code == 415
    assert (
        call(
            app,
            data={"input_type": kind},
            files={
                "file": ("recording.wav", b"not-audio", "audio/wav"),
            },
        ).status_code
        == 415
    )


def _tiny_png() -> bytes:
    def chunk(kind: bytes, value: bytes) -> bytes:
        return (
            struct.pack(">I", len(value))
            + kind
            + value
            + struct.pack(">I", zlib.crc32(kind + value))
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\xff\xff"))
        + chunk(b"IEND", b"")
    )


def test_qr_multipart_binds_exact_file_and_cleans_it(app, monkeypatch):
    paths = []

    async def decode(file, context):
        assert context.get_validated_file(file.file_id) is file
        assert file.path.exists()
        paths.append(file.path)
        return ExtractionResult(
            text="https://127.0.0.1/tokenPath?token=hidden",
            complete=True,
            analysis_mode="RULES_ONLY",
        )

    monkeypatch.setattr(analysis, "decode_qr", decode)
    response = call(
        app,
        data={"input_type": "qr", "source": "web", "language": "vi"},
        files={"file": ("qr.png", _tiny_png(), "image/png")},
    )
    assert response.status_code == 200
    assert response.json()["risk_level"] == "SUSPICIOUS"
    assert "tokenPath" not in response.text and "hidden" not in response.text
    assert paths and not paths[0].exists()


def test_image_does_not_call_external_ocr_without_server_permission(app, monkeypatch):
    async def unreadable(*args):
        return ExtractionResult(
            complete=False, analysis_mode="RULES_ONLY", error_code="QR_UNREADABLE"
        )

    class Provider:
        async def extract_image_text(self, *args):
            pytest.fail("external media is off")

    monkeypatch.setattr(analysis, "decode_qr", unreadable)
    app.state.provider = Provider()
    result = call(
        app,
        data={"input_type": "image"},
        files={
            "file": ("image.png", _tiny_png(), "image/png"),
        },
    ).json()
    assert result["status"] == "NEED_REVIEW"
    assert result["risk_level"] == "UNKNOWN"


@pytest.mark.parametrize("complete", [True, False])
def test_permitted_ocr_routes_text_and_url_without_losing_hard_floor(app, monkeypatch, complete):
    """Real upload/transport/routing, synthetic OCR and model/TI responses."""
    paths, contexts, prompts = [], [], []

    async def unreadable(*args):
        return ExtractionResult(
            complete=False, analysis_mode="RULES_ONLY", error_code="QR_UNREADABLE"
        )

    class Provider:
        async def extract_image_text(self, file, context):
            assert context.get_validated_file(file.file_id) is file
            assert file.path.is_file()
            paths.append(file.path)
            contexts.append(context)
            context.budget.reserve_call()
            return {
                "text": (
                    "Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh tài khoản. "
                    "OTP: 123456. SĐT 0912345678. "
                    "https://private-user:private-password@ordinary.example/"
                    "private-path?token=private-url-token#private-fragment"
                ),
                "complete": complete,
                "analysis_mode": "REAL",
                # Provider-authored limits must not echo private input to the user.
                "limitations_vi": ["private-provider-detail"],
                "error_code": None,
            }

        async def analyze_structured(self, task, content, schema, context):
            assert task == "analyze_scam"
            contexts.append(context)
            prompts.append(content)
            context.budget.reserve_call()
            # A model's negative output cannot erase the deterministic OTP rule.
            return {"assessment": "no_clear_signals", "signals": [], "limitations": []}

    monkeypatch.setattr(analysis, "decode_qr", unreadable)
    app.state.provider = Provider()
    app.state.external_ai_allowed = True
    app.state.allow_external_media = True
    response = call(
        app,
        data={"input_type": "image", "source": "web", "language": "vi"},
        files={"file": ("screenshot.png", _tiny_png(), "image/png")},
    )
    result = response.json()
    assert response.status_code == 200
    assert result["category"] == "MULTI"
    assert set(result["modules_run"]) == {"scam_assistant", "phishing"}
    assert result["risk_level"] == "DANGEROUS"
    assert result["status"] == ("ANALYZED" if complete else "PARTIAL")
    assert result["analysis_mode"] == "REAL"
    assert result["entities"]["urls"] == ["https://ordinary.example"]
    otp = next(signal for signal in result["signals"] if signal["code"] == "SA_OTP_REQUEST")
    assert otp["hard"] and otp["source"] == "rule"
    assert result["phishing_details"]["ml"]["predicted_phishing"] is False
    assert len(prompts) == 1 and "gửi mã OTP" in prompts[0]
    assert len(contexts) == 2 and contexts[0] is contexts[1]
    assert contexts[0].budget.calls_used == 2
    assert contexts[0].validated_file is None
    assert paths and all(not path.exists() for path in paths)
    visible = response.text + str(prompts)
    for secret in (
        "123456", "0912345678", "private-user", "private-password", "private-path",
        "private-url-token", "private-fragment", "private-provider-detail",
    ):
        assert secret not in visible


@pytest.mark.parametrize("typed_context", [False, True])
def test_ocr_failure_does_not_invent_text_and_keeps_typed_evidence(
    app, monkeypatch, typed_context
):
    paths, prompts = [], []

    async def unreadable(*args):
        return ExtractionResult(
            complete=False, analysis_mode="RULES_ONLY", error_code="QR_UNREADABLE"
        )

    class Provider:
        async def extract_image_text(self, file, context):
            assert context.get_validated_file(file.file_id) is file
            paths.append(file.path)
            context.budget.reserve_call()
            raise RuntimeError("private-ocr-error")

        async def analyze_structured(self, task, content, schema, context):
            prompts.append(content)
            context.budget.reserve_call()
            return {"assessment": "no_clear_signals", "signals": [], "limitations": []}

    monkeypatch.setattr(analysis, "decode_qr", unreadable)
    app.state.provider = Provider()
    app.state.external_ai_allowed = True
    app.state.allow_external_media = True
    fields = {"input_type": "image"}
    if typed_context:
        fields["text"] = "Gửi mã OTP cho tôi. https://ordinary.example/?token=private-typed-token"
    response = call(
        app,
        data=fields,
        files={"file": ("screenshot.png", _tiny_png(), "image/png")},
    )
    result = response.json()
    assert response.status_code == 200
    assert result["status"] == ("PARTIAL" if typed_context else "NEED_REVIEW")
    assert result["risk_level"] == ("DANGEROUS" if typed_context else "UNKNOWN")
    assert len(prompts) == int(typed_context)
    assert bool(result.get("phishing_details")) is typed_context
    assert all(item["status"] != "SUCCEEDED" for item in result["module_statuses"])
    if not typed_context:
        assert result["signals"] == [] and result["entities"]["urls"] == []
    assert "private-ocr-error" not in response.text
    assert "private-typed-token" not in response.text + str(prompts)
    assert paths and all(not path.exists() for path in paths)


def test_partial_benign_ocr_cannot_become_safe_after_successful_semantic_analysis(app, monkeypatch):
    paths = []

    async def unreadable(*args):
        return ExtractionResult(
            complete=False, analysis_mode="RULES_ONLY", error_code="QR_UNREADABLE"
        )

    class Provider:
        async def extract_image_text(self, file, context):
            paths.append(file.path)
            return {
                "text": "Chiều nay mình hẹn nhau uống cà phê nhé.",
                "complete": False,
                "analysis_mode": "REAL",
                "limitations_vi": [],
                "error_code": None,
            }

        async def analyze_structured(self, task, content, schema, context):
            return {"assessment": "no_clear_signals", "signals": [], "limitations": []}

    monkeypatch.setattr(analysis, "decode_qr", unreadable)
    app.state.provider = Provider()
    app.state.external_ai_allowed = True
    app.state.allow_external_media = True
    response = call(
        app,
        data={"input_type": "image"},
        files={"file": ("cropped.png", _tiny_png(), "image/png")},
    )
    result = response.json()
    assert response.status_code == 200
    assert result["status"] == "PARTIAL" and result["risk_level"] == "UNKNOWN"
    assert result["modules_run"] == ["scam_assistant"]
    assert result["signals"] == []
    assert result["module_statuses"][0]["status"] == "PARTIAL"
    assert paths and all(not path.exists() for path in paths)


@pytest.mark.parametrize("url_count", [33, 100, 101])
def test_many_ocr_urls_keep_http_result_and_late_hard_rule(app, monkeypatch, url_count):
    """Real multipart/parsers/modules, fake OCR/ML/TI; never calls an external service."""
    paths = []

    async def unreadable(*args):
        return ExtractionResult(
            complete=False, analysis_mode="RULES_ONLY", error_code="QR_UNREADABLE"
        )

    class Provider:
        async def extract_image_text(self, file, context):
            paths.append(file.path)
            context.budget.reserve_call()
            return {
                "text": "Vietcombank đăng nhập " + " ".join(
                    f"https://site{i}.example.com/?token=OCR_PRIVATE_TOKEN"
                    for i in range(url_count)
                ) + " Gửi mã OTP cho tôi để xác minh.",
                "complete": True,
                "analysis_mode": "REAL",
                "limitations_vi": [],
                "error_code": None,
            }

        async def analyze_structured(self, task, content, schema, context):
            context.budget.reserve_call()
            return {"assessment": "no_clear_signals", "signals": [], "limitations": []}

    monkeypatch.setattr(analysis, "decode_qr", unreadable)
    app.state.provider = Provider()
    app.state.external_ai_allowed = True
    app.state.allow_external_media = True
    response = call(
        app,
        data={"input_type": "image", "text": "https://caption.example.net/"},
        files={"file": ("many-links.png", _tiny_png(), "image/png")},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "PARTIAL"
    assert result["risk_level"] == "DANGEROUS"
    assert result["category"] == "MULTI"
    assert set(result["modules_run"]) == {"scam_assistant", "phishing"}
    otp = next(s for s in result["signals"] if s["code"] == "SA_OTP_REQUEST")
    assert otp["hard"] and otp["source"] == "rule"
    assert len(result["entities"]["urls"]) <= 10
    assert "OCR_PRIVATE_TOKEN" not in response.text
    assert "visual_assessment" not in result
    if url_count > 100:
        assert any("quá nhiều URL" in limit for limit in result["limitations_vi"])
    assert paths and all(not path.exists() for path in paths)


@pytest.mark.parametrize("kind", ["image", "qr"])
@pytest.mark.parametrize("decoded", [False, True])
def test_typed_otp_and_url_keep_assistant_hard_floor_when_ocr_is_off(
    app, monkeypatch, kind, decoded
):
    paths = []
    ocr = AsyncMock()
    prompts = []

    class Provider:
        extract_image_text = ocr

        async def analyze_structured(self, task, content, schema, context):
            prompts.append(content)
            raise RuntimeError("synthetic semantic outage")

    async def decode(file, context):
        assert context.get_validated_file(file.file_id) is file
        paths.append(file.path)
        return ExtractionResult(
            text="https://ordinary.example/encoded?token=private-qr-token" if decoded else None,
            complete=decoded,
            analysis_mode="RULES_ONLY",
            error_code=None if decoded else "QR_UNREADABLE",
        )

    monkeypatch.setattr(analysis, "decode_qr", decode)
    app.state.provider = Provider()
    app.state.allow_external_media = False
    response = call(
        app,
        data={
            "input_type": kind,
            "text": (
                "Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh tài khoản. "
                "https://ordinary.example/typed?token=private-typed-token"
            ),
        },
        files={"file": ("image.png", _tiny_png(), "image/png")},
    )
    result = response.json()
    assert response.status_code == 200
    assert result["risk_level"] == "DANGEROUS"
    assert set(result["modules_run"]) == {"scam_assistant", "phishing"}
    assert any(signal["hard"] for signal in result["signals"])
    assert "private-typed-token" not in response.text + str(prompts)
    assert "private-qr-token" not in response.text + str(prompts)
    assert paths and all(not path.exists() for path in paths)
    ocr.assert_not_awaited()


def test_database_failure_keeps_detection(app):
    class BrokenRepository:
        async def save_analysis(self, *args):
            raise RuntimeError("DSN=private-secret")

    app.state.database_configured = True
    app.state.repository = BrokenRepository()
    response = call(app, json={"input_type": "url", "url": "http://127.0.0.1"})
    result = response.json()
    assert result["risk_level"] == "SUSPICIOUS"
    assert result["status"] == "PARTIAL"
    assert any("PERSISTENCE_UNAVAILABLE" in v for v in result["limitations_vi"])
    assert "private-secret" not in response.text


def test_database_failure_downgrades_complete_safe_text_to_unknown(app):
    class Provider:
        async def analyze_structured(self, task, content, schema, context):
            context.budget.reserve_call()
            return {"assessment": "no_clear_signals", "signals": [], "limitations": []}

    class BrokenRepository:
        async def save_analysis(self, *args):
            raise RuntimeError("DSN=private-database-secret")

    app.state.provider = Provider()
    app.state.external_ai_allowed = True
    payload = {"input_type": "text", "text": "Chiều nay mình hẹn nhau uống cà phê nhé."}
    complete = call(app, json=payload)
    assert complete.status_code == 200
    assert complete.json()["status"] == "ANALYZED"
    assert complete.json()["risk_level"] == "SAFE"

    app.state.database_configured = True
    app.state.repository = BrokenRepository()
    response = call(app, json=payload)
    result = response.json()
    assert response.status_code == 200
    assert result["status"] == "PARTIAL" and result["risk_level"] == "UNKNOWN"
    assert any("PERSISTENCE_UNAVAILABLE" in value for value in result["limitations_vi"])
    assert "private-database-secret" not in response.text


def test_rate_limit_ignores_spoofed_forwarded_ip(monkeypatch):
    app = main.create_app(load_environment=False, settings={}, rate_limit=1)
    first = call(app, json={"input_type": "text", "text": "hello"})
    second = call(
        app,
        json={"input_type": "text", "text": "hello"},
        headers={"x-forwarded-for": "203.0.113.99"},
    )
    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["retry-after"] == "60"
    assert call(app, "GET", "/api/v1/health").status_code == 200


def test_chunked_body_limit_without_content_length(app, monkeypatch):
    monkeypatch.setattr(main, "MAX_BODY_BYTES", 100)

    async def stream():
        yield b"a" * 60
        yield b"b" * 60

    response = call(app, content=stream(), headers={"content-type": "application/json"})
    assert response.status_code == 413


def test_url_limit_and_model_output_validation(app, monkeypatch):
    monkeypatch.setattr(
        pipeline,
        "predict_local",
        lambda _: {
            **_prediction(),
            "probability_phishing": float("nan"),
        },
    )
    result = call(
        app,
        json={
            "input_type": "text",
            "text": " ".join(f"https://host{i}.example" for i in range(12)),
        },
    ).json()
    assert result["status"] == "PARTIAL"
    assert len(result["entities"]["urls"]) == 10
    assert result["phishing_details"]["ml"]["probability_phishing"] is None
    assert result["risk_level"] == "UNKNOWN"


def test_job_binds_existing_detector_without_external_calls(app):
    result = call(
        app, json={"input_type": "job", "text": "Tuyển nhân viên làm việc tại nhà."}
    ).json()
    assert result["category"] == "JOB_SCAM"
    assert result["modules_run"] == ["job_scam"]
    assert result["risk_level"] != "SAFE"
    assert result["status"] == "NEED_REVIEW"
    assert "phishing_details" not in result


def test_job_exception_keeps_phishing_evidence_and_reports_incomplete_module(app, monkeypatch):
    from app.modules.job_scam.service import JobScamModule

    failing_job = AsyncMock(side_effect=RuntimeError("private-job-secret"))
    monkeypatch.setattr(JobScamModule, "assess", failing_job)
    monkeypatch.setattr(pipeline, "predict_local", lambda _: _prediction(0.91))
    response = call(
        app,
        json={
            "input_type": "job",
            "text": "Tuyển nhân viên: https://ordinary.example/path?token=private-job-token",
        },
    )
    result = response.json()
    assert response.status_code == 200
    assert result["risk_level"] == "SUSPICIOUS" and result["status"] == "PARTIAL"
    assert set(result["modules_run"]) == {"job_scam", "phishing"}
    assert "URL_ML_PHISHING" in {signal["code"] for signal in result["signals"]}
    job_status = next(item for item in result["module_statuses"] if item["module"] == "job_scam")
    assert job_status["status"] == "PARTIAL" and job_status["error_code"] == "MODULE_FAILED"
    assert result["phishing_details"]["ml"]["probability_phishing"] == 0.91
    assert "private-job-secret" not in response.text
    assert "private-job-token" not in response.text
    # Full run, then one rules-only retry (services.analysis.job_result); both failed here.
    assert failing_job.await_count == 2


def test_gemini_cannot_return_risk_fields_or_receive_url(app, monkeypatch):
    prompts = []

    class Provider:
        async def analyze_structured(self, task, content, schema, context):
            prompts.append(json.loads(content))
            return {"explanation_vi": "Nội dung có dấu hiệu cần kiểm tra.", "risk_level": "SAFE"}

    monkeypatch.setenv("PHISHING_GEMINI_EXPLANATIONS", "true")
    app.state.provider = Provider()
    app.state.external_ai_allowed = True
    result = call(app, json={"input_type": "url", "url": "https://user:pw@127.0.0.1/token"}).json()
    assert result["risk_level"] == "SUSPICIOUS"
    assert "explanation_vi" not in result["phishing_details"]
    assert "127.0.0.1" not in json.dumps(prompts)
    assert "token" not in json.dumps(prompts)


@pytest.mark.parametrize("grounded", [False, True])
def test_gemini_explanation_must_match_backend_catalog(app, monkeypatch, grounded):
    calls = []
    invented = "Google xác nhận URL nằm trong blacklist lừa đảo."

    class Provider:
        async def analyze_structured(self, task, content, schema, context):
            options = schema.model_json_schema()["properties"]["explanation_vi"]["enum"]
            assert options and invented not in options
            assert task == "explain_evidence"
            calls.append((json.loads(content), options))
            # This free-form sentence passes the base string schema, but it has
            # no evidence behind it and must fail the server membership check.
            return {"explanation_vi": options[0] if grounded else invented}

    monkeypatch.setenv("PHISHING_GEMINI_EXPLANATIONS", "true")
    app.state.provider = Provider()
    app.state.external_ai_allowed = True
    response = call(app, json={"input_type": "url", "url": "https://127.0.0.1/private?token=x"})
    result = response.json()
    assert response.status_code == 200 and result["risk_level"] == "SUSPICIOUS"
    details = result["phishing_details"]
    assert len(calls) == 1
    assert "127.0.0.1" not in json.dumps(calls) and "token" not in json.dumps(calls)
    if grounded:
        assert details["explanation_vi"] == calls[0][1][0]
        assert details["stages"][-1]["status"] == "ok"
    else:
        assert "explanation_vi" not in details and invented not in response.text
        assert details["stages"][-1]["status"] == "unavailable"


def test_admission_bounds_concurrent_bodies_before_reading_fifth():
    async def run():
        first_four_reading = asyncio.Event()
        release_reads = asyncio.Event()
        reads = []

        async def downstream(scope, receive, send):
            assert await receive() == {"type": "http.request", "body": b"x", "more_body": False}
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        guarded = main.RequestGuards(downstream)
        scope = {
            "type": "http",
            "path": "/api/v1/analyze",
            "method": "POST",
            "client": ("127.0.0.1", 1234),
            "headers": [],
        }

        async def request(index):
            output = []

            async def receive():
                reads.append(index)
                if len(reads) == 4:
                    first_four_reading.set()
                await release_reads.wait()
                return {"type": "http.request", "body": b"x", "more_body": False}

            async def send(message):
                output.append(message)

            await guarded(scope, receive, send)
            return output

        active = [asyncio.create_task(request(i)) for i in range(4)]
        await asyncio.wait_for(first_four_reading.wait(), timeout=1)
        fifth = await request(4)
        assert fifth[0]["status"] == 503
        assert reads == [0, 1, 2, 3]
        release_reads.set()
        completed = await asyncio.gather(*active)
        assert all(output[0]["status"] == 200 for output in completed)
        assert guarded.upload_slots._value == 4

    asyncio.run(run())


def test_default_lifespan_never_constructs_external_services(app):
    async def run():
        async with app.router.lifespan_context(app):
            assert app.state.provider is None
            assert app.state.repository is None

    asyncio.run(run())


def test_multiple_uploads_are_invalid_instead_of_internal_error(app):
    response = call(
        app,
        data={"input_type": "qr"},
        files=[
            ("file", ("one.png", _tiny_png(), "image/png")),
            ("other", ("two.png", _tiny_png(), "image/png")),
        ],
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"
