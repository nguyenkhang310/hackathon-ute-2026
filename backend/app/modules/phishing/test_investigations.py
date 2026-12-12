"""Real parsers, offline graph/privacy and OCR provenance boundaries."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.api import analysis
from app.main import create_app
from app.modules.phishing.investigations import request_graph
from app.schemas.analysis import ExtractionResult, PreparedInput
from app.services.context import AnalysisContext
from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import MAX_URLS, extract_entities, extract_entities_bounded


def test_graph_exact_domain_privacy_and_no_fake_cross_case_edges(monkeypatch):
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda *_: pytest.fail("offline graph resolved DNS"))
    result = request_graph(
        [
            "https://shop.example.co.uk/private?token=HIDDEN",
            "https://login.example.co.uk/",
            "https://example.co.uk.evil.com/",
            "https://alice.github.io/",
            "https://bob.github.io/",
            "https://shop.example.co.uk/other",
            "https://session123456789.example.com/",
        ]
    )
    assert len(result["nodes"]) == 5
    assert result["edges"] == [
        {"source": "u0", "target": "u1", "relation": "SAME_REGISTERED_DOMAIN"}
    ]
    assert not any(s in json.dumps(result) for s in ("private", "token", "HIDDEN", "123456789"))
    assert request_graph(["https://other.com/"])["edges"] == []


def test_graph_invalid_ip_and_limits():
    assert request_graph(["javascript:alert(1)"])["nodes"] == []
    assert request_graph(["http://127.0.0.1", "http://127.0.0.2"])["edges"] == []
    assert len(request_graph([f"https://x{i}.example.com/" for i in range(11)])["nodes"]) == 10


@pytest.mark.parametrize(
    "ocr,caption",
    [
        ("Vietcombank đăng nhập https://evil.example.com/", ""),
        ("Bản tin Vietcombank https://news.example.com/", ""),
        ("Nội dung bình thường", "Vietcombank đăng nhập https://evil.example.com/"),
    ],
)
@pytest.mark.parametrize("initial_risk", ["UNKNOWN", "DANGEROUS"])
def test_ocr_brand_mention_does_not_invent_visual_verdict(
    monkeypatch, ocr, caption, initial_risk
):
    async def run():
        context = AnalysisContext(mask_text=mask_text, extract_entities=extract_entities)
        result = {
            "case_id": context.request_id,
            "status": "NEED_REVIEW",
            "category": "GENERIC_SCAM",
            "risk_level": initial_risk,
            "risk_score": None,
            "analysis_mode": "RULES_ONLY",
            "signals": [],
            "reasons_vi": ["Chưa rõ"],
            "recommendations_vi": ["Xác minh"],
            "entities": {"urls": [], "phones_masked": [], "bank_accounts_masked": []},
            "modules_run": ["scam_assistant"],
            "module_statuses": [
                {
                    "module": "scam_assistant",
                    "status": "SUCCEEDED",
                    "error_code": None,
                }
            ],
            "limitations_vi": [],
        }
        monkeypatch.setattr(analysis, "_analyze", AsyncMock(return_value=result))
        monkeypatch.setattr(analysis, "_persist", AsyncMock())
        prepared = PreparedInput(input_type="image", text=caption + ocr, extraction_complete=True)
        output = await analysis._finish(
            SimpleNamespace(),
            prepared,
            context,
            ExtractionResult(text=ocr, complete=True, analysis_mode="RULES_ONLY"),
            image_ocr=True,
        )
        assert output["signals"] == []
        assert output["risk_level"] == initial_risk
        assert output["modules_run"] == ["scam_assistant"]
        assert output["category"] == "GENERIC_SCAM"
        assert "visual_assessment" not in output

    asyncio.run(run())


@pytest.mark.parametrize("url_count", [33, MAX_URLS, MAX_URLS + 1])
@pytest.mark.parametrize("initial_risk", ["SAFE", "DANGEROUS"])
def test_finish_many_ocr_urls_preserves_results_and_provenance(
    monkeypatch, url_count, initial_risk
):
    async def run():
        context = AnalysisContext(mask_text=mask_text, extract_entities=extract_entities)
        original_signal = {
            "module": "scam_assistant",
            "code": "SA_OTP_REQUEST",
            "severity": "high",
            "hard": True,
            "source": "rule",
            "confidence": "high",
            "message_vi": "Yêu cầu gửi mã OTP.",
            "evidence": "Gửi mã OTP cho tôi.",
            "contributors": [],
        }
        result = {
            "case_id": context.request_id,
            "status": "ANALYZED",
            "category": "GENERIC_SCAM",
            "risk_level": initial_risk,
            "risk_score": None,
            "analysis_mode": "REAL",
            "signals": [original_signal.copy()] if initial_risk == "DANGEROUS" else [],
            "reasons_vi": ["Kết quả module ban đầu."],
            "recommendations_vi": ["Xác minh qua kênh chính thức."],
            "entities": {"urls": [], "phones_masked": [], "bank_accounts_masked": []},
            "modules_run": ["scam_assistant"],
            "module_statuses": [
                {"module": "scam_assistant", "status": "SUCCEEDED", "error_code": None}
            ],
            "limitations_vi": [],
        }
        monkeypatch.setattr(analysis, "_analyze", AsyncMock(return_value=result))
        persist = AsyncMock()
        monkeypatch.setattr(analysis, "_persist", persist)
        ocr = "Vietcombank đăng nhập " + " ".join(
            f"https://site{i}.example.com/?token=OCR_PRIVATE_TOKEN" for i in range(url_count)
        )
        caption = "https://caption.example.net/ "
        output = await analysis._finish(
            SimpleNamespace(),
            PreparedInput(input_type="image", text=caption + ocr, extraction_complete=True),
            context,
            ExtractionResult(text=ocr, complete=True, analysis_mode="REAL"),
            image_ocr=True,
        )
        overflow = url_count > MAX_URLS
        assert output["status"] == ("PARTIAL" if overflow else "ANALYZED")
        assert output["risk_level"] == (
            "UNKNOWN" if overflow and initial_risk == "SAFE" else initial_risk
        )
        assert output["modules_run"] == ["scam_assistant"]
        assert output["category"] == "GENERIC_SCAM"
        assert "visual_assessment" not in output
        if initial_risk == "DANGEROUS":
            assert original_signal in output["signals"]
        if overflow:
            assert any("quá nhiều URL" in limit for limit in output["limitations_vi"])
        assert "OCR_PRIVATE_TOKEN" not in json.dumps(output)
        persist.assert_awaited_once()

    asyncio.run(run())


def test_bounded_media_extractor_preserves_strict_input_contract():
    text = " ".join(f"https://site{i}.example.com/" for i in range(MAX_URLS + 1))
    bounded, complete = extract_entities_bounded(text)
    assert not complete and len(bounded.urls) == MAX_URLS
    assert bounded.urls[0] == "https://site0.example.com/"
    with pytest.raises(ValueError):
        extract_entities(text)
    with pytest.raises(ValueError):
        extract_entities_bounded("x" * 10001)


def test_graph_http_limits_origin_rate_and_retired_route():
    from fastapi.testclient import TestClient

    with TestClient(create_app(rate_limit=3, load_environment=False, settings={})) as client:
        path = "/api/v1/phishing/graph"
        payload = {"urls": ["https://shop.example.com/", "https://login.example.com/"]}
        response = client.post(path, json=payload)
        assert response.status_code == 200 and len(response.json()["edges"]) == 1
        assert client.post(path, json={"urls": ["x"] * 11}).status_code == 422
        assert client.post(path, json=payload).status_code == 200
        assert client.post(path, json=payload).status_code == 429
        assert client.post(
            path, json=payload, headers={"Origin": "https://evil.invalid"}
        ).status_code == 403
    with TestClient(create_app(load_environment=False, settings={})) as client:
        assert client.post("/api/v1/phishing/redirects", json={}).status_code == 404
        assert "/api/v1/phishing/redirects" not in client.app.openapi()["paths"]


def test_graph_http_body_bound():
    from fastapi.testclient import TestClient

    with TestClient(create_app(load_environment=False, settings={})) as client:
        response = client.post(
            "/api/v1/phishing/graph",
            content=b" " * (32 * 1024 + 1),
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 413
