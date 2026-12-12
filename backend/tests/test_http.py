"""Local API integration: offline fake provider, real upload/context/schema boundaries."""

import asyncio
import io
import json
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from app.main import MAX_BODY, create_app
from app.schemas.analysis import ExtractionResult
from app.services import phishing_pipeline as pipeline
from app.services.ai_provider.provider import GeminiProvider
from app.services.ai_provider.vision import image_bytes
from app.services.context import AnalysisContext, AnalysisFailure
from app.services.media import validated_media
from app.services.preprocessing.files import FileLimits
from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import extract_entities

OTP = "Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh tài khoản."


@pytest.fixture(autouse=True)
def offline_phishing(monkeypatch):
    """Exercise real routing/rules while isolating model files and external services."""
    monkeypatch.setenv("PHISHING_GEMINI_EXPLANATIONS", "false")
    monkeypatch.setattr(
        pipeline,
        "predict_local",
        lambda _: {
            "status": "ok",
            "probability_phishing": 0.05,
            "threshold": 0.5,
            "predicted_phishing": False,
            "model_id": "synthetic-http-test",
        },
    )

    async def not_configured(_):
        return {"status": "NOT_CONFIGURED"}

    monkeypatch.setattr(pipeline, "lookup_threat", not_configured)


def png():
    output = io.BytesIO()
    info = PngImagePlugin.PngInfo()
    info.add_text("private-note", "synthetic private metadata")
    Image.new("RGB", (200, 100), "white").save(output, format="PNG", pnginfo=info)
    return output.getvalue()


class FakeProvider:
    def __init__(self, *, fail=False, complete=True):
        self.fail, self.complete = fail, complete
        self.files, self.contexts, self.contents = [], [], []

    async def analyze_structured(self, task, content, response_schema, context):
        context.budget.reserve_call()
        self.contexts.append(context)
        self.contents.append(content)
        if self.fail:
            raise AnalysisFailure("PROVIDER_UNAVAILABLE")
        return {"assessment": "no_clear_signals", "signals": [], "limitations": []}

    async def extract_image_text(self, file, context):
        assert context.validated_file is file and file.path.is_file()
        self.files.append(file.path)
        self.contexts.append(context)
        context.budget.reserve_call()
        if self.fail:
            raise AnalysisFailure("PROVIDER_UNAVAILABLE")
        return ExtractionResult(
            text=OTP if self.complete else None, complete=self.complete, analysis_mode="REAL"
        )


def send(client, text=OTP, **fields):
    return client.post("/api/v1/analyze", json={"input_type": "text", "text": text, **fields})


def test_health_is_liveness_without_provider_calls():
    provider = FakeProvider()
    with TestClient(create_app(provider=provider)) as client:
        assert client.get("/api/v1/health").json()["status"] == "ok"
    assert not provider.contexts


def test_text_uses_shared_context_masks_output_and_keeps_hard_floor():
    provider = FakeProvider()
    with TestClient(create_app(provider=provider)) as client:
        response = send(client, OTP + " Số điện thoại 0901234567.")
    data = response.json()
    assert response.status_code == 200
    assert data["analysis_mode"] == "REAL" and data["risk_level"] == "DANGEROUS"
    assert data["status"] == "ANALYZED"
    assert data["modules_run"] == ["scam_assistant"] and data["risk_score"] is None
    assert "0901234567" not in response.text
    assert "0901234567" not in provider.contents[0]
    assert provider.contexts[0].budget.calls_used == 1
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("provider", [None, FakeProvider(fail=True)])
def test_provider_failure_keeps_rule_warnings_and_never_returns_safe(provider):
    with TestClient(create_app(provider=provider)) as client:
        danger = send(client).json()
        plain = send(client, "Chiều nay mình hẹn nhau uống cà phê nhé.").json()
    assert danger["risk_level"] == "DANGEROUS" and danger["status"] == "PARTIAL"
    assert plain["risk_level"] == "UNKNOWN" and plain["status"] == "NEED_REVIEW"


