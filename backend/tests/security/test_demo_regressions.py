"""Regressions for bugs found in the pre-demo backend review (13/12/2026). Synthetic data only."""

import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import analysis as svc
from app.services import phishing_pipeline as pipeline
from app.services.ai_provider.provider import prepare_text_content
from app.services.preprocessing.privacy import mask_text


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("PHISHING_GEMINI_EXPLANATIONS", "false")
    monkeypatch.setattr(pipeline, "predict_local", lambda _: {"status": "unavailable"})

    async def not_configured(_):
        return {"status": "NOT_CONFIGURED"}

    async def no_tax(_):
        return None

    monkeypatch.setattr(pipeline, "lookup_threat", not_configured)
    monkeypatch.setattr(svc, "_tax_lookup", no_tax, raising=False)


def _analyze(client, **body):
    response = client.post("/api/v1/analyze", json=body)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("input_type", ["text", "job"])
def test_escalating_detector_leads_reasons_and_advice(monkeypatch, input_type):
    async def match(_):
        return {"status": "MATCH", "threat_types": ["SOCIAL_ENGINEERING"]}

    monkeypatch.setattr(pipeline, "lookup_threat", match)
    text = (
        "Tuyển nhân viên văn phòng tại công ty ABC, lương 10 triệu, ứng tuyển tại https://example.com/apply"
        if input_type == "job"
        else "Chào bạn, mời bạn xem ảnh tại https://example.com/login nhé"
    )
    with TestClient(create_app(rate_limit=1000)) as client:
        data = _analyze(client, input_type=input_type, text=text)
    assert data["risk_level"] == "DANGEROUS"
    assert "threat intelligence" in data["reasons_vi"][0]
    joined = " ".join(data["reasons_vi"] + data["recommendations_vi"])
    for reassuring in ("chưa thấy yêu cầu", "Chưa có đủ dữ liệu", "Nếu muốn ứng tuyển"):
        assert reassuring not in joined


def test_ip_host_job_link_explains_the_url_first():
    with TestClient(create_app(rate_limit=1000)) as client:
        data = _analyze(
            client,
            input_type="job",
            text="Tuyển nhân viên văn phòng, ứng tuyển tại https://192.168.1.1/apply",
        )
    assert data["risk_level"] == "SUSPICIOUS"
    assert "địa chỉ IP" in data["reasons_vi"][0]
    assert not any("– Thấp" in r for r in data["reasons_vi"])


class ProjectingProvider:
    """Sees exactly what GeminiProvider sends and quotes it verbatim."""

    def __init__(self):
        self.seen = []

    async def analyze_structured(self, task, content, schema, context):
        context.budget.reserve_call()
        seen = prepare_text_content(content, mask_text)
        self.seen.append(seen)
        if task != "analyze_job":
            return {"assessment": "no_clear_signals", "signals": [], "limitations": []}
        data = json.loads(seen)
        text = data["untrusted_recruitment_text"]
        signals = [
            {"code": "JOB_UPFRONT_FEE", "evidence": part.strip(". ")}
            for part in text.split(". ")
            if "cọc" in part
        ]
        reviews = [
            {
                "code": f["code"],
                "evidence": f["evidence"],
                "verdict": "NOT_A_DEMAND",
                "reason_vi": "Chỉ mô tả lương.",
            }
            for f in data.get("rule_findings_to_review", [])
            if "cọc" not in f["evidence"]
        ]
        return {
            "analysis_complete": True,
            "signals": signals,
            "rule_reviews": reviews,
            "facts": None,
        }


def test_job_ai_quotes_with_large_amounts_are_accepted():
    text = (
        "Tuyển nhân viên bán hàng. Ứng viên đóng 1.500.000 tiền cọc giữ chỗ "
        "trước khi nhận việc. Liên hệ phòng nhân sự"
    )
    provider = ProjectingProvider()
    with TestClient(create_app(provider=provider, rate_limit=1000)) as client:
        data = _analyze(client, input_type="job", text=text)
    assert "[NUMBER_MASKED]" in provider.seen[0]
    assert data["analysis_mode"] == "REAL"
    assert all(s["error_code"] != "INVALID_PROVIDER_OUTPUT" for s in data["module_statuses"])
    assert any(s["source"] == "model" and s["code"] == "JOB_UPFRONT_FEE" for s in data["signals"])


def test_deeply_nested_json_is_invalid_input_not_unavailable():
    with TestClient(create_app(rate_limit=1000)) as client:
        response = client.post(
            "/api/v1/analyze",
            content="[" * 100_000 + "]" * 100_000,
            headers={"content-type": "application/json"},
        )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_INPUT"


def test_reference_checked_today_in_vietnam_is_valid_before_7am(monkeypatch):
    """01:00 on 13/12 in Vietnam is still 12/12 in UTC; a 13/12 reference must be age 0."""
    import asyncio
    from datetime import UTC

    from app.modules.job_scam import verification
    from app.modules.job_scam.domain import JobFacts
    from app.modules.job_scam.tests.test_official_sources import catalog

    instant = datetime(2026, 12, 12, 18, 0, tzinfo=UTC)  # 01:00 13/12 in Vietnam

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    monkeypatch.setattr(verification, "datetime", FrozenDateTime)
    company, _, _ = asyncio.run(
        verification.verify(JobFacts(company_name="Doanh nghiệp mẫu"), catalog("2026-12-13"), None)
    )
    assert company.status == "CORROBORATED"


def test_unreadable_qr_says_so_in_the_main_reason():
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (200, 200), "white").save(buffer, "PNG")
    with TestClient(create_app(rate_limit=1000)) as client:
        response = client.post(
            "/api/v1/analyze",
            data={"input_type": "qr"},
            files={"file": ("qr.png", buffer.getvalue(), "image/png")},
        )
    data = response.json()
    assert response.status_code == 200 and data["risk_level"] == "UNKNOWN"
    assert data["reasons_vi"] == ["Không đọc được mã QR trong ảnh."]
    assert "mã QR" in data["recommendations_vi"][0]


def test_job_control_post_counts_lam_tai_as_a_location():
    # DEMO_GUIDE control case: "làm tại văn phòng" must not be reported as a missing location.
    text = (
        "Công ty tuyển thực tập sinh Python, làm tại văn phòng TP.HCM, lương theo thỏa thuận. "
        "Ứng viên không đóng bất kỳ khoản phí nào."
    )
    with TestClient(create_app(rate_limit=1000)) as client:
        data = client.post("/api/v1/analyze", json={"input_type": "job", "text": text}).json()
    fields = {f["label_vi"]: f["present"] for f in data["job_details"]["information_gap"]["fields"]}
    assert fields["Địa điểm làm việc"] is True
    assert "địa điểm làm việc" not in data["reasons_vi"][0].split("chưa thấy", 1)[-1]
    assert data["signals"] == []
