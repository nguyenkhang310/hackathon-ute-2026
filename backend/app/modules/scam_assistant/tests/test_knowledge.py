"""Source provenance, complete rule coverage and honest grounded explanation tests."""

import asyncio
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.modules.scam_assistant import AssistantContext, PreparedText, analyze
from app.modules.scam_assistant.catalog import PATTERNS
from app.modules.scam_assistant.guidance import build_guidance
from app.modules.scam_assistant.knowledge import (
    Knowledge,
    Source,
    browser_catalog,
    load_knowledge,
    matched_scenarios,
)


def result(text):
    return asyncio.run(analyze(PreparedText(text), AssistantContext()))


def test_catalog_covers_every_pattern_and_has_inspectable_sources():
    knowledge = load_knowledge()
    assert set(knowledge.rules) == set(PATTERNS)
    assert len(knowledge.scenarios) == 8
    for rule in knowledge.rules.values():
        assert rule.condition_vi and rule.why_vi and rule.insufficient_alone_vi
        assert all(source in knowledge.sources for source in rule.source_ids)


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "http://example.com",
        "file:///etc/passwd",
        "https://user:password@example.com",
        "https://127.0.0.1/private",
        "https://vietcombank.com.vn.attacker.invalid/fake",
    ],
)
def test_reference_links_do_not_accept_unsafe_or_authenticated_urls(url):
    with pytest.raises(ValidationError):
        Source(
            title="Synthetic reference",
            publisher="Synthetic",
            url=url,
            locator="section",
            checked_at="2026-12-12",
        )


@pytest.mark.parametrize(
    "broken", ["missing_rule", "unknown_source", "unknown_scenario_rule", "duplicate_scenario"]
)
def test_broken_reference_catalog_is_rejected(broken):
    data = load_knowledge().model_dump()
    if broken == "missing_rule":
        data["rules"].pop("SA_OTP_REQUEST")
    elif broken == "unknown_source":
        data["rules"]["SA_OTP_REQUEST"]["source_ids"] = ["not-an-official-source"]
    elif broken == "unknown_scenario_rule":
        data["scenarios"][0]["all_of"] = ["UNKNOWN_RULE"]
    else:
        data["scenarios"].append(data["scenarios"][0])
    with pytest.raises(ValidationError):
        Knowledge.model_validate(data)


def test_combined_scenario_requires_the_actual_signal_combination():
    single = result("Gửi mã OTP cho tôi để xác minh.")
    assert not matched_scenarios(single["signals"])
    combined = result("Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh tài khoản.")
    assert "SC-CREDENTIAL-IMPERSONATION" in [s.id for s in matched_scenarios(combined["signals"])]
    # Repeating a single finding is not an additional stage.
    assert not matched_scenarios(single["signals"] * 5)


@pytest.mark.parametrize(
    "text",
    [
        "Ngân hàng không yêu cầu cung cấp mã OTP cho nhân viên.",
        "Đừng gửi mã OTP cho người khác. Chiều nay mình gặp nhau nhé.",
        "Thông báo: ngân hàng làm việc từ thứ hai đến thứ sáu.",
        "Tôi đã chuyển tiền cho bạn. Bạn kiểm tra giúp khi có thời gian nhé.",
    ],
)
def test_prevention_and_normal_messages_do_not_gain_scenarios_or_citations(text):
    data = result(text)
    guide = build_guidance(data)
    assert not guide["scenario_ids"]
    assert not guide["background_sources"]
    assert not data["signals"]


def test_explanation_quotes_masked_input_and_explains_the_mechanism():
    data = result("Ngân hàng yêu cầu gửi mã OTP: 123456 cho tôi để xác minh tài khoản.")
    before = json.dumps(data, ensure_ascii=False)
    guide = build_guidance(data)
    reason = " ".join(guide["reasons_vi"])
    assert "123456" not in json.dumps(guide, ensure_ascii=False)
    assert "“" in reason and "mã xác thực" in reason.lower()
    assert "truy cập" in reason or "giao dịch" in reason
    assert guide["catalog_version"] == load_knowledge().version
    assert guide["scenario_ids"] == ["SC-CREDENTIAL-IMPERSONATION"]
    assert all(source["kind"] == "background_guidance" for source in guide["background_sources"])
    assert json.dumps(data, ensure_ascii=False) == before  # No verdict/signal mutation.


def test_only_sources_relevant_to_observed_patterns_are_attached():
    guide = build_guidance(result("Gửi mã OTP cho tôi."))
    assert {s["id"] for s in guide["background_sources"]} == {"vcb-credentials"}
    assert len(guide["reasons_vi"]) == 1


def test_opaque_masking_failure_does_not_become_a_sourced_quote():
    data = result("Gửi mã OTP cho tôi.")
    for signal in data["signals"]:
        signal["evidence"] = "[BẰNG CHỨNG ĐÃ CHE]"
    guide = build_guidance(data)
    assert not guide["background_sources"] and not guide["scenario_ids"]
    assert "chưa có trích dẫn" in guide["reasons_vi"][0]


def test_frontend_reference_artifact_matches_the_backend_source_exactly():
    path = Path(__file__).resolve().parents[5] / "frontend/web/src/lib/scamKnowledge.generated.json"
    assert json.loads(path.read_text()) == browser_catalog()