def test_safe_requires_complete_and_url_routes_to_phishing_without_claiming_safe():
    with TestClient(create_app(provider=FakeProvider())) as client:
        plain = send(client, "Chiều nay mình hẹn nhau uống cà phê nhé.").json()
        url = send(client, "Đây là địa chỉ https://example.invalid/hello").json()
    assert plain["status"] == "ANALYZED" and plain["risk_level"] == "SAFE"
    assert url["risk_level"] == "UNKNOWN" and url["status"] == "PARTIAL"
    assert set(url["modules_run"]) == {"scam_assistant", "phishing"}
    assert url["phishing_details"]["threat_intelligence"]["status"] == "NOT_CONFIGURED"


def test_hard_scam_with_url_keeps_dangerous_without_positive_phishing_evidence():
    provider = FakeProvider()
    with TestClient(create_app(provider=provider)) as client:
        response = send(client, OTP + " https://example.invalid/path?token=private-url-token")
    data = response.json()
    assert response.status_code == 200
    assert data["risk_level"] == "DANGEROUS" and data["status"] == "PARTIAL"
    assert set(data["modules_run"]) == {"scam_assistant", "phishing"}
    assert any(signal["hard"] for signal in data["signals"])
    assert data["risk_score"] is None
    assert "private-url-token" not in response.text
    assert "private-url-token" not in str(provider.contents)


def test_image_url_runs_phishing_keeps_budget_and_masks_private_url():
    class URLProvider(FakeProvider):
        async def extract_image_text(self, file, context):
            await super().extract_image_text(file, context)
            return ExtractionResult(
                text=OTP + " https://example.invalid/path?token=private-image-token",
                complete=True,
                analysis_mode="REAL",
            )

    provider = URLProvider()
    with TestClient(create_app(provider=provider)) as client:
        response = client.post(
            "/api/v1/analyze",
            data={"input_type": "image"},
            files={"file": ("message.png", png(), "image/png")},
        )
    data = response.json()
    assert response.status_code == 200
    assert set(data["modules_run"]) == {"scam_assistant", "phishing"}
    assert data["risk_level"] == "DANGEROUS"
    assert provider.contexts[0] is provider.contexts[1]
    assert provider.contexts[0].budget.calls_used == 2
    assert all(not path.exists() for path in provider.files)
    assert all(context.validated_file is None for context in provider.contexts)
    assert "private-image-token" not in response.text
    assert "private-image-token" not in str(provider.contents)


def test_unreadable_job_image_without_typed_context_returns_review_and_cleans_file():
    provider = FakeProvider(complete=False)
    with TestClient(create_app(provider=provider)) as client:
        response = client.post(
            "/api/v1/analyze",
            data={"input_type": "image", "module_hint": "job_scam"},
            files={"file": ("message.png", png(), "image/png")},
        )
    result = response.json()
    assert response.status_code == 200
    assert result["risk_level"] == "UNKNOWN" and result["status"] == "NEED_REVIEW"
    assert set(result["modules_run"]) == {"scam_assistant", "job_scam"}
    assert result["signals"] == []
    assert result["entities"]["urls"] == []
    assert all(item["status"] == "PARTIAL" for item in result["module_statuses"])
    assert provider.contents == []
    assert provider.contexts[0].budget.calls_used == 1
    assert provider.files and all(not path.exists() for path in provider.files)
    assert all(context.validated_file is None for context in provider.contexts)


@pytest.mark.parametrize("fail,complete", [(False, True), (True, True), (False, False)])
def test_image_uses_same_budget_deletes_file_and_handles_unreadable(fail, complete):
    provider = FakeProvider(fail=fail, complete=complete)
    with TestClient(create_app(provider=provider)) as client:
        response = client.post(
            "/api/v1/analyze",
            data={"input_type": "image"},
            files={"file": ("message.png", png(), "image/png")},
        )
    assert response.status_code == 200
    data = response.json()
    assert provider.files and all(not path.exists() for path in provider.files)
    assert all(context.validated_file is None for context in provider.contexts)
    if not fail and complete:
        assert data["risk_level"] == "DANGEROUS"
        assert provider.contexts[0] is provider.contexts[1]
        assert provider.contexts[0].budget.calls_used == 2
    else:
        assert data["risk_level"] == "UNKNOWN" and data["status"] == "NEED_REVIEW"


