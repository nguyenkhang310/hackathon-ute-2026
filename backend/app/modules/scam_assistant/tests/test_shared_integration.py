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
