"""Offline boundary tests; synthetic identities and injected responses are not real AI."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import BaseModel

from app.modules.job_scam.domain import JobSubmission
from app.modules.job_scam.local import extract_entities, extract_facts, mask_text
from app.modules.job_scam.service import JobScamModule, make_context
from app.modules.job_scam.verification import ReferenceCatalog
from app.schemas.analysis import ModuleResult, PreparedInput
from app.services.context import AnalysisContext


class SimulatedProvider:
    def __init__(self, payload: object) -> None:
        self.payload = payload
        self.content = ""

    async def analyze_structured(
        self,
        task: str,
        content: str,
        response_schema: type[BaseModel],
        context: AnalysisContext,
    ) -> object:
        self.content = content
        context.ai_budget.reserve_call()
        return self.payload


@pytest.mark.parametrize(
    "text,secrets",
    [
        ("OTP: 123456; mật khẩu: P@ssw0rd!", ["123456", "P@ssw0rd!"]),
        ("OTP là 123 456; PIN 4321; CVV=321", ["123 456", "4321", "321"]),
        (
            "Email a.b+tag@example.com; 0901 234 567; TK 123456789012",
            [
                "a.b+tag",
                "0901 234 567",
                "123456789012",
            ],
        ),
        (
            "https://user:secret@example.com/private/token?key=abc#hidden",
            [
                "user",
                "secret",
                "private",
                "token",
                "key",
                "abc",
                "hidden",
            ],
        ),
        ("Mật khẩu: xYz-123!; OTP: １２３４５６", ["xYz-123!", "１２３４５６", "123456"]),
    ],
)
def test_redaction_and_idempotence(text: str, secrets: list[str]) -> None:
    masked = mask_text(text)
    assert all(secret not in masked for secret in secrets)
    assert mask_text(masked) == masked


def test_privacy_preserves_rule_context_and_salary() -> None:
    text = "Gửi mật khẩu cho nhà tuyển dụng. Không giao OTP. Lương 20–30 triệu/tháng."
    assert mask_text(text) == text
    assert mask_text("Lương 10000000 VND") == "Lương 10000000 VND"
    entities = extract_entities("0901234567; TK 123456789012; 10000000 VND")
    assert entities.phones_masked == ["*******567"]
    assert entities.bank_accounts_masked == ["*********012"]


def test_extract_facts_does_not_confuse_warning_links_with_application_site() -> None:
    facts = extract_facts(
        "Công ty: Doanh nghiệp mẫu\nVị trí: Lập trình viên\nLương: 20,5–30 triệu/tháng\n"
        "Cảnh báo tại https://advice.example.org/avoid.\n"
        "Ứng tuyển qua https://careers.example.org/job?token=secret\n"
        "Website: https://example.org/\nLiên hệ hr@example.org"
    )
    assert facts.company_name == "Doanh nghiệp mẫu"
    assert facts.job_title == "Lập trình viên"
    assert (facts.salary_min_vnd, facts.salary_max_vnd) == (20_500_000, 30_000_000)
    assert len(facts.application_urls) == 1
    assert facts.email_domains == ["example.org"]


def test_rule_only_report_is_useful_and_never_safe_on_unknown_sources() -> None:
    report = asyncio.run(
        JobScamModule().assess(
            JobSubmission(
                text="Ứng viên phải đóng phí để nhận việc. OTP: 654321. Liên hệ 0901234567."
            )
        )
    )
    assert report.risk_level == "SUSPICIOUS"
    assert report.module_result.analysis_mode == "RULES_ONLY"
    assert not report.module_result.coverage_complete
    assert report.job_check.status == "UNKNOWN"
    assert "654321" not in report.model_dump_json()
    assert "0901234567" not in report.model_dump_json()
    assert report.risk_score is None


def test_no_signals_and_no_company_does_not_mean_safe() -> None:
    report = asyncio.run(JobScamModule().assess(JobSubmission(text="Tuyển nhân viên hỗ trợ.")))
    assert report.risk_level == "UNKNOWN"
    assert not report.module_result.coverage_complete


def test_injected_provider_shared_budget_facts_and_contract_compatibility() -> None:
    provider = SimulatedProvider(
        {
            "analysis_complete": True,
            "signals": [],
            "facts": {"company_name": "Doanh nghiệp mẫu", "job_title": "Kế toán"},
        }
    )
    ctx = make_context(provider, external_ai_allowed=True)
    ctx.analysis_mode = "MOCK"
    data = PreparedInput(
        input_type="job", text="Doanh nghiệp mẫu tuyển Kế toán.", extraction_complete=True
    )
    result = asyncio.run(JobScamModule().analyze(data, ctx))
    assert isinstance(result, ModuleResult)
    assert ctx.provider is provider  # Per-case capture never replaces a shared dependency.
    assert ctx.ai_budget.calls_used == 1
    assert result.status == "PARTIAL" and not result.coverage_complete
    assert "risk_level" not in result.model_dump()
    report = asyncio.run(
        JobScamModule().assess(
            JobSubmission(text=data.text or ""),
            context=ctx,
        )
    )
    assert report.facts.company_name == "Doanh nghiệp mẫu"
    assert report.facts.job_title == "Kế toán"


def test_ai_cannot_invent_company_or_change_risk() -> None:
    provider = SimulatedProvider(
        {
            "analysis_complete": True,
            "signals": [],
            "facts": {"company_name": "FPT"},
        }
    )
    ctx = make_context(provider, external_ai_allowed=True)
    ctx.analysis_mode = "MOCK"
    report = asyncio.run(
        JobScamModule().assess(
            JobSubmission(text="Tuyển kế toán chưa có tên công ty."),
            context=ctx,
        )
    )
    assert report.facts.company_name is None
    assert report.module_result.error_code == "INVALID_PROVIDER_OUTPUT"
    assert report.company_check.status == "UNKNOWN"


def test_broken_injected_masker_does_not_expose_facts_or_raw_error() -> None:
    def broken(text: str) -> str:
        raise ValueError("private-synthetic-marker")

    ctx = make_context()
    ctx.mask_text = broken
    report = asyncio.run(
        JobScamModule().assess(
            JobSubmission(
                text="Công ty: private-synthetic-marker\nVị trí: Kế toán",
            ),
            context=ctx,
        )
    )
    assert "private-synthetic-marker" not in report.model_dump_json()
    assert report.module_result.error_code == "MODULE_FAILED"
    assert not report.module_result.coverage_complete


def test_module_imports_and_runs_without_any_teammate_runtime() -> None:
    code = """