@pytest.mark.parametrize(
    "failure,expected_code,cause_words",
    [
        ("disabled", "PROVIDER_UNAVAILABLE", ("đang tắt",)),
        ("missing", "PROVIDER_UNAVAILABLE", ("chưa sẵn sàng", "chưa có", "chưa khả dụng")),
        (
            "unavailable",
            "PROVIDER_UNAVAILABLE",
            ("chưa sẵn sàng", "không khả dụng", "chưa khả dụng"),
        ),
        ("timeout", "PROVIDER_TIMEOUT", ("quá thời gian", "hết thời gian")),
        ("budget", "BUDGET_EXCEEDED", ("giới hạn", "ngân sách", "lượt")),
        ("unreadable", "EXTRACTION_FAILED", ("đủ rõ", "không đọc được", "chưa đọc được")),
    ],
)
def test_image_failure_explains_ocr_gap_and_next_step(failure, expected_code, cause_words):
    class FailedOCR(FakeProvider):
        async def extract_image_text(self, file, context):
            result = await super().extract_image_text(file, context)
            if failure == "timeout":
                raise TimeoutError
            if failure == "budget":
                raise AnalysisFailure("BUDGET_EXCEEDED")
            return result

    provider = (
        None if failure == "missing" else FailedOCR(fail=failure == "unavailable", complete=False)
    )
    settings = {"ALLOW_EXTERNAL_MEDIA": "false" if failure == "disabled" else "true"}
    with TestClient(
        create_app(provider=provider, load_environment=False, settings=settings)
    ) as client:
        response = client.post(
            "/api/v1/analyze",
            data={"input_type": "image"},
            files={"file": ("receipt.png", png(), "image/png")},
        )
    data = response.json()
    assert response.status_code == 200
    assert data["risk_level"] == "UNKNOWN" and data["status"] == "NEED_REVIEW"
    assert data["signals"] == [] and data.get("receipt_assessment") is None
    reasons = " ".join(data["reasons_vi"]).casefold()
    advice = " ".join(data["recommendations_vi"]).casefold()
    assert "ảnh" in reasons and any(word in reasons for word in cause_words)
    assert any(word in advice for word in ("nhập", "chụp", "thử lại"))
    if failure == "disabled":
        assert "bật" in advice
    assert len(data["reasons_vi"]) <= 3 and len(data["recommendations_vi"]) <= 3
    assert data["module_statuses"] and all(
        status["status"] == "PARTIAL" and status["error_code"] == expected_code
        for status in data["module_statuses"]
    )
    if provider is not None:
        if failure == "disabled":
            assert not provider.contexts and not provider.files
        else:
            assert provider.files and all(not path.exists() for path in provider.files)
            assert all(context.validated_file is None for context in provider.contexts)
            assert provider.contexts[0].budget.calls_used == 1


def test_unreadable_image_with_otp_caption_keeps_hard_warning_and_explains_image_gap():
    provider = FakeProvider(complete=False)
    with TestClient(create_app(provider=provider, load_environment=False, settings={})) as client:
        response = client.post(
            "/api/v1/analyze",
            data={"input_type": "image", "text": OTP},
            files={"file": ("message.png", png(), "image/png")},
        )
    data = response.json()
    assert response.status_code == 200
    assert data["risk_level"] == "DANGEROUS" and data["status"] == "PARTIAL"
    assert any(signal["hard"] and signal["code"] == "SA_OTP_REQUEST" for signal in data["signals"])
    assert any("otp" in reason.casefold() for reason in data["reasons_vi"])
    assert any("ảnh" in reason and "chưa đọc" in reason.casefold() for reason in data["reasons_vi"])
    assert any(
        "nhập" in item.casefold() or "chụp" in item.casefold()
        for item in data["recommendations_vi"]
    )
    assert len(data["reasons_vi"]) <= 3 and len(data["recommendations_vi"]) <= 3
    assert any("lời nhập" in limitation for limitation in data["limitations_vi"])
    assert provider.files and all(not path.exists() for path in provider.files)


