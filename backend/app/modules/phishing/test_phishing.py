"""Offline rules and shared-schema integration; no HTTP or live dependency test."""

import asyncio
import json
import unittest
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.modules.phishing import detector, rules
from app.schemas.analysis import ExtractedEntities, ModuleResult, PreparedInput, Signal
from app.services.context import AnalysisContext
from app.services.preprocessing.text import extract_entities


@contextmanager
def forbid_network():
    """Catch attempted network usage as well as successful network calls."""
    with ExitStack() as stack:
        mocks = [
            stack.enter_context(patch(target, side_effect=AssertionError("Network forbidden")))
            for target in (
                "socket.socket.connect",
                "socket.getaddrinfo",
                "socket.create_connection",
                "urllib.request.urlopen",
            )
        ]
        yield
        for mock in mocks:
            mock.assert_not_called()


class URLRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = Path(__file__).with_name("fixtures") / "url_cases.json"
        cls.cases = json.loads(fixture.read_text(encoding="utf-8"))["cases"]

    def test_fifteen_synthetic_url_cases_without_network(self):
        self.assertEqual(15, len(self.cases))
        with forbid_network():
            for case in self.cases:
                with self.subTest(case=case["id"]):
                    raw = case.get(
                        "url",
                        case.get("url_prefix", "")
                        + case.get("repeat", "") * case.get("repeat_count", 0),
                    )
                    if not case["valid"]:
                        with self.assertRaises(rules.URLValidationError):
                            rules.analyze_url(raw)
                        continue
                    result = rules.analyze_url(raw)
                    codes = {item["code"] for item in result["signals"]}
                    if case["expected_codes"]:
                        self.assertTrue(set(case["expected_codes"]).issubset(codes))
                    else:
                        self.assertEqual(set(), codes)
                    self.assertNotIn("risk_level", result)
                    for signal in result["signals"]:
                        self.assertFalse(signal["hard"])
                        self.assertEqual("rule", signal["source"])
                        self.assertEqual("phishing", signal["module"])
                        self.assertLessEqual(len(signal["evidence"]), 320)
                        self.assertIn(signal["severity"], {"low", "medium", "high", "critical"})
                        self.assertIn(signal["confidence"], {"low", "medium", "high"})
                        self.assertTrue(signal["message_vi"])
                        self.assertIn("contributors", signal)

    def test_sensitive_url_parts_do_not_reach_public_output(self):
        raw = self.cases[6]["url"]
        with forbid_network():
            rendered = json.dumps(rules.analyze_url(raw), ensure_ascii=False)
        for marker in (
            "fixture-user",
            "fixture-password",
            "private-fixture-token",
            "fixture-query-secret",
            "fixture-fragment-secret",
        ):
            self.assertNotIn(marker, rendered)
        self.assertNotIn("?", rendered)
        self.assertNotIn("#", rendered)

    def test_invalid_values_have_safe_error_messages(self):
        for raw in (
            None,
            1,
            [],
            "https://fixture-error-secret.example:bad/",
            "javascript:fixture-error-secret",
        ):
            with self.subTest(kind=type(raw).__name__):
                with self.assertRaises(rules.URLValidationError) as raised:
                    rules.validate_url(raw)
                self.assertNotIn("fixture-error-secret", str(raised.exception))

    def test_idn_forms_have_same_normalized_public_origin(self):
        unicode_result = rules.analyze_url("https://bücher.example/")
        punycode_result = rules.analyze_url("https://xn--bcher-kva.example/")
        self.assertEqual(unicode_result["url"], punycode_result["url"])

    def test_psl_depth_includes_multilevel_and_private_suffixes_offline(self):
        cases = (
            ("https://a.b.example.co.uk/", False),
            ("https://a.b.c.example.co.uk/", True),
            ("https://a.b.c.user.blogspot.com/", True),
        )
        with forbid_network():
            for raw, expected in cases:
                with self.subTest(url=raw):
                    codes = {item["code"] for item in rules.analyze_url(raw)["signals"]}
                    self.assertEqual(expected, "URL_DEEP_HOST" in codes)

    def test_bracketed_ipv6_suffix_garbage_is_rejected_and_not_complete(self):
        for raw in ("https://[::1]evil.example/", "https://[::ffff:192.0.2.1]suffix.invalid/"):
            with self.subTest(raw=raw), forbid_network():
                with self.assertRaises(rules.URLValidationError):
                    rules.validate_url(raw)
                with self.assertRaises(rules.URLValidationError):
                    rules.analyze_url(raw)
                result = detector.analyze_standalone(
                    {"input_type": "url", "urls": [raw], "text": None, "extraction_complete": True}
                )
                self.assertFalse(result["coverage_complete"])
                self.assertNotEqual("SUCCEEDED", result["status"])

    def test_valid_bracketed_ipv6_optional_port_and_userinfo_are_supported(self):
        for raw in (
            "https://[2001:db8::10]/",
            "https://[2001:db8::10]:443/",
            "https://fixture-user:fixture-password@[2001:db8::10]:8443/",
            "https://[::ffff:192.0.2.1]/",
        ):
            with self.subTest(raw=raw), forbid_network():
                result = rules.analyze_url(raw)
                self.assertIn("URL_IP_HOST", {signal["code"] for signal in result["signals"]})
                self.assertNotIn("fixture-user", json.dumps(result))
                self.assertNotIn("fixture-password", json.dumps(result))


