"""Inference, artifact and split invariants, with synthetic offline fixtures."""

import json
import math
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

from app.modules.phishing.features import (
    FEATURE_NAMES,
    FEATURE_VERSION,
    extract_features,
    normalize_and_group,
)
from app.modules.phishing.ml import MODEL_FORMAT, artifact_id, default_model_path, predict_url
from app.modules.phishing.rules import URLValidationError
from app.modules.phishing.training import load_dataset, partition, rule_positive


class FeatureTests(unittest.TestCase):
    def test_finite_bounded_features_without_network(self) -> None:
        with patch("socket.socket", side_effect=AssertionError("Network forbidden")):
            features = extract_features("https://login.example.com/verify?a=20")
        self.assertEqual(len(features), len(FEATURE_NAMES))
        self.assertTrue(all(math.isfinite(value) for value in features))
        named = dict(zip(FEATURE_NAMES, features, strict=True))
        self.assertEqual(named["host_keyword_count"], 1)
        self.assertEqual(named["host_label_count"], 3)
        self.assertNotIn("uses_https", named)

    def test_host_features_ignore_scheme_www_path_query_and_credentials(self) -> None:
        expected = extract_features("https://example.com/")
        for raw in (
            "http://example.com/",
            "https://www.example.com/",
            "https://example.com/login?token=synthetic#fragment",
            "https://user:password@example.com:8443/verify",
        ):
            with self.subTest(raw=raw):
                self.assertEqual(extract_features(raw), expected)

    def test_shared_validation_rejects_unusual_inputs(self) -> None:
        for raw in (
            "",
            "javascript:alert(1)",
            "http://127.1/",
            "https://x.example/\x00",
            "https://x.example/%GG",
            "https://x.example/" + "a" * 2048,
        ):
            with self.subTest(raw=raw[:30]), self.assertRaises(URLValidationError):
                extract_features(raw)

    def test_normalization_and_registrable_domain(self) -> None:
        first, group = normalize_and_group("HTTPS://A.Example.CO.UK:443/#x")
        second, related = normalize_and_group("https://b.example.co.uk/")
        self.assertEqual(first, "https://a.example.co.uk/")
        self.assertEqual(group, "example.co.uk")
        self.assertEqual(group, related)
        self.assertNotEqual(first, second)
        self.assertEqual(normalize_and_group("https://alice.github.io/a")[1], "alice.github.io")
        self.assertEqual(normalize_and_group("https://bob.github.io/a")[1], "bob.github.io")

    def test_group_partition_is_stable_and_label_independent(self) -> None:
        group_a = normalize_and_group("https://a.example.com/one")[1]
        group_b = normalize_and_group("https://b.example.com/two")[1]
        self.assertEqual(partition(group_a, 123), partition(group_b, 123))
        observed = {partition(f"domain-{i}.com", 123) for i in range(100)}
        self.assertEqual(observed, {"train", "validation", "test"})

    def test_rule_evaluation_policy(self) -> None:
        self.assertFalse(rule_positive([]))
        self.assertFalse(rule_positive([{"severity": "low"}]))
        self.assertTrue(rule_positive([{"severity": "low"}, {"severity": "low"}]))
        self.assertTrue(rule_positive([{"severity": "medium"}]))

    def test_duplicate_and_conflicting_labels_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            dataset = Path(directory) / "fixture.csv"
            dataset.write_text(
                "URL,label\nhttps://good.example/,1\nhttps://GOOD.example:443/#x,1\n"
                "https://conflict.example/,1\nhttps://conflict.example/,0\n"
                "http://127.1/,0\n",
                encoding="utf-8",
            )
            records, counts = load_dataset(dataset)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["target"], 0)
        self.assertEqual(counts["duplicate_rows"], 2)
        self.assertEqual(counts["conflicting_normalized_urls_removed"], 1)
        self.assertEqual(counts["invalid_url_rows"], 1)


class ModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "model.json"
        self.payload = {
            "format": MODEL_FORMAT,
            "feature_version": FEATURE_VERSION,
            "feature_names": list(FEATURE_NAMES),
            "means": [0.0] * len(FEATURE_NAMES),
            "scales": [1.0] * len(FEATURE_NAMES),
            "coefficients": [0.0] * len(FEATURE_NAMES),
            "intercept": 0.0,
            "threshold": 0.6,
            "metadata": {"fixture": "synthetic"},
        }

    def save(self) -> None:
        self.payload["model_id"] = artifact_id(self.payload)
        self.path.write_text(json.dumps(self.payload), encoding="utf-8")

    def test_environment_model_path_is_independent_of_server_cwd(self) -> None:
        root = Path(__file__).resolve().parents[4]
        with patch.dict(
            "os.environ", {"PHISHING_MODEL_PATH": "docs-nghia/models/url-logistic.json"}
        ):
            with chdir(self.directory.name):
                self.assertEqual(default_model_path(), root / "docs-nghia/models/url-logistic.json")
        with patch.dict("os.environ", {"PHISHING_MODEL_PATH": str(self.path)}):
            self.assertEqual(default_model_path(), self.path)

    def test_missing_model_is_unavailable_and_invalid_input_is_invalid(self) -> None:
        result = predict_url("https://example.com/", self.path)
        self.assertEqual(result["status"], "unavailable")
        self.assertIsNone(result["predicted_phishing"])
        self.assertEqual(predict_url("invalid", self.path)["status"], "invalid")

    def test_expected_probability_and_model_threshold(self) -> None:
        self.save()
        with patch("socket.socket", side_effect=AssertionError("Network forbidden")):
            result = predict_url("https://example.com/", self.path)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["probability_phishing"], 0.5)
        self.assertFalse(result["predicted_phishing"])
        self.assertFalse(result["probability_calibrated"])
        self.assertNotIn("risk_level", result)
        self.assertNotIn("risk_score", result)

    def test_positive_and_negative_extreme_logits_are_stable(self) -> None:
        for intercept, expected in ((1000.0, 1.0), (-1000.0, 0.0)):
            with self.subTest(intercept=intercept):
                self.payload["intercept"] = intercept
                self.save()
                result = predict_url("https://example.com/", self.path)
                self.assertEqual(result["probability_phishing"], expected)

    def test_bad_dimensions_zero_scale_and_out_of_range_threshold(self) -> None:
        for field, value in (
            ("scales", [0.0] * len(FEATURE_NAMES)),
            ("coefficients", [1.0]),
            ("threshold", 1.0),
            ("intercept", True),
            ("intercept", 1e10),
        ):
            with self.subTest(field=field):
                original = self.payload[field]
                self.payload[field] = value
                self.save()
                self.assertEqual(
                    predict_url("https://example.com/", self.path)["status"], "unavailable"
                )
                self.payload[field] = original

    def test_checksum_mismatch_rejected(self) -> None:
        self.save()
        self.payload["intercept"] = 1.0
        self.path.write_text(json.dumps(self.payload), encoding="utf-8")
        self.assertEqual(predict_url("https://example.com/", self.path)["status"], "unavailable")

    def test_duplicate_nan_executable_or_oversized_artifact_rejected(self) -> None:
        for content in (
            '{"format":1,"format":2}',
            '{"x":NaN}',
            "not json",
            "x" * 131_073,
            '{"__reduce__": "never executes"}',
        ):
            with self.subTest(prefix=content[:30]):
                self.path.write_text(content, encoding="utf-8")
                self.assertEqual(
                    predict_url("https://example.com/", self.path)["status"], "unavailable"
                )

    def test_feature_order_version_and_unknown_fields_rejected(self) -> None:
        for field, value in (
            ("feature_names", list(reversed(FEATURE_NAMES))),
            ("feature_version", "future"),
            ("unexpected", "value"),
        ):
            with self.subTest(field=field):
                original = self.payload.get(field)
                self.payload[field] = value
                self.save()
                self.assertEqual(
                    predict_url("https://example.com/", self.path)["status"], "unavailable"
                )
                if original is None:
                    del self.payload[field]
                else:
                    self.payload[field] = original


if __name__ == "__main__":
    unittest.main()
