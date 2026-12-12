"""Offline reputation contracts; all HTTP uses MockTransport."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from app.modules.phishing import threats


class ThreatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        threats._CACHE.clear()

    async def test_live_format_protobuf_negative_and_canonical_match(self):
        # Independent captured wire shape from Google v5, public synthetic domains only.
        for payload, expected in [
            (bytes.fromhex("120308ac02"), "NO_MATCH"),
            (b"\x0a\x11\x0a\x0cexample.com/\x12\x01\x02\x12\x03\x08\xac\x02", "MATCH"),
            (b"\x12\x03\x08", "UNAVAILABLE"),
            (b"\x12\x03\x08\xac\x02\x0a\xff", "UNAVAILABLE"),
        ]:
            with self.subTest(expected=expected):
                threats._CACHE.clear()
                async with httpx.AsyncClient(
                    transport=httpx.MockTransport(
                        lambda _, value=payload: httpx.Response(
                            200, content=value, headers={"content-type": "application/x-protobuf"}
                        )
                    )
                ) as client:
                    actual = await threats.lookup_url(
                        "https://example.com/", api_key="fixture", client=client
                    )
                    self.assertEqual(expected, actual["status"])

    async def test_missing_key_never_connects(self):
        with patch.dict("os.environ", {"SAFE_BROWSING_API_KEY": ""}):
            result = await threats.lookup_url("https://www.google.com/")
        self.assertEqual("NOT_CONFIGURED", result["status"])

    async def test_sensitive_urls_never_leave_process(self):
        def forbidden(request):
            raise AssertionError("Unexpected network request")

        async with httpx.AsyncClient(transport=httpx.MockTransport(forbidden)) as client:
            for raw in (
                "https://example.com/?token=private",
                "https://example.com/private",
                "https://user:secret@example.com/",
                "https://example.com/#secret",
                "https://123456789012.example.com/",
                "http://127.0.0.1/",
                "https://intranet/",
                "https://example.com:8443/",
                "https://session-abc123.example.com/",
            ):
                with self.subTest(raw=raw):
                    value = await threats.lookup_url(raw, api_key="fixture", client=client)
                    self.assertEqual("SKIPPED_SENSITIVE", value["status"])

    async def test_match_is_exact_fixed_endpoint_and_cached(self):
        calls = []

        def handle(request):
            calls.append(request)
            self.assertEqual("safebrowsing.googleapis.com", request.url.host)
            self.assertEqual("fixture", request.headers["X-Goog-Api-Key"])
            self.assertNotIn("fixture", str(request.url))
            return httpx.Response(
                200,
                json={
                    "threats": [
                        {"url": "https://example.com/", "threatTypes": ["SOCIAL_ENGINEERING"]}
                    ],
                    "cacheDuration": "300s",
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            for _ in range(2):
                result = await threats.lookup_url(
                    "https://example.com/", api_key="fixture", client=client
                )
                self.assertEqual("MATCH", result["status"])
        self.assertEqual(1, len(calls))

    async def test_negative_result_cached_and_never_safe(self):
        calls = []

        def handle(request):
            calls.append(request)
            return httpx.Response(200, json={"cacheDuration": "60s"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            for _ in range(2):
                value = await threats.lookup_url(
                    "https://example.com/", api_key="fixture", client=client
                )
                self.assertEqual("NO_MATCH", value["status"])
                self.assertNotIn("risk_level", value)
        self.assertEqual(1, len(calls))

    async def test_upstream_error_malformed_redirect_timeout_are_unavailable(self):
        cases = [
            httpx.Response(429),
            httpx.Response(302, headers={"location": "http://127.0.0.1"}),
            httpx.Response(200, json={"cacheDuration": "invalid"}),
            httpx.Response(
                200, json={"cacheDuration": "10s", "threats": [{"url": "https://different.com/"}]}
            ),
        ]
        for response in cases:
            with self.subTest(status=response.status_code):
                async with httpx.AsyncClient(
                    transport=httpx.MockTransport(lambda request, value=response: value)
                ) as client:
                    value = await threats.lookup_url(
                        "https://example.com/", api_key="fixture", client=client
                    )
                    self.assertEqual("UNAVAILABLE", value["status"])

        def timeout(request):
            raise httpx.ReadTimeout("fixture")

        async with httpx.AsyncClient(transport=httpx.MockTransport(timeout)) as client:
            self.assertEqual(
                "UNAVAILABLE",
                (
                    await threats.lookup_url(
                        "https://example.com/", api_key="fixture", client=client
                    )
                )["status"],
            )

    async def test_verified_local_hash_only_and_expiration(self):
        raw = "https://fixture.invalid/private?token=secret"
        item = {
            "url_sha256": hashlib.sha256(raw.encode()).hexdigest(),
            "verified": True,
            "source": "operator-fixture",
            "expires_at": "2099-01-01T00:00:00Z",
            "threat_types": ["SOCIAL_ENGINEERING"],
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "registry.json"
            for verified, expiration, expected in (
                (True, "2099-01-01T00:00:00Z", "MATCH"),
                (False, "2099-01-01T00:00:00Z", "NOT_CONFIGURED"),
                (True, "2000-01-01T00:00:00Z", "NOT_CONFIGURED"),
            ):
                item.update(verified=verified, expires_at=expiration)
                path.write_text(json.dumps({"entries": [item]}), encoding="utf-8")
                value = await threats.lookup_url(raw, api_key="", local_db_path=path)
                self.assertEqual(expected, value["status"])
                self.assertNotIn("secret", json.dumps(value))


if __name__ == "__main__":
    unittest.main()