import importlib.abc, sys, asyncio
class Deny(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(("app.services.ai_provider", "app.services.preprocessing",
                                "app.database", "app.modules.phishing", "app.modules.voice_scam")):
            raise RuntimeError("Forbidden dependency: " + fullname)
sys.meta_path.insert(0, Deny())
from app.modules.job_scam.service import JobScamModule
from app.modules.job_scam.domain import JobSubmission
report = asyncio.run(JobScamModule().assess(JobSubmission(text="Tuyen ke toan.")))
assert report.risk_level == "UNKNOWN"
print("INDEPENDENT_OK")
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "INDEPENDENT_OK"


def test_cli_arbitrary_stdin_and_no_implicit_mock() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "app.modules.job_scam", "--stdin"],
        input="Tuyển cộng tác viên. Bạn cần nạp tiền. Sau đó mới nhận nhiệm vụ.",
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["risk_level"] == "SUSPICIOUS"
    assert report["module_result"]["analysis_mode"] == "RULES_ONLY"


def test_cli_missing_config_is_typed_and_does_not_echo_input(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if k not in {"GEMINI_API_KEY", "GEMINI_MODEL"}}
    config = tmp_path / ".env"
    config.write_text("", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.modules.job_scam",
            "--provider",
            "gemini",
            "--allow-external-ai",
            "--env-file",
            str(config),
            "--text",
            "private-synthetic-marker",
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 2
    assert json.loads(result.stdout)["error_code"] == "PROVIDER_UNAVAILABLE"
    assert "private-synthetic-marker" not in result.stdout + result.stderr


def test_verification_timeout_is_unknown_without_losing_rules() -> None:
    async def slow(*args: object, **kwargs: object) -> object:
        await asyncio.sleep(0.1)
        raise AssertionError("should be cancelled")

    ctx = make_context()
    import time

    ctx.budget.deadline = time.monotonic() + 0.02
    with patch("app.modules.job_scam.service.verify", slow):
        report = asyncio.run(
            JobScamModule(catalog=ReferenceCatalog(version="test", profiles=[])).assess(
                JobSubmission(text="Phải đóng phí để nhận việc."), context=ctx
            )
        )
    assert report.job_check.status == "UNKNOWN"
    assert report.risk_level == "SUSPICIOUS"


def test_prepared_text_must_match_submission_before_any_external_stage() -> None:
    with patch("app.modules.job_scam.service.verify") as verify:
        with pytest.raises(ValueError, match="^INPUT_INVALID$"):
            asyncio.run(
                JobScamModule().assess(
                    JobSubmission(text="Phải đóng phí để nhận việc."),
                    prepared=PreparedInput(input_type="job", text="Tuyển kế toán, không thu phí."),
                )
            )
    verify.assert_not_called()