@pytest.mark.parametrize(
    "payload",
    [
        {"input_type": "text", "text": ""},
        {"input_type": "text", "text": " "},
        {"input_type": "text", "text": "a" * 10001},
        {"input_type": "text", "text": OTP, "hard": True},
        {"input_type": "text", "text": OTP, "module_hint": "voice_scam"},
        {"input_type": "image"},
        {"input_type": "url", "url": "file:///etc/passwd"},
        {"input_type": "url", "url": "https://[bad"},
    ],
)
def test_invalid_input_never_echoes_payload(payload):
    with TestClient(create_app()) as client:
        response = client.post("/api/v1/analyze", json=payload)
    assert response.status_code == 422
    assert "error" in response.json() and "input" not in response.json()
    assert OTP not in response.text and "/etc/passwd" not in response.text


def test_video_remains_explicitly_unsupported():
    with TestClient(create_app()) as client:
        response = client.post(
            "/api/v1/analyze",
            json={
                "input_type": "video",
                "text": "Nội dung tuyển dụng.",
            },
        )
    assert response.status_code == 415


def test_valid_url_only_is_supported_without_provider_calls():
    provider = FakeProvider()
    with TestClient(create_app(provider=provider)) as client:
        response = client.post(
            "/api/v1/analyze", json={"input_type": "url", "url": "https://example.invalid"}
        )
    assert response.status_code == 200
    data = response.json()
    assert data["modules_run"] == ["phishing"]
    assert data["risk_level"] == "UNKNOWN" and data["risk_score"] is None
    assert data["phishing_details"]["ml"]["predicted_phishing"] is False
    assert not provider.contexts


def test_malformed_json_origin_rate_limit_and_oversized_body():
    with TestClient(create_app()) as client:
        bad = client.post(
            "/api/v1/analyze", content="{", headers={"content-type": "application/json"}
        )
        assert bad.status_code == 422
        assert send(client, text="hello", headers="unexpected").status_code == 422
        denied = client.post(
            "/api/v1/analyze",
            json={"input_type": "text", "text": OTP},
            headers={"origin": "https://attacker.invalid"},
        )
        assert denied.status_code == 403
        huge = client.post("/api/v1/analyze", content=b"x" * (MAX_BODY + 1))
        assert huge.status_code == 413
        for _ in range(20):
            response = send(client)
        assert response.status_code == 429


@pytest.mark.parametrize(
    "filename,mime,body,status",
    [
        ("message.png", "image/png", b"%PDF-1.7 synthetic", 415),
        ("message.svg", "image/svg+xml", b"<svg></svg>", 415),
        ("message.jpg", "image/jpeg", png(), 415),
        ("message.png", "image/png", b"x" * (10 * 1024 * 1024 + 1), 413),
    ],
)
def test_invalid_upload_is_rejected_before_provider(filename, mime, body, status):
    provider = FakeProvider()
    with TestClient(create_app(provider=provider)) as client:
        response = client.post(
            "/api/v1/analyze", data={"input_type": "image"}, files={"file": (filename, body, mime)}
        )
    assert response.status_code == status
    assert not provider.contexts