class DetectorStandaloneTests(unittest.TestCase):
    def prepared(self, urls, **updates):
        data = {"input_type": "url", "urls": urls, "text": None, "extraction_complete": True}
        data.update(updates)
        return data

    def test_real_rules_standalone_complete_without_provider_or_network(self):
        with forbid_network():
            result = detector.analyze_standalone(self.prepared(["https://192.0.2.10/"]))
        self.assertEqual("SUCCEEDED", result["status"])
        self.assertTrue(result["coverage_complete"])
        self.assertEqual("RULES_ONLY", result["analysis_mode"])
        self.assertEqual("phishing", result["module"])
        self.assertEqual({"urls", "phones_masked", "bank_accounts_masked"}, set(result["entities"]))
        self.assertNotIn("risk_level", result)

    def test_mixed_invalid_url_marks_coverage_incomplete(self):
        result = detector.analyze_standalone(
            self.prepared(["https://portal.example/", "ftp://bad.invalid/"])
        )
        self.assertEqual("PARTIAL", result["status"])
        self.assertFalse(result["coverage_complete"])

    def test_empty_url_is_not_success_or_complete(self):
        result = detector.analyze_standalone(self.prepared([]))
        self.assertNotEqual("SUCCEEDED", result["status"])
        self.assertFalse(result["coverage_complete"])

    def test_unreadable_qr_does_not_claim_complete(self):
        result = detector.analyze_standalone(
            self.prepared([], input_type="qr", extraction_complete=False)
        )
        self.assertFalse(result["coverage_complete"])
        self.assertNotEqual("SUCCEEDED", result["status"])

    def test_shared_binding_missing_is_explicit(self):
        with self.assertRaises(detector.SharedSchemaUnavailable):
            asyncio.run(
                detector.analyze(self.prepared(["https://portal.example/"]), SimpleNamespace())
            )

    def test_explicit_factory_receives_contract_payload(self):
        sentinel = object()
        captured = {}

        def factory(**payload):
            captured.update(payload)
            return sentinel

        result = asyncio.run(
            detector.analyze(
                self.prepared(["https://portal.example/"]),
                SimpleNamespace(module_result_factory=factory),
            )
        )
        self.assertIs(sentinel, result)
        self.assertEqual("phishing", captured["module"])
        # This checks only the factory hook; shared schema validation is tested below.


