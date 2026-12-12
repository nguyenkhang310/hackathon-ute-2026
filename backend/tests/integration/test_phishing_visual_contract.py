"""URL evidence privacy, exact extension origin and extraction provenance regressions."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.api import analysis
from app.main import create_app
from app.modules.phishing.presentation import url_finding
from app.modules.phishing.rules import analyze_url
from app.schemas.analysis import ExtractionResult, PreparedInput
from app.services.context import AnalysisContext


@pytest.mark.parametrize(
    "url,code",
    [
        ("https://pаypal.com/", "URL_MIXED_SCRIPT_HOST"),  # Cyrillic а
        ("https://аррӏе.com/", "URL_CONFUSABLE_HOST"),
        ("https://xn--pypal-4ve.com/", "URL_MIXED_SCRIPT_HOST"),
    ],
)
def test_unicode_lookalike_observation_never_claims_brand(url, code):
    result = analyze_url(url)
    assert code in {s["code"] for s in result["signals"]}
    assert all(not s["hard"] and s["source"] == "rule" for s in result["signals"])
    assert "risk_level" not in result


def test_benign_idn_not_automatically_confusable():
    codes = {s["code"] for s in analyze_url("https://bücher.de/")["signals"]}
    assert codes == {"URL_IDN_HOST"}


def test_visual_coordinates_do_not_expose_sensitive_url_components():
    result = url_finding("https://private:password@pаypal.com:8443/path?token=secret#fragment")
    encoded = json.dumps(result)
    assert all(v not in encoded for v in ("private", "password", "token", "secret", "fragment"))
    assert result["display_url"].isascii()
    for obs in result["observations"]:
        assert 0 <= obs["start"] < obs["end"] <= len(result["display_url"])
        assert obs["example_vi"].startswith("Ví dụ minh họa:")
    assert "а" in result["unicode_hostname"]
    masked = url_finding("https://session123456789.example.com/")
    assert "123456789" not in json.dumps(masked)


def test_only_configured_extension_origin_allowed():
    extension = "a" * 32
    app = create_app(load_environment=False, settings={"CHROME_EXTENSION_ID": extension})

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            for origin, expected in [
                (f"chrome-extension://{extension}", 200),
                (f"chrome-extension://{'b' * 32}", 403),
            ]:
                response = await client.get("/api/v1/health", headers={"Origin": origin})
                assert response.status_code == expected
                if expected == 200:
                    assert response.headers["access-control-allow-origin"] == origin

    asyncio.run(run())
    with pytest.raises(ValueError):
        create_app(load_environment=False, settings={"CHROME_EXTENSION_ID": "*"})


def test_real_extraction_does_not_hide_mock_or_replace_module_failure(monkeypatch):
    result = {
        "analysis_mode": "MOCK",
        "status": "PARTIAL",
        "risk_level": "UNKNOWN",
        "signals": [],
        "limitations_vi": [],
        "reasons_vi": [],
        "recommendations_vi": [],
        "module_statuses": [{"status": "FAILED", "error_code": "MODULE_TIMEOUT"}],
    }
    monkeypatch.setattr(analysis, "_analyze", AsyncMock(return_value=result))
    monkeypatch.setattr(analysis, "_persist", AsyncMock())
    # Capture before final shared validation; the regression concerns provenance merging.
    captured = {}

    def validate(value):
        captured.update(value)
        return SimpleNamespace(phishing_details=None, model_dump=lambda **_: value)

    monkeypatch.setattr(analysis.AnalysisResponse, "model_validate", validate)
    context = AnalysisContext(mask_text=lambda s: s, extract_entities=lambda _: None)
    extraction = ExtractionResult(
        complete=False, analysis_mode="REAL", error_code="EXTRACTION_FAILED"
    )
    asyncio.run(analysis._finish(None, PreparedInput(input_type="image"), context, extraction))
    assert captured["analysis_mode"] == "MOCK"
    assert captured["module_statuses"] == [{"status": "FAILED", "error_code": "MODULE_TIMEOUT"}]
