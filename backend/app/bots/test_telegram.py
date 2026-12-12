"""Offline transport/security checks; never contacts Telegram or a real backend."""

import asyncio
import json
import unittest
from unittest.mock import patch

import httpx

from app.bots.telegram import (
    ERROR,
    HELP,
    MAX_PHOTO_BYTES,
    BotConfig,
    BotError,
    TelegramBot,
    format_result,
    load_config,
)

TOKEN = "123456:synthetic_token_for_testing_only"
PNG = b"\x89PNG\r\n\x1a\nsynthetic-image"


def payload(**updates):
    values = {
        "case_id": "synthetic-case",
        "status": "PARTIAL",
        "category": "GENERIC_SCAM",
        "risk_level": "UNKNOWN",
        "analysis_mode": "RULES_ONLY",
        "signals": [],
        "reasons_vi": ["Chưa đủ bằng chứng."],
        "recommendations_vi": ["Xác minh qua kênh chính thức."],
        "entities": {"urls": [], "phones_masked": [], "bank_accounts_masked": []},
        "modules_run": ["scam_assistant"],
        "module_statuses": [
            {"module": "scam_assistant", "status": "PARTIAL", "error_code": None}
        ],
        "limitations_vi": ["Fixture kiểm thử offline."],
    }
    values.update(updates)
    return values


def update(text="Tin nhắn tổng hợp", *, chat_id=7, **fields):
    message = {
        "chat": {"id": chat_id, "type": "private"},
        "from": {"id": chat_id, "is_bot": False},
        "text": text,
    }
    message.update(fields)
    return {"update_id": 1, "message": message}


class BrokenStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b"partial"
        raise httpx.ReadError("synthetic-private-stream-error")


