"""Real parsers, offline graph/privacy and OCR provenance boundaries."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.api import analysis
from app.main import create_app
from app.modules.phishing.investigations import request_graph, screenshot_cues
from app.schemas.analysis import ExtractionResult, PreparedInput
from app.services.context import AnalysisContext
from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import extract_entities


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
    "host,expected",
    [
        ("www.vietcombank.com.vn", False),
        ("vietcombank.com.vn.evil.com", True),
        ("login.vietcombank.com.vn", False),
        ("xn--pypal-4ve.com", True),
    ],
)
def test_brand_domain_boundaries(host, expected):
    result = screenshot_cues("Vietcombank đăng nhập", [f"https://{host}/"], True)
    assert bool(result["observations"][0]["different_origins"]) is expected
    assert result["logo_authenticity"] == "UNVERIFIED"
    assert result["credential_prompt"]


def test_no_logo_guess_and_news_not_credential_request():
    assert screenshot_cues(None, [], False)["status"] == "UNREADABLE"
    assert screenshot_cues("Một hình logo", [], True)["status"] == "NO_BRAND_CUE"
    assert not screenshot_cues("Bản tin BIDV", ["https://news.example.com/"], True)[
        "credential_prompt"
    ]


@pytest.mark.parametrize(
    "ocr,caption,expect_signal",
    [
        ("Vietcombank đăng nhập https://evil.example.com/", "", True),
        ("Bản tin Vietcombank https://news.example.com/", "", False),
        ("Nội dung bình thường", "Vietcombank đăng nhập https://evil.example.com/", False),
    ],
)
@pytest.mark.parametrize("initial_risk", ["UNKNOWN", "DANGEROUS"])
def test_http_finish_uses_actual_ocr_not_caption(
    monkeypatch, ocr, caption, expect_signal, initial_risk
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
        assert bool(output["signals"]) is expect_signal
        if expect_signal:
            assert output["risk_level"] == (
                "DANGEROUS" if initial_risk == "DANGEROUS" else "SUSPICIOUS"
            )
            assert output["signals"][0]["source"] == "rule" and not output["signals"][0]["hard"]
        if caption:
            assert output["visual_assessment"]["observations"] == []
        if initial_risk == "DANGEROUS":
            assert output["risk_level"] == "DANGEROUS"

    asyncio.run(run())


def test_investigation_http_limits_origin_rate_and_default_off():
    from fastapi.testclient import TestClient

    with TestClient(create_app(rate_limit=4)) as client:
        response = client.post(
            "/api/v1/phishing/graph",
            json={
                "urls": [
                    "https://shop.example.com/",
                    "https://login.example.com/",
                ]
            },
        )
        assert response.status_code == 200 and len(response.json()["edges"]) == 1
        assert client.post("/api/v1/phishing/graph", json={"urls": ["x"] * 11}).status_code == 422
        assert (
            client.post(
                "/api/v1/phishing/redirects",
                json={
                    "url": "https://example.com/",
                    "consent": True,
                },
            ).json()["status"]
            == "DISABLED"
        )
        assert (
            client.post(
                "/api/v1/phishing/redirects",
                json={
                    "url": "https://example.com/",
                    "consent": "true",
                },
            ).status_code
            == 422
        )
        assert client.post("/api/v1/phishing/graph", json={"urls": ["x"]}).status_code == 429
        assert (
            client.post(
                "/api/v1/phishing/graph",
                json={"urls": ["x"]},
                headers={
                    "Origin": "https://evil.invalid",
                },
            ).status_code
            == 403
        )


def test_investigation_body_bound_and_busy_worker(monkeypatch):
    from fastapi import HTTPException
    from fastapi.testclient import TestClient

    from app.api.phishing import RedirectRequest, redirects

    with TestClient(create_app()) as client:
        response = client.post(
            "/api/v1/phishing/graph",
            content=b" " * (32 * 1024 + 1),
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 413

    async def run():
        from app.api import phishing

        inspect = AsyncMock()
        monkeypatch.setattr(phishing, "inspect_redirects", inspect)
        state = SimpleNamespace(redirect_slots=asyncio.Semaphore(0), redirect_enabled=True)
        with pytest.raises(HTTPException) as error:
            await redirects(
                RedirectRequest(url="https://example.com/", consent=True),
                SimpleNamespace(app=SimpleNamespace(state=state)),
            )
        assert error.value.status_code == 503
        inspect.assert_not_awaited()

    asyncio.run(run())
