"""Offline transport/security checks; never contacts Telegram or a real backend."""

import asyncio
import json
import unittest
from unittest.mock import patch

import httpx

from app.bots.telegram import (
    BUSY,
    ERROR,
    HELP,
    MAX_NOTICE_CHATS,
    MAX_PHOTO_BYTES,
    MAX_REQUEST_CHATS,
    RATE_LIMIT,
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
        with self.assertRaises(BotError):
            BotConfig(TOKEN, public_demo="true")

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

    def test_public_demo_requires_explicit_boolean_and_defaults_to_team_only(self):
        values = {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_PUBLIC_DEMO": "true"}
        with patch("app.bots.telegram.dotenv_values", return_value=values):
            with patch.dict("os.environ", {}, clear=True):
                config = load_config()
                self.assertTrue(config.public_demo)
                self.assertEqual(config.allowed_chat_ids, frozenset())
        self.assertFalse(BotConfig(TOKEN).public_demo)
        for raw in ("yes", "1", "tru", "public"):
            values["TELEGRAM_PUBLIC_DEMO"] = raw
            with self.subTest(raw=raw):
                with patch("app.bots.telegram.dotenv_values", return_value=values):
                    with patch.dict("os.environ", {}, clear=True), self.assertRaises(BotError):
                        load_config()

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
        self.assertIn("CẦN KIỂM TRA THÊM", text)
        self.assertIn("Mới kiểm tra được một phần", text)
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

    def test_formatter_separates_sections_and_preserves_server_decision(self):
        for risk, label in (
            ("SAFE", "CHƯA PHÁT HIỆN RỦI RO RÕ"),
            ("SUSPICIOUS", "CÓ DẤU HIỆU ĐÁNG NGỜ"),
            ("DANGEROUS", "NGUY HIỂM"),
            ("UNKNOWN", "CẦN KIỂM TRA THÊM"),
        ):
            with self.subTest(risk=risk):
                text = format_result(payload(
                    risk_level=risk, status="ANALYZED", analysis_mode="REAL",
                ))
                self.assertTrue(text.splitlines()[0].endswith(label))
                self.assertEqual(
                    "Chưa thể kết luận an toàn hay lừa đảo." in text,
                    risk == "UNKNOWN",
                )
                self.assertIn("\n\n💬 Nhận định về tình huống của bạn\n• ", text)
                self.assertIn("\n\n👉 Lời khuyên dành cho bạn\n• ", text)
                self.assertIn("\n\n📌 Lưu ý nhỏ\n", text)
                self.assertNotIn("xác nhận tiền đã vào", text)

    def test_formatter_labels_mock_and_bounds_long_unicode_sections(self):
        text = format_result(payload(
            analysis_mode="MOCK", reasons_vi=["😀" * 4000] * 3,
            recommendations_vi=["ắ" * 4000] * 3, limitations_vi=["ề" * 4000] * 20,
        ))
        self.assertIn("GIẢ LẬP — không dùng để đánh giá thật", text)
        self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 3500)
        self.assertTrue(text.endswith("trước khi quyết định nhé."))
        empty = format_result(payload(reasons_vi=[], recommendations_vi=[], limitations_vi=[]))
        self.assertNotIn("Nhận định về tình huống của bạn", empty)
        self.assertNotIn("Lời khuyên dành cho bạn", empty)

    def test_formatter_receipt_warns_without_echoing_field_values(self):
        for document, label in (("transfer_receipt", "Biên lai chuyển tiền"),
                                ("invoice", "Hóa đơn")):
            with self.subTest(document=document):
                text = format_result(payload(receipt_assessment={
                    "document_type": document, "observed_fields": ["amount", "timestamp"],
                    "extraction_complete": True,
                }))
                self.assertIn(f"\n\n🧾 Lưu ý về {label}\n", text)
                self.assertIn("Chưa xác minh ảnh thật hoặc giao dịch thành công", text)

    def test_formatter_advisory_strips_echoed_quotes_and_keeps_only_safe_official_portals(self):
        text = format_result(payload(
            status="ANALYZED",
            category="JOB_SCAM",
            risk_level="SUSPICIOUS",
            analysis_mode="REAL",
            modules_run=["scam_assistant", "job_scam"],
            reasons_vi=[
                "Chỉ số rủi ro 60/100 – Nghi ngờ cao: 4 tiêu chí đáng ngờ.",
                (
                    "Rủ sang nước ngoài làm việc (“bạn tôi tên khang rủ qua campuchia”): "
                    "Lừa đảo lao động cưỡng bức thường dụ bằng “việc nhẹ, lương cao”."
                ),
                (
                    "Có điểm tương đồng với mẫu “Mượn danh đơn vị để lấy mã xác thực”: "
                    "“gửi mã otp riêng tư” — Không bao giờ chia sẻ mã OTP cho người lạ."
                ),
            ],
            recommendations_vi=[
                "Tra doanh nghiệp được cấp phép trên https://dolab.moha.gov.vn.",
                "Đối chiếu mã số thuế tại (dangkykinhdoanh.gov.vn).",
                (
                    "Không mở https://dolab.moha.gov.vn.evil.test hoặc "
                    "https://dolab.moha.gov.vn/?token=private-portal-secret"
                ),
            ],
            job_details={
                "criteria": [
                    {
                        "code": "NO_COMPANY",
                        "status": "HIT",
                        "points": 10,
                        "label_vi": "Không nêu tên công ty",
                        "why_vi": "Tin tuyển dụng thật luôn có pháp nhân rõ ràng để tra cứu.",
                    }
                ]
            },
            limitations_vi=[
                "Chưa xác minh danh tính người gửi hoặc đơn vị được nhắc tới.",
                "Chỉ số rủi ro là tổng điểm tiêu chí công khai.",
            ],
        ))
        self.assertIn("Mình khuyên bạn nên hết sức cảnh giác", text)
        self.assertNotIn("Chỉ số rủi ro 60/100", text)
        self.assertNotIn("bạn tôi tên khang", text)
        self.assertNotIn("gửi mã otp riêng tư", text)
        self.assertIn("“Mượn danh đơn vị để lấy mã xác thực”: Không bao giờ chia sẻ", text)
        self.assertIn("“việc nhẹ, lương cao”", text)
        self.assertIn("Không nêu tên công ty: Tin tuyển dụng thật luôn có pháp nhân", text)
        self.assertIn("dolab.moha.gov.vn", text)
        self.assertIn("dangkykinhdoanh.gov.vn", text)
        self.assertNotIn("https://", text)
        self.assertNotIn("evil.test", text)
        self.assertNotIn("private-portal-secret", text)
        self.assertIn("ngay cả khi là người quen", text)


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

    async def test_ignores_group_bot_and_spoofed_sender_without_sending_or_backend(self):
        cases = [
            update(**{"chat": {"id": 7, "type": "group"}}),
            update(**{"from": {"id": 7, "is_bot": True}}),
            update(**{"from": {"id": 8, "is_bot": False}}),
            update(**{"chat": {"id": True, "type": "private"}}),
            {"edited_message": update()["message"]}, None,
        ]
        for item in cases:
            await self.bot.handle_update(item)
        self.assertEqual(self.telegram_requests, [])
        self.assertEqual(self.backend_requests, [])

    async def test_unknown_private_chat_receives_own_id_without_analyzing_or_downloading(self):
        await self.bot.handle_update(update("/id", chat_id=8, photo=[{"file_id": "fixture"}]))
        self.assertEqual(self.backend_requests, [])
        self.assertEqual(len(self.telegram_requests), 1)
        self.assertTrue(self.telegram_requests[0].url.path.endswith("/sendMessage"))
        self.assertEqual(self.sent[0]["chat_id"], 8)
        self.assertIn("Chat ID của bạn: 8", self.sent[0]["text"])
        self.assertIn("cấp quyền", self.sent[0]["text"])
        self.assertNotIn("Tin nhắn tổng hợp", self.sent[0]["text"])
        self.assertNotIn(8, self.bot._requests)

    async def test_unknown_notices_are_throttled_and_memory_is_bounded(self):
        await self.bot.handle_update(update(chat_id=8))
        await self.bot.handle_update(update("/id", chat_id=8))
        self.assertEqual(len(self.sent), 1)
        self.now = 60
        await self.bot.handle_update(update("/id", chat_id=8))
        self.assertEqual(len(self.sent), 2)
        for chat in range(100, 100 + MAX_NOTICE_CHATS + 1):
            await self.bot.handle_update(update(chat_id=chat))
        self.assertEqual(len(self.bot._notices), MAX_NOTICE_CHATS)
        self.assertEqual(self.bot._requests, {})
        self.assertEqual(self.backend_requests, [])

    async def test_authorized_id_command_does_not_consume_backend_or_ai(self):
        await self.bot.handle_update(update("/id"))
        self.assertEqual(self.backend_requests, [])
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Chat ID của bạn: 7", self.sent[0]["text"])
        self.assertIn("đã được cấp quyền", self.sent[0]["text"])

    async def test_public_demo_accepts_other_private_users_but_ignores_groups_and_bots(self):
        self.bot = TelegramBot(BotConfig(TOKEN, public_demo=True), self.telegram, self.backend,
                               clock=lambda: self.now)
        await self.bot.handle_update(update(chat_id=8))
        self.assertEqual(len(self.backend_requests), 1)
        self.assertEqual(self.sent[0]["chat_id"], 8)
        for item in (
            update(**{"chat": {"id": 8, "type": "group"}}),
            update(chat_id=8, **{"from": {"id": 8, "is_bot": True}}),
            update(chat_id=8, **{"from": {"id": 9, "is_bot": False}}),
        ):
            await self.bot.handle_update(item)
        self.assertEqual(len(self.backend_requests), 1)
        self.assertEqual(len(self.sent), 1)

    async def test_public_demo_has_global_analysis_limit_and_resumes_after_minute(self):
        self.bot = TelegramBot(BotConfig(TOKEN, public_demo=True), self.telegram, self.backend,
                               clock=lambda: self.now)
        for chat in range(1, 22):
            await self.bot.handle_update(update(chat_id=chat))
        self.assertEqual(len(self.backend_requests), 20)
        self.assertEqual(self.sent[-1]["text"], BUSY)
        self.now = 60
        await self.bot.handle_update(update(chat_id=21))
        self.assertEqual(len(self.backend_requests), 21)

    async def test_public_demo_bounds_chat_memory_without_evicting_active_rate_limits(self):
        self.bot = TelegramBot(BotConfig(TOKEN, public_demo=True), self.telegram, self.backend,
                               clock=lambda: self.now)
        for chat in range(1, MAX_REQUEST_CHATS + 2):
            await self.bot.handle_update(update("/id", chat_id=chat))
        self.assertEqual(len(self.bot._requests), MAX_REQUEST_CHATS)
        self.assertEqual(self.sent[-1]["text"], BUSY)
        self.assertIn(1, self.bot._requests)
        self.assertEqual(self.backend_requests, [])
        self.now = 60
        await self.bot.handle_update(update("/id", chat_id=MAX_REQUEST_CHATS + 1))
        self.assertEqual(len(self.bot._requests), 1)
        self.assertIn("Chat ID của bạn:", self.sent[-1]["text"])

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

    async def test_job_and_abroad_lure_queries_route_with_job_scam_hint(self):
        prompts = (
            "bạn tôi tên khang, nói là rủ tôi qua campuchia làm việc nhẹ lương cao, "
            "bạn thấy tôi có nên đi không",
            "Tuyển CTV làm việc tại nhà, đóng phí giữ chỗ 200k trước khi nhận việc",
            "Người quen rủ sang Cam làm máy tính lương 25 triệu bao ăn ở",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt[:30]):
                await self.bot.handle_update(update(prompt))
                sent_body = json.loads(self.backend_requests[-1].content)
                self.assertEqual(sent_body["input_type"], "text")
                self.assertEqual(sent_body["module_hint"], "job_scam")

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
        with self.assertLogs("app.bots.telegram", level="WARNING") as logs:
            await self.bot.handle_update(update())
        self.assertNotIn(TOKEN, str(logs.output))
        self.assertNotIn("private-upstream", str(logs.output))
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
        self.assertEqual(len(self.sent), 6)
        self.assertEqual(self.sent[-1]["text"], RATE_LIMIT)
        self.now = 59.99
        await self.bot.handle_update(update())
        self.assertEqual(len(self.backend_requests), 5)
        self.assertEqual(len(self.sent), 6)
        self.now = 60.0
        await self.bot.handle_update(update())
        self.assertEqual(len(self.backend_requests), 6)
        self.assertEqual(len(self.sent), 7)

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
