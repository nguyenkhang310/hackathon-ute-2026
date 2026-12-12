"""URL evidence privacy, exact extension origin and extraction provenance regressions."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.api import analysis
from app.main import create_app
from app.modules.phishing.presentation import model_evaluation, url_finding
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


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://bank.login.example.co.uk:8443/path?secret=hidden", [
            ("scheme", "https://"), ("subdomain", "bank.login."),
            ("domain", "example.co.uk"), ("port", ":8443"),
        ]),
        ("https://alice.github.io/", [("scheme", "https://"), ("domain", "alice.github.io")]),
        ("https://[::1]:8443/", [("scheme", "https://"), ("host", "[::1]"), ("port", ":8443")]),
        ("https://session123456789.example.com/", [
            ("scheme", "https://"), ("host", "session[redacted].example.com"),
        ]),
    ],
)
def test_exploded_url_parts_cover_masked_origin_only(url, expected):
    finding = url_finding(url)
    display = finding["display_url"]
    assert [(p["kind"], display[p["start"]:p["end"]]) for p in finding["parts"]] == expected
    assert "".join(display[p["start"]:p["end"]] for p in finding["parts"]) == display
    assert all(p["start"] < p["end"] for p in finding["parts"])


def test_evaluation_snapshot_matches_model_and_measured_counts():
    assert model_evaluation(None) is None
    assert model_evaluation("another-model") is None
    report = model_evaluation("url-forest-5ee35dac41990f02")
    assert report is not None
    assert report["status"] == "EXPLORATORY_REUSED_TEST_SPLIT"
    assert report["test_urls"] == 33957 and report["unseen_domains"] == 29770
    assert len(report["feature_names"]) == 21
    for method in report["methods"]:
        (tn, fp), (fn, tp) = method["matrix"]
        assert tn + fp + fn + tp == report["test_urls"]
        assert method["precision"] == pytest.approx(tp / (tp + fp))
        assert method["recall"] == pytest.approx(tp / (tp + fn))
        assert method["f1"] == pytest.approx(2 * tp / (2 * tp + fp + fn))
    assert report["methods"][2]["matrix"] == [[18334, 2070], [4344, 9209]]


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
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(external_ai_allowed=True, allow_external_media=True)
        )
    )
    asyncio.run(analysis._finish(request, PreparedInput(input_type="image"), context, extraction))
    assert captured["analysis_mode"] == "MOCK"
    assert captured["module_statuses"] == [{"status": "FAILED", "error_code": "MODULE_TIMEOUT"}]
