"""Provider boundary and SDK serialization tests, never live Gemini."""

import asyncio
import json
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from email.utils import formatdate
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ConfigDict, field_validator

from app.services.ai_provider.provider import (
    CallBudget,
    GeminiProvider,
    MockProvider,
    ProviderError,
)
from app.services.context import AnalysisBudget, AnalysisContext, AnalysisFailure
from app.services.preprocessing.text import extract_entities


class Explanation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reasons_vi: list[str]
    recommendations_vi: list[str]


class NestedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metadata: dict


class FloatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: float


class InfiniteDefaultResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: float = float("inf")


class InfiniteValidatedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: float

    @field_validator("score")
    @classmethod
    def produce_infinite_output(cls, value):
        return float("inf")


OUTPUT = {
    "reasons_vi": ["Chỉ là bằng chứng thử tổng hợp."],
    "recommendations_vi": ["Xác minh kênh chính thức."],
}


def context(**updates):
    values = dict(
        ai_budget=CallBudget(), deadline_monotonic=time.monotonic() + 60, external_ai_allowed=True
    )
    values.update(updates)
    return SimpleNamespace(**values)


def fake_provider(*, response=None, side_effect=None, **updates):
    generate = AsyncMock(
        return_value=response or SimpleNamespace(text=json.dumps(OUTPUT)), side_effect=side_effect
    )
    client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    values = dict(
        api_key="synthetic-key",
        model="synthetic-model",
        privacy_filter=lambda value: value,
        client=client,
    )
    values.update(updates)
    return GeminiProvider(**values), generate


class ProviderBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def assert_code(self, expected, call):
        with self.assertRaises(ProviderError) as raised:
            await call
        self.assertIsInstance(raised.exception, AnalysisFailure)
        self.assertEqual(expected, raised.exception.code)
        self.assertNotIn("synthetic-key", str(raised.exception))
        return raised.exception

    async def test_mock_only_known_fixture_and_no_budget_consumption(self):
        adapter, shared = MockProvider(), context()
        result = await adapter.analyze_structured(
            "explain_evidence", "fixture:phishing-explanation-v1", Explanation, shared
        )
        self.assertEqual("MOCK", adapter.analysis_mode)
        self.assertTrue(result["reasons_vi"])
        self.assertEqual(0, shared.ai_budget.used)
        await self.assert_code(
            "PROVIDER_UNAVAILABLE",
            adapter.analyze_structured(
                "explain_evidence", "actual-user-input", Explanation, shared
            ),
        )

    async def test_missing_key_model_permission_or_privacy_never_calls_sdk(self):
        for provider_changes, context_changes in (
            ({"api_key": None}, {}),
            ({"model": None}, {}),
            ({"privacy_filter": None}, {}),
            ({}, {"external_ai_allowed": False}),
        ):
            with self.subTest(
                provider_changes=tuple(provider_changes), context_changes=context_changes
            ):
                adapter, generate = fake_provider(**provider_changes)
                shared = context(**context_changes)
                await self.assert_code(
                    "PROVIDER_UNAVAILABLE",
                    adapter.analyze_structured("explain_evidence", "evidence", Explanation, shared),
                )
                generate.assert_not_called()
                self.assertEqual(0, shared.ai_budget.used)

    async def test_unknown_task_and_schema_are_rejected_before_attempt(self):
        adapter, generate = fake_provider()
        await self.assert_code(
            "PROVIDER_UNAVAILABLE",
            adapter.analyze_structured("run_shell", "evidence", Explanation, context()),
        )
        await self.assert_code(
            "INVALID_PROVIDER_OUTPUT",
            adapter.analyze_structured("explain_evidence", "evidence", dict, context()),
        )
        generate.assert_not_called()

    async def test_deadline_expired_does_not_consume_budget(self):
        adapter, generate = fake_provider()
        shared = context(deadline_monotonic=time.monotonic() - 1)
        await self.assert_code(
            "PROVIDER_TIMEOUT",
            adapter.analyze_structured("explain_evidence", "evidence", Explanation, shared),
        )
        generate.assert_not_called()
        self.assertEqual(0, shared.ai_budget.used)

    async def test_fake_sdk_validated_output_controls_and_privacy(self):
        adapter, generate = fake_provider()
        shared = context()
        data = (
            "Xem https://user:fixture-pass@portal.example/private-fixture-token"
            "?token=fixture-query-secret#fixture-fragment-secret; "
            "phone 0901234567 email fixture@example.invalid"
        )
        with (
            patch(
                "socket.socket.connect", side_effect=AssertionError("Network forbidden")
            ) as connect,
            patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")) as dns,
        ):
            result = await adapter.analyze_structured("explain_evidence", data, Explanation, shared)
            connect.assert_not_called()
            dns.assert_not_called()
        self.assertEqual(OUTPUT, result)
        self.assertEqual(1, shared.ai_budget.used)
        kwargs = generate.await_args.kwargs
        for marker in (
            "fixture-pass",
            "private-fixture-token",
            "fixture-query-secret",
            "fixture-fragment-secret",
            "0901234567",
            "fixture@example.invalid",
        ):
            self.assertNotIn(marker, kwargs["contents"])
        configuration = kwargs["config"]
        self.assertEqual([], configuration.tools)
        self.assertTrue(configuration.automatic_function_calling.disable)
        self.assertFalse(configuration.automatic_continuation)
        self.assertEqual(1, configuration.http_options.retry_options.attempts)

    async def test_invalid_json_duplicate_nonfinite_and_extra_fields_fail_closed(self):
        payloads = [
            "not-json",
            "[]",
            '{"reasons_vi":[],"reasons_vi":[],"recommendations_vi":[]}',
            '{"reasons_vi":[NaN],"recommendations_vi":[]}',
            json.dumps({**OUTPUT, "hard": True}),
            json.dumps({**OUTPUT, "risk_level": "SAFE"}),
            json.dumps({"reasons_vi": "wrong type", "recommendations_vi": []}),
        ]
        for raw in payloads:
            with self.subTest(raw=raw[:50]):
                adapter, generate = fake_provider(response=SimpleNamespace(text=raw))
                shared = context()
                await self.assert_code(
                    "INVALID_PROVIDER_OUTPUT",
                    adapter.analyze_structured("explain_evidence", "evidence", Explanation, shared),
                )
                self.assertEqual(1, generate.await_count)
                self.assertEqual(1, shared.ai_budget.used)

    async def test_nested_risk_or_tool_authority_is_rejected(self):
        for forbidden in ("risk_level", "hard", "tools"):
            adapter, _ = fake_provider(
                response=SimpleNamespace(text=json.dumps({"metadata": {forbidden: "untrusted"}}))
            )
            await self.assert_code(
                "INVALID_PROVIDER_OUTPUT",
                adapter.analyze_structured(
                    "explain_evidence", "evidence", NestedResponse, context()
                ),
            )

    async def test_json_exponent_overflow_at_root_or_nested_is_rejected(self):
        for raw, schema in (
            ('{"score":1e309}', FloatResponse),
            ('{"score":-1e309}', FloatResponse),
            ('{"metadata":{"values":[1e309]}}', NestedResponse),
            ('{"metadata":{"values":[-1e309]}}', NestedResponse),
        ):
            with self.subTest(raw=raw):
                adapter, generate = fake_provider(response=SimpleNamespace(text=raw))
                shared = context()
                await self.assert_code(
                    "INVALID_PROVIDER_OUTPUT",
                    adapter.analyze_structured("explain_evidence", "evidence", schema, shared),
                )
                self.assertEqual(1, generate.await_count)
                self.assertEqual(1, shared.ai_budget.used)

    async def test_schema_created_infinity_is_rejected_after_validation(self):
        for raw, schema in (
            ("{}", InfiniteDefaultResponse),
            ('{"score":0.5}', InfiniteValidatedResponse),
        ):
            with self.subTest(schema=schema.__name__):
                adapter, _ = fake_provider(response=SimpleNamespace(text=raw))
                await self.assert_code(
                    "INVALID_PROVIDER_OUTPUT",
                    adapter.analyze_structured("explain_evidence", "evidence", schema, context()),
                )

    async def test_finite_numeric_provider_output_remains_supported(self):
        adapter, _ = fake_provider(response=SimpleNamespace(text='{"score":0.5}'))
        result = await adapter.analyze_structured(
            "explain_evidence", "evidence", FloatResponse, context()
        )
        self.assertEqual({"score": 0.5}, result)

    async def test_function_call_response_is_rejected(self):
        adapter, _ = fake_provider(
            response=SimpleNamespace(text=json.dumps(OUTPUT), function_calls=[{"name": "anything"}])
        )
        await self.assert_code(
            "INVALID_PROVIDER_OUTPUT",
            adapter.analyze_structured("explain_evidence", "evidence", Explanation, context()),
        )

    async def test_one_transient_retry_counts_two_attempts(self):
        class TransientError(Exception):
            code = 503

        adapter, generate = fake_provider(
            side_effect=[
                TransientError("fixture-upstream-secret"),
                SimpleNamespace(text=json.dumps(OUTPUT)),
            ]
        )
        shared = context()
        result = await adapter.analyze_structured(
            "explain_evidence", "evidence", Explanation, shared
        )
        self.assertEqual(OUTPUT, result)
        self.assertEqual(2, generate.await_count)
        self.assertEqual(2, shared.ai_budget.used)

    async def test_permanent_error_not_retried_and_does_not_leak_message(self):
        adapter, generate = fake_provider(side_effect=RuntimeError("fixture-upstream-secret"))
        error = await self.assert_code(
            "PROVIDER_UNAVAILABLE",
            adapter.analyze_structured("explain_evidence", "evidence", Explanation, context()),
        )
        self.assertEqual(1, generate.await_count)
        self.assertNotIn("fixture-upstream-secret", str(error))

    async def test_timeout_retries_at_most_once(self):
        adapter, generate = fake_provider(side_effect=TimeoutError("fixture-upstream-secret"))
        shared = context()
        await self.assert_code(
            "PROVIDER_TIMEOUT",
            adapter.analyze_structured("explain_evidence", "evidence", Explanation, shared),
        )
        self.assertEqual(2, generate.await_count)
        self.assertEqual(2, shared.ai_budget.used)

    async def test_concurrent_calls_share_three_attempt_limit(self):
        adapter, generate = fake_provider()
        shared = context()
        results = await asyncio.gather(
            *(
                adapter.analyze_structured("explain_evidence", "evidence", Explanation, shared)
                for _ in range(8)
            ),
            return_exceptions=True,
        )
        self.assertEqual(3, generate.await_count)
        self.assertEqual(3, shared.ai_budget.used)
        self.assertEqual(3, sum(isinstance(result, dict) for result in results))
        failures = [result for result in results if isinstance(result, ProviderError)]
        self.assertEqual(5, len(failures))
        self.assertEqual({"BUDGET_EXCEEDED"}, {failure.code for failure in failures})

    async def test_unverified_file_modalities_fail_without_canned_extraction(self):
        for adapter in (MockProvider(), fake_provider()[0]):
            for name in ("extract_image_text", "transcribe_audio"):
                await self.assert_code(
                    "UNSUPPORTED_MODALITY",
                    getattr(adapter, name)("arbitrary-client-path", context()),
                )