def test_shared_vision_transport_strips_metadata_and_enforces_active_handle():
    class Upload:
        filename, content_type = "synthetic.png", "image/png"

        def __init__(self):
            self.stream = io.BytesIO(png())

        async def read(self, size=-1):
            return self.stream.read(size)

    async def check():
        generate = AsyncMock(
            return_value=SimpleNamespace(
                text=json.dumps({"text": OTP, "complete": True}), function_calls=None
            )
        )
        sdk = SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate))
        )
        provider = GeminiProvider(
            api_key="synthetic-key", model="synthetic-model", privacy_filter=mask_text, client=sdk
        )
        context = AnalysisContext(
            mask_text=mask_text, extract_entities=extract_entities, external_ai_allowed=True
        )
        async with validated_media(Upload(), "image", context, FileLimits()) as file:
            result = await provider.extract_image_text(file, context)
            assert result.complete and context.budget.calls_used == 1
            data = generate.call_args.kwargs["contents"][0].inline_data.data
            assert b"private-note" not in data and b"private metadata" not in data
            assert generate.call_args.kwargs["config"].tools == []
            detached = SimpleNamespace(**{"path": file.path})
            with pytest.raises(AnalysisFailure):
                image_bytes(detached, context)
        with pytest.raises(AnalysisFailure):
            image_bytes(file, context)
        assert generate.await_count == 1

    asyncio.run(check())


@pytest.mark.parametrize("complete", [True, False])
def test_typed_context_is_analyzed_without_completing_unreadable_image(complete):
    provider = FakeProvider(complete=complete)
    with TestClient(create_app(provider=provider)) as client:
        response = client.post(
            "/api/v1/analyze",
            data={"input_type": "image", "text": OTP},
            files={"file": ("message.png", png(), "image/png")},
        )
    data = response.json()
    assert response.status_code == 200 and data["risk_level"] == "DANGEROUS"
    assert data["status"] == ("ANALYZED" if complete else "PARTIAL")
    assert OTP in provider.contents[0]
    assert any("lời nhập" in limitation for limitation in data["limitations_vi"])
    assert all(not path.exists() for path in provider.files)


def test_vision_cancellation_joins_reader_before_upload_cleanup():
    class Upload:
        filename, content_type = "synthetic.png", "image/png"

        def __init__(self):
            self.stream = io.BytesIO(png())

        async def read(self, size=-1):
            return self.stream.read(size)

    async def check():
        entered, release = threading.Event(), threading.Event()

        def read(file, context):
            entered.set()
            assert release.wait(2)
            assert file.path.is_file()
            return b"synthetic"

        generate = AsyncMock()
        sdk = SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate))
        )
        provider = GeminiProvider(
            api_key="synthetic-key", model="synthetic-model", privacy_filter=mask_text, client=sdk
        )
        context = AnalysisContext(
            mask_text=mask_text, extract_entities=extract_entities, external_ai_allowed=True
        )
        async with validated_media(Upload(), "image", context, FileLimits()) as file:
            with patch("app.services.ai_provider.vision.image_bytes", side_effect=read):
                task = asyncio.create_task(provider.extract_image_text(file, context))
                try:
                    assert await asyncio.to_thread(entered.wait, 1)
                    task.cancel()
                    await asyncio.sleep(0)
                    assert not task.done()
                finally:
                    release.set()
                with pytest.raises(asyncio.CancelledError):
                    await task
        assert not file.path.exists()
        assert context.validated_file is None
        generate.assert_not_awaited()

    asyncio.run(check())


RECEIPT = (
    "BIÊN LAI CHUYỂN KHOẢN\nSố tiền: 250000 VND\nMã giao dịch: synthetic-private-ref"
    "\nSố tài khoản: 090123456789\nNgân hàng: synthetic-bank"
)


def test_receipt_text_is_unverified_needs_review_and_does_not_expose_values():
    with TestClient(create_app(provider=FakeProvider())) as client:
        response = send(client, RECEIPT)
    data = response.json()
    assert response.status_code == 200
    assert data["risk_level"] == "UNKNOWN" and data["status"] == "NEED_REVIEW"
    assert data["signals"] == []
    report = data["receipt_assessment"]
    assert report["document_type"] == "transfer_receipt"
    assert report["settlement"] == report["image_authenticity"] == "UNVERIFIED"
    assert report["extraction_complete"] is True
    assert any(
        "biên lai chuyển tiền" in item.casefold() and "chưa xác minh" in item.casefold()
        for item in data["reasons_vi"]
    )
    assert any("ứng dụng ngân hàng" in item for item in data["recommendations_vi"])
    for private in ("250000", "synthetic-private-ref", "090123456789", "synthetic-bank"):
        assert private not in response.text


