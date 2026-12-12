"""Module lifecycle: rules survive outages, model cannot grant itself privileges."""

import asyncio
import json
from unittest import IsolatedAsyncioTestCase

from pydantic import BaseModel

from app.modules.scam_assistant import (
    AssistantContext,
    PreparedText,
    analyze,
    build_guidance,
)
from app.modules.scam_assistant.evidence import safe_evidence, safety_redact
from app.modules.scam_assistant.prompts import model_content
from app.services.preprocessing.privacy import mask_text

from .helpers import Provider, observation

SCAM = "Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh."


def broken_mask(_: str) -> str:
    raise RuntimeError("private internal detail must never escape")


class DetectorTests(IsolatedAsyncioTestCase):
    async def test_shared_pydantic_entities_can_be_injected(self):
        class ExtractedEntities(BaseModel):
            urls: list[str] = []
            phones_masked: list[str] = []
            bank_accounts_masked: list[str] = []

        result = await analyze(
            PreparedText("Chào bạn."),
            AssistantContext(
                provider=Provider(),
                analysis_mode="MOCK",
                extract_entities=lambda _: ExtractedEntities(
                    urls=["https://bank.example/token?key=private"]
                ),
            ),
        )
        self.assertTrue(result["coverage_complete"])
        self.assertEqual(result["entities"]["urls"], ["https://bank.example/…"])

    async def test_reported_question_does_not_create_hard_rule(self):
        result = await analyze(
            PreparedText('Tin nhắn bảo "gửi mã OTP cho tôi" có phải lừa đảo không?'),
            AssistantContext(),
        )
        self.assertTrue(result["signals"])
        self.assertFalse(any(signal["hard"] for signal in result["signals"]))

    async def test_ambiguous_context_prevents_complete_coverage(self):
        payload = observation()
        payload["limitations"] = ["ambiguous_context"]
        result = await analyze(
            PreparedText("Bạn giúp mình nhé."),
            AssistantContext(provider=Provider(payload), analysis_mode="MOCK"),
        )
        self.assertFalse(result["coverage_complete"])

    async def test_rule_only_has_no_complete_coverage_even_for_normal_text(self):
        for text in [SCAM, "Ngày mai mình họp nhóm nhé."]:
            result = await analyze(PreparedText(text), AssistantContext())
            self.assertEqual(result["status"], "PARTIAL")
            self.assertFalse(result["coverage_complete"])
            self.assertEqual(result["analysis_mode"], "RULES_ONLY")
            self.assertNotIn("risk_level", result)
        self.assertTrue(
            (await analyze(PreparedText(SCAM), AssistantContext()))["signals"][0]["hard"]
        )

    async def test_explicit_rules_only_never_calls_a_provider(self):
        provider = Provider()
        await analyze(PreparedText(SCAM), AssistantContext(provider=provider))
        self.assertEqual(provider.calls, [])

    async def test_valid_mock_is_labelled_and_preserves_rule_hard(self):
        provider = Provider(observation("SA_OTP_REQUEST", SCAM))
        result = await analyze(
            PreparedText(SCAM),
            AssistantContext(provider=provider, analysis_mode="MOCK"),
        )
        self.assertEqual(result["status"], "SUCCEEDED")
        self.assertEqual(result["analysis_mode"], "MOCK")
        self.assertTrue(result["coverage_complete"])
        signal = next(s for s in result["signals"] if s["code"] == "SA_OTP_REQUEST")
        self.assertTrue(signal["hard"])
        self.assertEqual(len(signal["contributors"]), 2)
        self.assertTrue(any("giả lập" in s for s in result["limitations_vi"]))
        self.assertEqual(len(provider.calls), 1)

    async def test_no_model_signal_cannot_remove_deterministic_evidence(self):
        result = await analyze(
            PreparedText(SCAM),
            AssistantContext(provider=Provider(), analysis_mode="MOCK"),
        )
        self.assertTrue(any(s["hard"] for s in result["signals"]))

    async def test_model_only_is_never_hard(self):
        # An indirect request outside the bounded rule grammar still needs proof.
        text = "Bạn nói thật chậm, từng ký tự của mật khẩu cho tôi nhé."
        provider = Provider(observation("SA_PASSWORD_REQUEST", text))
        result = await analyze(
            PreparedText(text),
            AssistantContext(provider=provider, analysis_mode="MOCK"),
        )
        model_signals = [s for s in result["signals"] if s["source"] == "model"]
        self.assertTrue(model_signals)
        self.assertTrue(all(not s["hard"] for s in model_signals))

    async def test_incomplete_extraction_remains_partial(self):
        result = await analyze(
            PreparedText(SCAM, extraction_complete=False),
            AssistantContext(provider=Provider(), analysis_mode="MOCK"),
        )
        self.assertFalse(result["coverage_complete"])
        self.assertEqual(result["status"], "PARTIAL")

    async def test_insufficient_evidence_is_not_a_complete_clear_result(self):
        payload = {
            "assessment": "insufficient_evidence",
            "signals": [],
            "limitations": ["ambiguous_context"],
        }
        result = await analyze(
            PreparedText("Bạn giúp mình chuyện này nhé."),
            AssistantContext(provider=Provider(payload), analysis_mode="MOCK"),
        )
        self.assertEqual(result["status"], "PARTIAL")
        self.assertFalse(result["coverage_complete"])

    async def test_invalid_schema_falls_back_without_removing_rule(self):
        payload = observation("SA_OTP_REQUEST", SCAM)
        payload["signals"][0]["hard"] = True
        result = await analyze(
            PreparedText(SCAM),
            AssistantContext(provider=Provider(payload), analysis_mode="MOCK"),
        )
        self.assertEqual(result["error_code"], "INVALID_PROVIDER_OUTPUT")
        self.assertTrue(result["signals"][0]["hard"])
        self.assertFalse(result["coverage_complete"])

    async def test_fabricated_or_negation_stripped_quotes_leave_coverage_incomplete(
        self,
    ):
        for source, quote in [
            (SCAM, "Mật khẩu của bạn đã bị lộ"),
            ("Không gửi mã OTP cho tôi.", "gửi mã OTP cho tôi"),
        ]:
            result = await analyze(
                PreparedText(source),
                AssistantContext(
                    provider=Provider(observation("SA_OTP_REQUEST", quote)),
                    analysis_mode="MOCK",
                ),
            )
            self.assertFalse(result["coverage_complete"])
            self.assertEqual(result["error_code"], "INVALID_PROVIDER_OUTPUT")

    async def test_timeout_is_single_call_and_keeps_rule(self):
        provider = Provider(delay=0.05)
        result = await analyze(
            PreparedText(SCAM),
            AssistantContext(provider=provider, analysis_mode="MOCK", timeout_seconds=0.001),
        )
        self.assertEqual(result["error_code"], "PROVIDER_TIMEOUT")
        self.assertEqual(len(provider.calls), 1)
        self.assertTrue(result["signals"][0]["hard"])

    async def test_exception_text_does_not_escape(self):
        result = await analyze(
            PreparedText(SCAM),
            AssistantContext(
                provider=Provider(error=RuntimeError("private credential and path")),
                analysis_mode="MOCK",
            ),
        )
        self.assertEqual(result["error_code"], "PROVIDER_UNAVAILABLE")
        self.assertNotIn("private credential", json.dumps(result))

    async def test_allowlisted_budget_code_preserved(self):
        class BudgetError(Exception):
            code = "BUDGET_EXCEEDED"

        result = await analyze(
            PreparedText(SCAM),
            AssistantContext(provider=Provider(error=BudgetError()), analysis_mode="MOCK"),
        )
        self.assertEqual(result["error_code"], "BUDGET_EXCEEDED")

    async def test_cancellation_is_not_swallowed(self):
        provider = Provider(delay=30)
        task = asyncio.create_task(
            analyze(
                PreparedText(SCAM),
                AssistantContext(provider=provider, analysis_mode="MOCK"),
            )
        )
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task

    async def test_shared_context_forwarded_by_identity(self):
        global_context = object()
        provider = Provider()
        await analyze(
            PreparedText("Chào bạn."),
            AssistantContext(
                provider=provider, analysis_mode="MOCK", provider_context=global_context
            ),
        )
        self.assertIs(provider.calls[0]["context"], global_context)

    async def test_privacy_before_provider_and_output(self):
        text = (
            "Gửi mã OTP: 123456, mật khẩu: fakepass99 tới 0912345678, "
            "tài khoản 123456789012, a@example.invalid; "
            "https://u:secret@bank.example/reset/token-secret?token=private#secret"
        )
        provider = Provider()
        result = await analyze(
            PreparedText(text),
            AssistantContext(provider=provider, analysis_mode="MOCK"),
        )
        outbound = json.dumps(provider.calls[0]["content"])
        public = json.dumps(result)
        for raw in [
            "123456",
            "fakepass99",
            "0912345678",
            "123456789012",
            "a@example.invalid",
            "token-secret",
            "token=private",
            "u:secret",
        ]:
            self.assertNotIn(raw, outbound)
            self.assertNotIn(raw, public)

    async def test_mask_failure_prevents_ai_call(self):
        for hook in [None, broken_mask, lambda _: None]:
            provider = Provider()
            result = await analyze(
                PreparedText(SCAM),
                AssistantContext(provider=provider, analysis_mode="MOCK", mask_text=hook),
            )
            self.assertEqual(provider.calls, [])
            self.assertFalse(result["coverage_complete"])
            self.assertNotIn("private internal", json.dumps(result))

    async def test_entities_callback_validated_and_masked(self):
        context = AssistantContext(
            extract_entities=lambda _: {
                "urls": ["https://user:pw@bank.example/token?secret=x"],
                "phones_masked": ["0912345678"],
                "bank_accounts_masked": ["123456789012"],
            }
        )
        result = await analyze(PreparedText(SCAM), context)
        entities = json.dumps(result["entities"])
        self.assertNotIn("user:pw", entities)
        self.assertNotIn("secret=x", entities)
        self.assertNotIn("0912345678", entities)
        self.assertNotIn("123456789012", entities)

    async def test_bad_entities_callback_cannot_make_complete_result(self):
        for value in [{"urls": [123]}, "wrong shape"]:
            result = await analyze(
                PreparedText("Chào bạn."),
                AssistantContext(
                    provider=Provider(),
                    analysis_mode="MOCK",
                    extract_entities=lambda _, value=value: value,
                ),
            )
            self.assertEqual(result["entities"]["urls"], [])
            self.assertFalse(result["coverage_complete"])

    async def test_empty_too_long_and_bare_url_inputs_do_not_call_ai(self):
        provider = Provider()
        for prepared in [
            PreparedText(None),
            PreparedText(" "),
            PreparedText("a" * 10_001),
            PreparedText(None, input_type="url"),
        ]:
            result = await analyze(
                prepared, AssistantContext(provider=provider, analysis_mode="MOCK")
            )
            self.assertFalse(result["coverage_complete"])
        self.assertEqual(provider.calls, [])

    async def test_guidance_is_short_server_authored_and_honest(self):
        result = await analyze(PreparedText(SCAM), AssistantContext())
        guide = build_guidance(result)
        self.assertLessEqual(len(guide["reasons_vi"]), 3)
        self.assertLessEqual(len(guide["recommendations_vi"]), 3)
        self.assertLessEqual(len(guide["follow_up_questions_vi"]), 2)
        self.assertTrue(
            all(s["kind"] == "background_guidance" for s in guide["background_sources"])
        )
        self.assertNotIn("risk_score", result)
        result = await analyze(PreparedText("Chào bạn."), AssistantContext())
        self.assertIn("Chưa có đủ", build_guidance(result)["reasons_vi"][0])


def test_context_limits_are_finite_and_bounded():
    for timeout in [0, -1, 31, float("nan"), float("inf"), True]:
        try:
            AssistantContext(timeout_seconds=timeout)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid timeout accepted")
    for value in [0, 10_001, True]:
        try:
            AssistantContext(text_max_chars=value)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid text bound accepted")


def test_redaction_handles_unicode_and_secret_shapes_without_real_secrets():
    fake = "AIza" + "a1" * 20
    text = "OTP: １２３４５６; ０９１２３４５６７８; " + fake
    masked = safety_redact(text)
    assert "123456" not in masked
    assert "0912345678" not in masked
    assert fake not in masked
    assert safe_evidence("raw secret", broken_mask) == "[BẰNG CHỨNG ĐÃ CHE]"
    assert "provider" not in model_content(mask_text(SCAM), [])