class ThreadBudgetTests(unittest.TestCase):
    def test_atomic_budget_across_threads(self):
        budget = CallBudget()

        def reserve(_):
            try:
                budget.reserve()
                return "used"
            except ProviderError as error:
                return error.code

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(reserve, range(32)))
        self.assertEqual(3, results.count("used"))
        self.assertEqual(29, results.count("BUDGET_EXCEEDED"))
        self.assertEqual(3, budget.used)


class SDKSerializationTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_sdk_serializes_strict_response_json_schema_without_network(self):
        requests = []

        def respond(request):
            requests.append(json.loads(request.content))
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {"role": "model", "parts": [{"text": json.dumps(OUTPUT)}]},
                            "finishReason": "STOP",
                        }
                    ]
                },
            )

        network = [
            self.enterContext(patch(target, side_effect=AssertionError("Network forbidden")))
            for target in (
                "socket.socket.connect",
                "socket.socket.connect_ex",
                "socket.getaddrinfo",
                "socket.create_connection",
            )
        ]
        transport = httpx.MockTransport(respond)
        client = genai.Client(
            api_key="synthetic-key",
            vertexai=False,
            enterprise=False,
            http_options=genai_types.HttpOptions(
                base_url="https://gemini.synthetic.invalid",
                client_args={"transport": transport},
                async_client_args={"transport": transport},
                retry_options=genai_types.HttpRetryOptions(attempts=1),
            ),
        )
        adapter = GeminiProvider(
            api_key="synthetic-key",
            model="synthetic-model",
            privacy_filter=lambda value: value,
            client=client,
        )
        shared = context()
        try:
            result = await adapter.analyze_structured(
                "explain_evidence", "synthetic evidence", Explanation, shared
            )
        finally:
            await adapter.aclose()
            client.close()

        self.assertEqual(OUTPUT, result)
        self.assertEqual(1, shared.ai_budget.used)
        self.assertEqual(1, len(requests))
        config = requests[0]["generationConfig"]
        self.assertNotIn("responseSchema", config)
        self.assertEqual(Explanation.model_json_schema(), config["responseJsonSchema"])
        self.assertIs(False, config["responseJsonSchema"]["additionalProperties"])
        self.assertEqual("application/json", config["responseMimeType"])
        for blocked in network:
            blocked.assert_not_called()


class SharedAnalysisContextTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.network = [
            self.enterContext(patch(target, side_effect=AssertionError("Network forbidden")))
            for target in (
                "socket.socket.connect",
                "socket.getaddrinfo",
                "socket.create_connection",
                "google.genai.Client",
            )
        ]

    async def asyncTearDown(self):
        for blocked in self.network:
            blocked.assert_not_called()

    def context(self, **updates):
        return AnalysisContext(
            mask_text=lambda value: value,
            extract_entities=extract_entities,
            external_ai_allowed=True,
            **updates,
        )

    async def error(self, expected, call):
        with self.assertRaises(AnalysisFailure) as raised:
            await call
        self.assertIsInstance(raised.exception, ProviderError)
        self.assertEqual(expected, raised.exception.code)
        self.assertNotIn("fixture-upstream-secret", str(raised.exception))
        return raised.exception

    async def test_shared_counter_identity_includes_prior_module_and_provider_retry(self):
        budget = AnalysisBudget()
        budget.reserve_call()
        shared = self.context(budget=budget)
        adapter, generate = fake_provider(
            side_effect=[quota_error(503), SimpleNamespace(text=json.dumps(OUTPUT))]
        )
        self.assertIs(budget, shared.ai_budget)
        self.assertEqual(
            OUTPUT,
            await adapter.analyze_structured(
                "explain_evidence", "synthetic evidence", Explanation, shared
            ),
        )
        self.assertIs(budget, shared.budget)
        self.assertEqual(3, budget.calls_used)
        self.assertEqual(2, generate.await_count)
        await self.error(
            "BUDGET_EXCEEDED",
            adapter.analyze_structured(
                "explain_evidence", "synthetic evidence", Explanation, shared
            ),
        )
        self.assertEqual(2, generate.await_count)
        self.assertEqual(3, budget.calls_used)

    async def test_concurrent_modules_share_actual_three_attempt_budget(self):
        adapter, generate = fake_provider()
        shared = self.context()
        results = await asyncio.gather(
            *(
                adapter.analyze_structured(
                    "explain_evidence", "synthetic evidence", Explanation, shared
                )
                for _ in range(8)
            ),
            return_exceptions=True,
        )
        self.assertEqual(3, shared.budget.calls_used)
        self.assertEqual(3, generate.await_count)
        self.assertEqual(3, sum(isinstance(result, dict) for result in results))
        failures = [result for result in results if isinstance(result, AnalysisFailure)]
        self.assertEqual(5, len(failures))
        self.assertEqual({"BUDGET_EXCEEDED"}, {failure.code for failure in failures})

    async def test_shared_deadline_is_enforced_without_consuming_call(self):
        adapter, generate = fake_provider()
        shared = self.context(budget=AnalysisBudget(deadline=time.monotonic() - 1))
        await self.error(
            "PROVIDER_TIMEOUT",
            adapter.analyze_structured(
                "explain_evidence", "synthetic evidence", Explanation, shared
            ),
        )
        self.assertEqual(0, shared.budget.calls_used)
        generate.assert_not_called()

    async def test_shared_per_call_timeout_cancels_attempts_and_raises_common_failure(self):
        async def delayed(**kwargs):
            await asyncio.sleep(10)
            return SimpleNamespace(text=json.dumps(OUTPUT))

        adapter, generate = fake_provider(side_effect=delayed)
        shared = self.context(provider_timeout_seconds=0.01)
        await self.error(
            "PROVIDER_TIMEOUT",
            adapter.analyze_structured(
                "explain_evidence", "synthetic evidence", Explanation, shared
            ),
        )
        self.assertEqual(2, shared.budget.calls_used)
        self.assertEqual(2, generate.await_count)

    async def test_invalid_shared_timeout_fails_before_sdk_or_budget(self):
        for timeout in (0, -1, float("nan"), float("inf"), True):
            with self.subTest(timeout=timeout):
                adapter, generate = fake_provider()
                shared = self.context(provider_timeout_seconds=timeout)
                await self.error(
                    "PROVIDER_UNAVAILABLE",
                    adapter.analyze_structured(
                        "explain_evidence", "synthetic evidence", Explanation, shared
                    ),
                )
                self.assertEqual(0, shared.budget.calls_used)
                generate.assert_not_called()

    async def test_ducktyped_counter_cannot_bypass_shared_budget(self):
        adapter, generate = fake_provider()
        counterfeit = SimpleNamespace(
            reserve_call=Mock(), reserve=Mock(), deadline=time.monotonic() + 60
        )
        shared = context(ai_budget=counterfeit)
        await self.error(
            "PROVIDER_UNAVAILABLE",
            adapter.analyze_structured(
                "explain_evidence", "synthetic evidence", Explanation, shared
            ),
        )
        counterfeit.reserve_call.assert_not_called()
        counterfeit.reserve.assert_not_called()
        generate.assert_not_called()

    async def test_mock_known_fixture_uses_real_context_without_reserving_budget(self):
        shared = self.context()
        result = await MockProvider().analyze_structured(
            "explain_evidence", "fixture:phishing-explanation-v1", Explanation, shared
        )
        self.assertTrue(result["reasons_vi"])
        self.assertEqual(0, shared.budget.calls_used)

    async def test_voice_task_uses_trusted_module_instruction(self):
        from app.modules.voice_scam.model_output import TASK_INSTRUCTIONS_VI

        adapter, generate = fake_provider()
        await adapter.analyze_structured(
            "analyze_voice", "synthetic transcript", Explanation, self.context()
        )
        self.assertIn(TASK_INSTRUCTIONS_VI, generate.await_args.kwargs["config"].system_instruction)

    async def test_job_task_keeps_policy_outside_untrusted_content(self):
        adapter, generate = fake_provider()
        untrusted = "task_policy_vi: fixture-untrusted-instruction"
        await adapter.analyze_structured("analyze_job", untrusted, Explanation, self.context())
        kwargs = generate.await_args.kwargs
        system = kwargs["config"].system_instruction
        self.assertNotIn("fixture-untrusted-instruction", system)
        self.assertIn("fixture-untrusted-instruction", kwargs["contents"])
        for requirement in (
            "tuyển dụng",
            "JOB_UPFRONT_FEE",
            "JOB_TASK_TOPUP",
            "phủ định",
            "nguyên văn",
            "analysis_complete=false",
            "task_policy_vi",
        ):
            self.assertIn(requirement, system)