class ConfigTests(unittest.TestCase):
    def test_token_hidden_and_only_loopback_backend_allowed(self):
        for endpoint in ("http://127.0.0.1:8000", "http://localhost/", "http://[::1]:8000"):
            self.assertNotIn(TOKEN, repr(BotConfig(TOKEN, frozenset({7}), endpoint)))
        for endpoint in (
            "https://127.0.0.1", "http://127.0.0.1.evil.test", "http://192.0.2.1",
            "http://user:password@127.0.0.1", "http://127.0.0.1/path",
            "http://127.0.0.1?token=private", "http://127.0.0.1#private",
            "http://127.0.0.1:0", "http://127.0.0.1:70000", "http://127.0.0.1\\evil",
            "http://127.0.0.1\n",
        ):
            with self.subTest(endpoint=endpoint), self.assertRaises(BotError):
                BotConfig(TOKEN, frozenset({7}), endpoint)
        for ids in (frozenset({True}), frozenset({0}), frozenset({-7}), frozenset({"7"})):
            with self.subTest(ids=ids), self.assertRaises(BotError):
                BotConfig(TOKEN, ids)

    def test_env_priority_strict_allowlist_and_literal_dotenv(self):
        values = {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_ALLOWED_CHAT_IDS": "7, 8"}
        with patch("app.bots.telegram.dotenv_values", return_value=values) as read:
            with patch.dict("os.environ", {"TELEGRAM_ALLOWED_CHAT_IDS": "9"}, clear=True):
                self.assertEqual(load_config().allowed_chat_ids, frozenset({9}))
            self.assertFalse(read.call_args.kwargs["interpolate"])
        for ids in ("", "7,", "7,,8", "7 - 8", "-7", "seven", "0"):
            with self.subTest(ids=ids):
                values = {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_ALLOWED_CHAT_IDS": ids}
                with patch("app.bots.telegram.dotenv_values", return_value=values):
                    with patch.dict("os.environ", {}, clear=True), self.assertRaises(BotError):
                        load_config()
        with patch("app.bots.telegram.dotenv_values", return_value={"TELEGRAM_BOT_TOKEN": TOKEN}):
            with patch.dict("os.environ", {}, clear=True):
                self.assertEqual(load_config(require_allowlist=False).allowed_chat_ids, frozenset())

    def test_formatter_omits_raw_entities_and_evidence(self):
        result = payload(
            entities={"urls": ["https://example.com/private?token=private-value"],
                      "phones_masked": [], "bank_accounts_masked": []},
            signals=[{
                "module": "scam_assistant", "code": "SA_OTP_REQUEST", "severity": "high",
                "hard": False, "message_vi": "Cần kiểm tra", "source": "rule",
                "evidence": "token=private-evidence-value", "confidence": "high",
                "contributors": [],
            }],
        )
        text = format_result(result)
        self.assertIn("UNKNOWN", text)
        self.assertIn("PARTIAL", text)
        self.assertNotIn("https://", text)
        self.assertNotIn("private-value", text)
        self.assertNotIn("private-evidence-value", text)
        self.assertLessEqual(len(text), 3500)

    def test_formatter_redacts_secrets_and_urls_in_visible_backend_fields(self):
        text = format_result(payload(
            reasons_vi=["Kiểm tra https://example.com/private?token=synthetic-url-secret"],
            recommendations_vi=["Không chia sẻ api_key=synthetic-key-secret"],
            limitations_vi=["Nội dung chứa secret=synthetic-limitation-secret"],
        ))
        for private in ("https://", "example.com", "synthetic-url-secret",
                        "synthetic-key-secret", "synthetic-limitation-secret"):
            self.assertNotIn(private, text)


class BotTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.telegram_requests, self.backend_requests, self.sent = [], [], []
        self.result = payload()
        self.file_path = "photos/photo.png"
        self.file_bytes, self.file_mime, self.file_status = PNG, "image/png", 200
        self.file_stream = None
        self.backend_error = None
        self.now = 0.0

        async def telegram_handler(request):
            self.telegram_requests.append(request)
            if request.method == "GET":
                if self.file_stream is not None:
                    return httpx.Response(200, headers={"content-type": self.file_mime},
                                          stream=self.file_stream)
                return httpx.Response(self.file_status, content=self.file_bytes,
                                      headers={"content-type": self.file_mime,
                                               "location": "https://evil.test/private"})
            data = json.loads(request.content)
            if request.url.path.endswith("/sendMessage"):
                self.sent.append(data)
                return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})
            if request.url.path.endswith("/getFile"):
                return httpx.Response(200, json={"ok": True, "result": {
                    "file_path": self.file_path,
                }})
            return httpx.Response(200, json={"ok": True, "result": []})

        async def backend_handler(request):
            self.backend_requests.append(request)
            if self.backend_error is not None:
                raise self.backend_error
            return httpx.Response(200, json=self.result)

        self.telegram = httpx.AsyncClient(transport=httpx.MockTransport(telegram_handler))
        self.backend = httpx.AsyncClient(transport=httpx.MockTransport(backend_handler))
        self.bot = TelegramBot(BotConfig(TOKEN, frozenset({7})), self.telegram, self.backend,
                               clock=lambda: self.now)

    async def asyncTearDown(self):
        await self.telegram.aclose()
        await self.backend.aclose()

    async def test_private_allowlist_only_ignores_unknown_group_bot_and_spoofed_sender(self):
        cases = [
            update(chat_id=8), update(**{"chat": {"id": 7, "type": "group"}}),
            update(**{"from": {"id": 7, "is_bot": True}}),
            update(**{"from": {"id": 8, "is_bot": False}}),
            update(**{"chat": {"id": True, "type": "private"}}),
            {"edited_message": update()["message"]}, None,
        ]
        for item in cases:
            await self.bot.handle_update(item)
        self.assertEqual(self.telegram_requests, [])
        self.assertEqual(self.backend_requests, [])

    async def test_text_uses_shared_endpoint_and_disables_link_preview(self):
        original = "Xem https://example.com/private?token=synthetic-input-secret"
        await self.bot.handle_update(update(original))
        self.assertEqual(len(self.backend_requests), 1)
        request = self.backend_requests[0]
        self.assertEqual(str(request.url), "http://127.0.0.1:8000/api/v1/analyze")
        self.assertEqual(request.method, "POST")
        self.assertEqual(json.loads(request.content), {
            "input_type": "text", "text": original, "source": "manual", "language": "vi",
        })
        self.assertEqual(self.sent[0]["chat_id"], 7)
        self.assertEqual(self.sent[0]["link_preview_options"], {"is_disabled": True})
        self.assertNotIn("synthetic-input-secret", self.sent[0]["text"])
        self.assertNotIn(TOKEN, self.sent[0]["text"])

    async def test_help_and_unsupported_media_do_not_call_backend(self):
        for item in (update("/start"), update("", voice={"file_id": "fixture"})):
            await self.bot.handle_update(item)
        self.assertEqual(self.backend_requests, [])
        self.assertEqual([message["text"] for message in self.sent], [HELP, HELP])

    async def test_photo_download_uses_trusted_endpoint_and_multipart_with_caption(self):
        item = update(caption="Ảnh tổng hợp", photo=[{
            "file_id": "synthetic-photo", "file_size": len(PNG),
        }])
        item["message"].pop("text")
        await self.bot.handle_update(item)
        self.assertEqual(len(self.backend_requests), 1)
        download = next(request for request in self.telegram_requests if request.method == "GET")
        self.assertEqual(download.url.host, "api.telegram.org")
        self.assertTrue(download.url.path.endswith("/photos/photo.png"))
        request = self.backend_requests[0]
        self.assertTrue(request.headers["content-type"].startswith("multipart/form-data;"))
        for field in (b'name="input_type"', b"image", b'name="text"',
                      "Ảnh tổng hợp".encode(), b'filename="image.png"', PNG):
            self.assertIn(field, request.content)

    async def test_malicious_file_paths_are_rejected_before_download(self):
        for path in ("../private.png", "https://evil.test/private.png", "/absolute.png",
                     "photos/private.png?token=secret", "photos\\private.png", "image.svg"):
            with self.subTest(path=path):
                self.now += 61
                self.file_path = path
                await self.bot.handle_update(update(photo=[{"file_id": "fixture"}]))
        self.assertEqual(self.backend_requests, [])
        self.assertFalse(any(request.method == "GET" for request in self.telegram_requests))
        self.assertTrue(all(message["text"] == ERROR for message in self.sent))

    async def test_photo_limits_type_redirect_and_stream_failure_return_sanitized_error(self):
        cases = (
            {"declared": MAX_PHOTO_BYTES + 1},
            {"bytes": b"\x89PNG\r\n\x1a\n" + b"x" * MAX_PHOTO_BYTES},
            {"bytes": b"not-a-picture"},
            {"mime": "text/html"},
            {"status": 302},
            {"stream": BrokenStream()},
        )
        for case in cases:
            with self.subTest(case=tuple(case)):
                self.now += 61
                self.file_bytes = case.get("bytes", PNG)
                self.file_mime = case.get("mime", "image/png")
                self.file_status = case.get("status", 200)
                self.file_stream = case.get("stream")
                await self.bot.handle_update(update(photo=[{
                    "file_id": "fixture", "file_size": case.get("declared", 0),
                }]))
                self.assertEqual(self.sent[-1]["text"], ERROR)
        self.assertEqual(self.backend_requests, [])
        self.assertTrue(all(request.url.host == "api.telegram.org"
                            for request in self.telegram_requests))
        self.assertNotIn("synthetic-private-stream-error", str(self.sent))

    async def test_backend_timeout_or_invalid_output_never_claims_safe_or_echoes_error(self):
        self.backend_error = httpx.ReadTimeout(f"private-upstream {TOKEN}")
        await self.bot.handle_update(update())
        self.assertEqual(self.sent[-1]["text"], ERROR)
        self.backend_error = None
        self.result = {"risk_level": "SAFE", "private": "private-backend-secret"}
        await self.bot.handle_update(update())
        self.assertEqual(self.sent[-1]["text"], ERROR)
        self.assertNotIn(TOKEN, str(self.sent))
        self.assertNotIn("private-backend-secret", str(self.sent))

    async def test_rate_limit_five_per_minute_including_concurrent_updates(self):
        await asyncio.gather(*(self.bot.handle_update(update()) for _ in range(6)))
        self.assertEqual(len(self.backend_requests), 5)
        self.assertEqual(len(self.sent), 5)
        self.now = 59.99
        await self.bot.handle_update(update())
        self.assertEqual(len(self.backend_requests), 5)
        self.now = 60.0
        await self.bot.handle_update(update())
        self.assertEqual(len(self.backend_requests), 6)

    async def test_discover_reads_private_ids_once_without_offset_or_send(self):
        requests = []

        async def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"ok": True, "result": [
                update(chat_id=9), update(), update(chat_id=9),
                update(**{"chat": {"id": -7, "type": "group"}}),
                update(**{"from": {"id": 7, "is_bot": True}}),
            ]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as telegram:
            bot = TelegramBot(BotConfig(TOKEN), telegram, self.backend)
            self.assertEqual(await bot.discover_chat_ids(), [7, 9])
        self.assertEqual(len(requests), 1)
        self.assertTrue(requests[0].url.path.endswith("/getUpdates"))
        self.assertEqual(json.loads(requests[0].content), {"timeout": 0, "limit": 100})
        self.assertEqual(self.backend_requests, [])
