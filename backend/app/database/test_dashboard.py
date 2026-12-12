"""Offline security/format checks for the private operator snapshot."""

import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.database.dashboard import local_database_url, output_path, render_snapshot


class DashboardTests(unittest.TestCase):
    def test_only_loopback_postgresql_without_connection_query(self) -> None:
        for url in (
            "postgresql+asyncpg://demo:fixture@127.0.0.1/db",
            "postgresql+asyncpg://demo:fixture@localhost/db",
        ):
            self.assertEqual(url, local_database_url(url))
        for url in (
            "postgresql+asyncpg://demo:fixture@external.invalid/db",
            "postgresql+asyncpg://demo:fixture@localhost/db?host=external.invalid",
            "sqlite:///test.db", "invalid", "",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError) as error:
                local_database_url(url)
            self.assertNotIn("fixture", str(error.exception))

    def test_output_cannot_escape_private_tree(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            allowed = output_path("docs-nghia/evaluation/dashboard.html", root=root)
            self.assertTrue(allowed.is_relative_to(root / "docs-nghia/evaluation"))
            for value in ("dashboard.html", "docs-nghia/evaluation/../../public.html", "README.md"):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    output_path(value, root=root)

    def test_snapshot_escapes_xss_and_ignores_raw_fields(self) -> None:
        html = render_snapshot({
            "created_at": "2026-12-12", "counts": {"analysis_case": 1},
            "cases": [{"id": "<script>alert(1)</script>", "raw_input": "PRIVATE_RAW"}],
            "signals": [{
                "message_vi": '<img src=x onerror="alert(1)">',
                "evidence_masked": "https://user:secret@example.com/private?token=TOKEN_SECRET",
                "raw_input": "PRIVATE_RAW",
            }],
            "DATABASE_URL": "postgresql+asyncpg://password-secret@localhost/db",
        }, {})
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;script&gt;", html)
        for secret in ("PRIVATE_RAW", "TOKEN_SECRET", "password-secret", "user:secret", "/private"):
            self.assertNotIn(secret, html)
        self.assertIn("default-src 'none'", html)
        self.assertIn('content="no-referrer"', html)
        self.assertIn("READ ONLY", html)

    def test_evaluation_numbers_matrix_and_limits_are_visible(self) -> None:
        html = render_snapshot({}, {
            "model_id": "test-model",
            "test": {"ml": {
                "precision": .8, "recall": .7, "f1": .75,
                "confusion_matrix_tn_fp_fn_tp": [[10, 2], [3, 7]],
                "latency": {"p95_ms": 1.2},
            }},
        })
        for expected in ("80.00%", "70.00%", "75.00%", "TN 10", "FP 2", "FN 3", "TP 7"):
            self.assertIn(expected, html)
        self.assertIn("exploratory", html)
        self.assertIn("chưa gồm Threat Intelligence/Gemini", html)

    def test_counts_and_typed_metadata_are_not_misrepresented(self) -> None:
        case_id = UUID("12345678-1234-4567-8123-123456789012")
        created_at = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
        html = render_snapshot({
            "created_at": created_at, "counts": {"analysis_case": 33},
            "cases": [{"id": case_id, "created_at": created_at}],
            "signals": [{"evidence_masked": "Số điện thoại 0912345678"}],
        }, {})
        self.assertIn("<strong>33</strong>", html)
        self.assertNotIn("<strong>33.000</strong>", html)
        self.assertIn(str(case_id), html)
        self.assertIn(str(created_at), html)
        self.assertNotIn("0912345678", html)


if __name__ == "__main__":
    unittest.main()