def test_receipt_image_explains_document_without_claiming_payment_or_authenticity():
    class ReceiptProvider(FakeProvider):
        async def extract_image_text(self, file, context):
            await super().extract_image_text(file, context)
            return ExtractionResult(text=RECEIPT, complete=True, analysis_mode="REAL")

    provider = ReceiptProvider()
    with TestClient(create_app(provider=provider, load_environment=False, settings={})) as client:
        response = client.post(
            "/api/v1/analyze",
            data={"input_type": "image"},
            files={"file": ("receipt.png", png(), "image/png")},
        )
    data = response.json()
    assert response.status_code == 200
    assert data["risk_level"] == "UNKNOWN" and data["status"] == "NEED_REVIEW"
    assert data["signals"] == []
    assert any(
        "biên lai chuyển tiền" in item.casefold() and "chưa xác minh" in item.casefold()
        for item in data["reasons_vi"]
    )
    report = data["receipt_assessment"]
    assert report["document_type"] == "transfer_receipt" and report["extraction_complete"]
    assert report["settlement"] == report["image_authenticity"] == "UNVERIFIED"
    assert any("ứng dụng ngân hàng" in item for item in data["recommendations_vi"])
    assert provider.contexts[0] is provider.contexts[1]
    assert provider.contexts[0].budget.calls_used == 2
    assert provider.files and all(not path.exists() for path in provider.files)
    for private in ("250000", "synthetic-private-ref", "090123456789", "synthetic-bank"):
        assert private not in response.text


@pytest.mark.parametrize(
    ("suffix", "expected_code"),
    [
        ("Gửi mã OTP cho tôi để xác minh.", "SA_OTP_REQUEST"),
        ("Đã chuyển tiền theo biên lai, giao hàng ngay.", "SA_RECEIPT_PRESSURE"),
    ],
)
def test_receipt_does_not_erase_otp_or_delivery_pressure(suffix, expected_code):
    with TestClient(create_app(provider=FakeProvider())) as client:
        response = send(client, RECEIPT + "\n" + suffix)
    data = response.json()
    assert response.status_code == 200
    assert expected_code in {signal["code"] for signal in data["signals"]}
    assert data["risk_level"] in {"SUSPICIOUS", "DANGEROUS"}
    assert data["receipt_assessment"]["settlement"] == "UNVERIFIED"
    if expected_code == "SA_OTP_REQUEST":
        assert data["risk_level"] == "DANGEROUS"
        assert any(signal["hard"] for signal in data["signals"])


@pytest.mark.parametrize("source", ["ocr", "caption"])
def test_incomplete_receipt_ocr_or_caption_cannot_become_complete_or_safe(source):
    class ReceiptProvider(FakeProvider):
        async def extract_image_text(self, file, context):
            await super().extract_image_text(file, context)
            return ExtractionResult(
                text=RECEIPT if source == "ocr" else None,
                complete=False,
                analysis_mode="REAL",
            )

    provider = ReceiptProvider()
    form = {"input_type": "image"}
    if source == "caption":
        form["text"] = RECEIPT
    with TestClient(create_app(provider=provider)) as client:
        response = client.post(
            "/api/v1/analyze",
            data=form,
            files={"file": ("receipt.png", png(), "image/png")},
        )
    data = response.json()
    assert response.status_code == 200
    assert data["risk_level"] == "UNKNOWN" and data["status"] == "PARTIAL"
    assert data["receipt_assessment"]["extraction_complete"] is False
    assert data["receipt_assessment"]["image_authenticity"] == "UNVERIFIED"
    gap_words = "một phần" if source == "ocr" else "chưa đọc"
    assert any(
        "ảnh" in item.casefold() and gap_words in item.casefold() for item in data["reasons_vi"]
    )
    assert provider.files and all(not path.exists() for path in provider.files)
    assert "090123456789" not in response.text