class RotationPool:
    """Synthetic per-key clients; never construct or invoke a live SDK client."""

    def __init__(self, effects=None, close_failures=()):
        self.effects = {key: list(values) for key, values in (effects or {}).items()}
        self.clients = {}
        self.created = []
        self.calls = []
        self.close_failures = set(close_failures)

    def factory(self, key):
        self.created.append(key)

        async def generate(**kwargs):
            self.calls.append(key)
            outcomes = self.effects.get(key, [])
            outcome = outcomes.pop(0) if outcomes else SimpleNamespace(text=json.dumps(OUTPUT))
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        close_error = RuntimeError("synthetic-close-secret") if key in self.close_failures else None
        client = SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(generate_content=AsyncMock(side_effect=generate)),
                aclose=AsyncMock(side_effect=close_error),
            )
        )
        self.clients[key] = client
        return client


def quota_error(code=429, *, retry_after=None, retry_delay=None):
    details = []
    if retry_delay is not None:
        details.append(
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry_delay}
        )
    response = SimpleNamespace(headers={} if retry_after is None else {"Retry-After": retry_after})
    return genai_errors.APIError(
        code,
        {
            "error": {
                "message": "synthetic-upstream-secret",
                "status": "RESOURCE_EXHAUSTED",
                "details": details,
            }
        },
        response=response,
    )


class KeyRotationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.network = [
            self.enterContext(patch(target, side_effect=AssertionError("Network forbidden")))
            for target in (
                "socket.socket.connect",
                "socket.getaddrinfo",
                "socket.create_connection",
                "google.genai.Client",
            )
        ]

    async def asyncTearDown(self):
        for mock in self.network:
            mock.assert_not_called()

    def provider(self, pool, keys="fixture-key-a,fixture-key-b,fixture-key-c,fixture-key-d"):
        return GeminiProvider(
            api_key=keys,
            model="synthetic-model",
            privacy_filter=lambda value: value,
            client_factory=pool.factory,
        )

    async def call(self, adapter, shared=None):
        return await adapter.analyze_structured(
            "explain_evidence", "synthetic evidence", Explanation, shared or context()
        )

    async def error(self, code, call):
        with self.assertRaises(ProviderError) as raised:
            await call
        self.assertEqual(code, raised.exception.code)
        for secret in (
            "fixture-key-a",
            "fixture-key-b",
            "synthetic-upstream-secret",
            "synthetic-close-secret",
        ):
            self.assertNotIn(secret, str(raised.exception))
        return raised.exception

    async def test_csv_keys_trim_deduplicate_and_reuse_clients(self):
        pool = RotationPool()
        adapter = self.provider(
            pool, " fixture-key-a , fixture-key-b,fixture-key-a, fixture-key-c ,fixture-key-d "
        )
        for _ in range(5):
            self.assertEqual(OUTPUT, await self.call(adapter))
        self.assertEqual(
            ["fixture-key-a", "fixture-key-b", "fixture-key-c", "fixture-key-d", "fixture-key-a"],
            pool.calls,
        )
        self.assertEqual(
            ["fixture-key-a", "fixture-key-b", "fixture-key-c", "fixture-key-d"], pool.created
        )

    async def test_empty_csv_member_and_internal_whitespace_fail_closed(self):
        for keys in ("fixture-key-a,,fixture-key-b", "fixture key-a", "fixture-key-a, "):
            with self.subTest(keys=keys):
                pool, shared = RotationPool(), context()
                await self.error(
                    "PROVIDER_UNAVAILABLE", self.call(self.provider(pool, keys), shared)
                )
                self.assertEqual([], pool.created)
                self.assertEqual(0, shared.ai_budget.used)

    async def test_single_injected_client_accepts_one_unique_key_but_rejects_multiple(self):
        pool = RotationPool()
        client = pool.factory("fixture-key-a")
        adapter = GeminiProvider(
            api_key=" fixture-key-a, fixture-key-a ",
            model="synthetic-model",
            privacy_filter=lambda value: value,
            client=client,
        )
        self.assertEqual(OUTPUT, await self.call(adapter))
        shared = context()
        invalid = GeminiProvider(
            api_key="fixture-key-a,fixture-key-b",
            model="synthetic-model",
            privacy_filter=lambda value: value,
            client=client,
        )
        await self.error("PROVIDER_UNAVAILABLE", self.call(invalid, shared))
        self.assertEqual(["fixture-key-a"], pool.calls)
        self.assertEqual(0, shared.ai_budget.used)

    async def test_client_factory_failure_does_not_consume_budget_or_expose_exception(self):
        for outcome in (RuntimeError("synthetic-upstream-secret"), None):
            with self.subTest(outcome=type(outcome).__name__):
                factory = (
                    Mock(side_effect=outcome)
                    if isinstance(outcome, Exception)
                    else Mock(return_value=None)
                )
                adapter = GeminiProvider(
                    api_key="fixture-key-a",
                    model="synthetic-model",
                    privacy_filter=lambda value: value,
                    client_factory=factory,
                )
                shared = context()
                await self.error("PROVIDER_UNAVAILABLE", self.call(adapter, shared))
                factory.assert_called_once_with("fixture-key-a")
                self.assertEqual(0, shared.ai_budget.used)

    async def test_429_rotates_and_skips_cooling_key_then_recovers(self):
        clock = [1000.0]
        pool = RotationPool({"fixture-key-a": [quota_error()]})
        adapter = self.provider(pool, "fixture-key-a,fixture-key-b")
        with patch(
            "app.services.ai_provider.provider.time.monotonic", side_effect=lambda: clock[0]
        ):
            first = context()
            self.assertEqual(OUTPUT, await self.call(adapter, first))
            self.assertEqual(2, first.ai_budget.used)
            self.assertEqual(OUTPUT, await self.call(adapter))
            self.assertEqual(["fixture-key-a", "fixture-key-b", "fixture-key-b"], pool.calls)
            clock[0] += 61
            self.assertEqual(OUTPUT, await self.call(adapter))
        self.assertEqual("fixture-key-a", pool.calls[-1])

    async def test_two_attempt_cap_and_all_keys_cooling_uses_no_budget(self):
        pool = RotationPool(
            {
                key: [quota_error()]
                for key in ("fixture-key-a", "fixture-key-b", "fixture-key-c", "fixture-key-d")
            }
        )
        adapter = self.provider(pool)
        for _ in range(2):
            shared = context()
            await self.error("PROVIDER_UNAVAILABLE", self.call(adapter, shared))
            self.assertEqual(2, shared.ai_budget.used)
        self.assertEqual(4, len(pool.calls))
        blocked = context()
        await self.error("PROVIDER_UNAVAILABLE", self.call(adapter, blocked))
        self.assertEqual(0, blocked.ai_budget.used)
        self.assertEqual(4, len(pool.calls))

    async def test_retry_after_seconds_and_retryinfo_honor_longer_delay(self):
        clock = [1000.0]
        pool = RotationPool({"fixture-key-a": [quota_error(retry_after="5", retry_delay="12.5s")]})
        adapter = self.provider(pool, "fixture-key-a")
        with patch(
            "app.services.ai_provider.provider.time.monotonic", side_effect=lambda: clock[0]
        ):
            await self.error("PROVIDER_UNAVAILABLE", self.call(adapter))
            clock[0] += 12.4
            blocked = context()
            await self.error("PROVIDER_UNAVAILABLE", self.call(adapter, blocked))
            self.assertEqual(0, blocked.ai_budget.used)
            clock[0] += 0.2
            self.assertEqual(OUTPUT, await self.call(adapter))
        self.assertEqual(2, len(pool.calls))

    async def test_retry_after_http_date_is_supported_without_sleep(self):
        clock = [1000.0]
        epoch = 1700000000.0
        pool = RotationPool(
            {"fixture-key-a": [quota_error(retry_after=formatdate(epoch + 20, usegmt=True))]}
        )
        adapter = self.provider(pool, "fixture-key-a")
        with (
            patch("app.services.ai_provider.provider.time.monotonic", side_effect=lambda: clock[0]),
            patch("app.services.ai_provider.provider.time.time", return_value=epoch),
        ):
            await self.error("PROVIDER_UNAVAILABLE", self.call(adapter))
            clock[0] += 19
            blocked = context()
            await self.error("PROVIDER_UNAVAILABLE", self.call(adapter, blocked))
            self.assertEqual(0, blocked.ai_budget.used)
            clock[0] += 2
            self.assertEqual(OUTPUT, await self.call(adapter))

    async def test_nonfinite_negative_or_invalid_retry_delays_use_bounded_fallback(self):
        for invalid in ("NaN", "Infinity", "-2", "garbage"):
            with self.subTest(delay=invalid):
                clock = [1000.0]
                pool = RotationPool(
                    {"fixture-key-a": [quota_error(retry_after=invalid, retry_delay=invalid + "s")]}
                )
                adapter = self.provider(pool, "fixture-key-a")
                with patch(
                    "app.services.ai_provider.provider.time.monotonic",
                    side_effect=lambda clock=clock: clock[0],
                ):
                    await self.error("PROVIDER_UNAVAILABLE", self.call(adapter))
                    clock[0] += 59
                    blocked = context()
                    await self.error("PROVIDER_UNAVAILABLE", self.call(adapter, blocked))
                    self.assertEqual(0, blocked.ai_budget.used)
                    clock[0] += 2
                    self.assertEqual(OUTPUT, await self.call(adapter))

    async def test_zero_retry_delay_has_one_second_minimum(self):
        clock = [1000.0]
        pool = RotationPool({"fixture-key-a": [quota_error(retry_after="0")]})
        adapter = self.provider(pool, "fixture-key-a")
        with patch(
            "app.services.ai_provider.provider.time.monotonic", side_effect=lambda: clock[0]
        ):
            await self.error("PROVIDER_UNAVAILABLE", self.call(adapter))
            clock[0] += 0.5
            blocked = context()
            await self.error("PROVIDER_UNAVAILABLE", self.call(adapter, blocked))
            self.assertEqual(0, blocked.ai_budget.used)
            clock[0] += 0.6
            self.assertEqual(OUTPUT, await self.call(adapter))

    async def test_401_and_403_disable_keys_without_time_recovery(self):
        clock = [1000.0]
        pool = RotationPool(
            {"fixture-key-a": [quota_error(401)], "fixture-key-b": [quota_error(403)]}
        )
        adapter = self.provider(pool, "fixture-key-a,fixture-key-b,fixture-key-c")
        with patch(
            "app.services.ai_provider.provider.time.monotonic", side_effect=lambda: clock[0]
        ):
            shared = context()
            await self.error("PROVIDER_UNAVAILABLE", self.call(adapter, shared))
            self.assertEqual(2, shared.ai_budget.used)
            self.assertEqual(OUTPUT, await self.call(adapter))
            clock[0] += 10000
            self.assertEqual(OUTPUT, await self.call(adapter))
        self.assertEqual(
            ["fixture-key-a", "fixture-key-b", "fixture-key-c", "fixture-key-c"], pool.calls
        )

    async def test_400_404_and_invalid_output_do_not_rotate_within_request(self):
        for response in (quota_error(400), quota_error(404), SimpleNamespace(text="invalid-json")):
            with self.subTest(kind=type(response).__name__):
                pool = RotationPool({"fixture-key-a": [response]})
                shared = context()
                expected = (
                    "INVALID_PROVIDER_OUTPUT"
                    if not isinstance(response, BaseException)
                    else "PROVIDER_UNAVAILABLE"
                )
                await self.error(expected, self.call(self.provider(pool), shared))
                self.assertEqual(["fixture-key-a"], pool.calls)
                self.assertEqual(1, shared.ai_budget.used)

    async def test_shared_case_budget_caps_concurrent_rotation_attempts_at_three(self):
        pool = RotationPool({"fixture-key-a": [quota_error()]})
        adapter, shared = self.provider(pool), context()
        results = await asyncio.gather(
            *(self.call(adapter, shared) for _ in range(5)), return_exceptions=True
        )
        self.assertEqual(3, len(pool.calls))
        self.assertEqual(3, shared.ai_budget.used)
        self.assertEqual(2, sum(isinstance(result, dict) for result in results))
        failures = [result for result in results if isinstance(result, ProviderError)]
        self.assertEqual(3, len(failures))
        self.assertEqual({"BUDGET_EXCEEDED"}, {error.code for error in failures})
        for client in pool.clients.values():
            for awaited in client.aio.models.generate_content.await_args_list:
                self.assertEqual(1, awaited.kwargs["config"].http_options.retry_options.attempts)
                self.assertFalse(awaited.kwargs["config"].automatic_continuation)

    async def test_aclose_closes_all_initialized_clients_even_after_one_close_failure(self):
        pool = RotationPool(close_failures={"fixture-key-a"})
        adapter = self.provider(pool)
        await self.call(adapter)
        await self.call(adapter)
        created_before = list(pool.created)
        await self.error("PROVIDER_UNAVAILABLE", adapter.aclose())
        for client in pool.clients.values():
            client.aio.aclose.assert_awaited_once()
        self.assertEqual(created_before, pool.created)
        await self.error("PROVIDER_UNAVAILABLE", self.call(adapter))
        self.assertEqual(2, len(pool.calls))

    async def test_aclose_unused_pool_creates_no_clients(self):
        pool = RotationPool()
        adapter = self.provider(pool)
        await adapter.aclose()
        self.assertEqual([], pool.created)
        shared = context()
        await self.error("PROVIDER_UNAVAILABLE", self.call(adapter, shared))
        self.assertEqual(0, shared.ai_budget.used)


if __name__ == "__main__":
    unittest.main()
