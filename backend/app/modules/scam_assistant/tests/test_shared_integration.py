from unittest import IsolatedAsyncioTestCase

from app.modules.scam_assistant.integration import Observation, analyze_shared
from app.schemas.analysis import PreparedInput
from app.services.context import AnalysisContext
from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import extract_entities


class SharedBindingTests(IsolatedAsyncioTestCase):
    async def test_uses_common_task_schema_and_identical_budget_context(self):
        calls = []

        class Provider:
            async def analyze_structured(self, task, content, response_schema, context):
                calls.append((task, content, response_schema, context))
                context.budget.reserve_call()
                return {
                    "assessment": "has_signals",
                    "signals": [
                        {
                            "code": "SA_OTP_REQUEST",
                            "quote": "Gửi mã OTP cho tôi",
                            "confidence": "high",
                        }
                    ],
                    "limitations": [],
                }

        context = AnalysisContext(
            mask_text=mask_text,
            extract_entities=extract_entities,
            provider=Provider(),
            analysis_mode="REAL",
            external_ai_allowed=True,
            reviewed_hard_rules=frozenset({"SA_OTP_REQUEST"}),
        )
        result = await analyze_shared(
            PreparedInput(
                input_type="text",
                text="Gửi mã OTP cho tôi",
                extraction_complete=True,
                extraction_source="user_text",
            ),
            context,
        )
        self.assertTrue(result.coverage_complete)
        self.assertEqual(calls[0][0], "analyze_scam")
        self.assertIs(calls[0][2], Observation)
        self.assertIs(calls[0][3], context)
        self.assertEqual(context.budget.calls_used, 1)
        self.assertTrue(result.signals[0].hard)

    async def test_unreviewed_hard_disabled_and_rule_outage_incomplete(self):
        context = AnalysisContext(mask_text=mask_text, extract_entities=extract_entities)
        result = await analyze_shared(
            PreparedInput(input_type="text", text="Gửi mã OTP cho tôi", extraction_complete=True),
            context,
        )
        self.assertFalse(result.signals[0].hard)
        self.assertFalse(result.coverage_complete)

    async def test_protective_advice_has_no_signals_in_shared_flow(self):
        class Provider:
            async def analyze_structured(self, task, content, response_schema, context):
                return {"assessment": "no_clear_signals", "signals": [], "limitations": []}

        for text in (
            "Không nên tiết lộ hay gửi mã OTP cho người lạ.",
            "Không nên tiết lộ hay gửi mật khẩu cho người lạ.",
            "Đừng tiết lộ hoặc cung cấp mật khẩu cho bất kỳ ai.",
        ):
            with self.subTest(text=text):
                context = AnalysisContext(
                    mask_text=mask_text,
                    extract_entities=extract_entities,
                    provider=Provider(),
                    analysis_mode="REAL",
                    external_ai_allowed=True,
                    reviewed_hard_rules=frozenset({"SA_OTP_REQUEST", "SA_PASSWORD_REQUEST"}),
                )
                result = await analyze_shared(
                    PreparedInput(
                        input_type="text",
                        text=text,
                        extraction_complete=True,
                        extraction_source="user_text",
                    ),
                    context,
                )
                self.assertEqual(result.status, "SUCCEEDED")
                self.assertTrue(result.coverage_complete)
                self.assertEqual(result.signals, [])

    async def test_rule_only_evidence_redacts_assigned_secrets_without_losing_warning(self):
        for label in ("token", "api_key", "secret", "Authorization"):
            with self.subTest(label=label):
                secret = "synthetic-private-value"
                context = AnalysisContext(
                    mask_text=mask_text,
                    extract_entities=extract_entities,
                    reviewed_hard_rules=frozenset({"SA_OTP_REQUEST"}),
                )
                result = await analyze_shared(
                    PreparedInput(
                        input_type="text",
                        text=f"Gửi mã OTP cho tôi, {label}={secret} để xác minh.",
                        extraction_complete=True,
                    ),
                    context,
                )
                self.assertEqual(result.status, "PARTIAL")
                self.assertEqual(result.error_code, "PROVIDER_UNAVAILABLE")
                self.assertTrue(any(signal.hard for signal in result.signals))
                self.assertNotIn(secret, result.model_dump_json())
                self.assertTrue(all(secret not in signal.evidence for signal in result.signals))