class EntityExtractionTests(unittest.TestCase):
    def test_raw_urls_stay_in_ram_and_are_hidden_from_repr(self):
        raw_url = "https://portal.example/private-token?token=fixture-entity-secret"
        with forbid_network():
            entities = extract_entities("Xem " + raw_url)
        self.assertIsInstance(entities, ExtractedEntities)
        self.assertIn(raw_url, entities.urls)
        self.assertNotIn("fixture-entity-secret", repr(entities))

    def test_phone_and_account_are_masked(self):
        entities = extract_entities("SĐT 0901234567, số tài khoản 1234567890123.")
        rendered = repr(entities.phones_masked) + repr(entities.bank_accounts_masked)
        self.assertNotIn("0901234567", rendered)
        self.assertNotIn("1234567890123", rendered)
        self.assertTrue(entities.phones_masked)
        self.assertTrue(entities.bank_accounts_masked)

    def test_text_limit_rejects_oversize(self):
        with self.assertRaises(ValueError):
            extract_entities("x" * 10001)


class DetectorSharedContractTests(unittest.IsolatedAsyncioTestCase):
    def context(self):
        return AnalysisContext(
            mask_text=lambda value: "[nội dung đã che]", extract_entities=extract_entities
        )

    async def test_shared_result_validates_and_sensitive_url_stays_private(self):
        raw = "https://fixture-user:fixture-password@192.0.2.10/private-fixture-token?token=fixture-query-secret#fixture-fragment-secret"
        prepared = PreparedInput(input_type="url", urls=[raw], extraction_complete=True)
        shared = self.context()
        with forbid_network():
            result = await detector.analyze(prepared, shared)
        self.assertIsInstance(result, ModuleResult)
        self.assertEqual("phishing", result.module)
        self.assertEqual("SUCCEEDED", result.status)
        self.assertTrue(result.coverage_complete)
        self.assertEqual("RULES_ONLY", result.analysis_mode)
        self.assertEqual(0, shared.budget.calls_used)
        self.assertTrue(result.signals)
        self.assertTrue(
            all(
                isinstance(signal, Signal) and not signal.hard and signal.source == "rule"
                for signal in result.signals
            )
        )
        rendered = result.model_dump_json() + repr(prepared)
        for secret in (
            "fixture-user",
            "fixture-password",
            "private-fixture-token",
            "fixture-query-secret",
            "fixture-fragment-secret",
        ):
            self.assertNotIn(secret, rendered)
        self.assertNotIn("risk_level", result.model_dump())

    async def test_shared_mixed_url_input_keeps_valid_evidence_and_incomplete_status(self):
        prepared = PreparedInput(
            input_type="url",
            urls=["https://192.0.2.10/", "ftp://unverified.invalid/"],
            extraction_complete=True,
        )
        with forbid_network():
            result = await detector.analyze(prepared, self.context())
        self.assertIsInstance(result, ModuleResult)
        self.assertEqual("PARTIAL", result.status)
        self.assertFalse(result.coverage_complete)
        self.assertEqual("MODULE_FAILED", result.error_code)
        self.assertTrue(result.signals)

    async def test_shared_unreadable_qr_has_safe_error_and_no_complete_coverage(self):
        prepared = PreparedInput(input_type="qr", extraction_complete=False)
        with forbid_network():
            result = await detector.analyze(prepared, self.context())
        self.assertIsInstance(result, ModuleResult)
        self.assertEqual("PARTIAL", result.status)
        self.assertFalse(result.coverage_complete)
        self.assertEqual("QR_UNREADABLE", result.error_code)
        self.assertTrue(result.limitations_vi)

    async def test_more_than_sixty_four_signals_returns_bounded_partial_result(self):
        prepared = PreparedInput(
            input_type="url",
            urls=[f"https://192.0.2.{index}/" for index in range(1, 66)],
            extraction_complete=True,
        )
        with forbid_network():
            result = await detector.analyze(prepared, self.context())
        self.assertIsInstance(result, ModuleResult)
        self.assertEqual(64, len(result.signals))
        self.assertLessEqual(len(result.entities.urls), 100)
        self.assertEqual("PARTIAL", result.status)
        self.assertFalse(result.coverage_complete)
        self.assertEqual("MODULE_FAILED", result.error_code)
        self.assertTrue(result.limitations_vi)


if __name__ == "__main__":
    unittest.main()
