"""Optional private-chat transport for the shared backend; no detection logic here."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import time
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values

from app.schemas.http import AnalysisResponse
from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import redact_labelled_secrets, redact_url_candidates

LOGGER = logging.getLogger(__name__)
MAX_PHOTO_BYTES = 10 * 1024 * 1024
HELP = (
    "🛡 ShipCODE SENTINAL\n\n"
    "Gửi nội dung bạn muốn kiểm tra:\n"
    "• Tin nhắn hoặc liên kết (tối đa 10.000 ký tự).\n"
    "• Ảnh PNG/JPEG (tối đa 10 MiB), có thể kèm lời nhắn.\n\n"
    "Lệnh nhanh: /id xem Chat ID · /help xem hướng dẫn.\n"
    "Tối đa 5 yêu cầu/phút; ảnh có thể cần khoảng một phút. "
    "Bot này chưa hỗ trợ âm thanh.\n\n"
    "🔒 Hãy che thông tin cá nhân trước khi gửi. Telegram nhận nội dung; "
    "Google có thể nhận ảnh để đọc chữ nếu được bật.\n"
    "Kết quả không xác minh danh tính hoặc giao dịch."
)
ERROR = "Chưa xử lý được yêu cầu. Vui lòng thử lại hoặc dùng web; không coi đây là an toàn."
RATE_LIMIT = (
    "⏳ Bạn đã gửi 5 yêu cầu trong một phút.\n\n"
    "Vui lòng chờ khoảng một phút rồi gửi lại."
)
MAX_NOTICE_CHATS = 256
MAX_REQUEST_CHATS = 256
BUSY = "⏳ Bot đang bận.\n\nBạn vui lòng chờ khoảng một phút rồi gửi lại."


def _shorten(text: str, limit: int) -> str:
    """Bound Telegram text in UTF-16 units without cutting an emoji in half."""
    return text.encode("utf-16-le", errors="replace")[:limit * 2].decode(
        "utf-16-le", errors="ignore",
    )


class BotError(ValueError):
    """Sanitized transport/configuration failure, never an upstream error message."""


@dataclass(frozen=True)
class BotConfig:
    token: str = field(repr=False)
    allowed_chat_ids: frozenset[int] = frozenset()
    backend_url: str = "http://127.0.0.1:8000"
    public_demo: bool = False

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9]{5,20}:[A-Za-z0-9_-]{20,200}", self.token):
            raise BotError("TELEGRAM_BOT_TOKEN chưa hợp lệ.")
        try:
            url = urlsplit(self.backend_url)
            valid = (
                url.scheme == "http" and url.hostname in {"127.0.0.1", "localhost", "::1"}
                and not url.username and not url.password and not url.query and not url.fragment
                and url.path in {"", "/"} and (url.port is None or 1 <= url.port <= 65535)
                and not any(ord(char) < 33 or char == "\\" for char in self.backend_url)
            )
        except ValueError:
            valid = False
        if not valid or any(type(chat) is not int or chat <= 0 for chat in self.allowed_chat_ids):
            raise BotError("Chỉ cho phép backend HTTP loopback và ID chat private dạng số.")
        if type(self.public_demo) is not bool:
            raise BotError("TELEGRAM_PUBLIC_DEMO phải là true hoặc false.")


def load_config(env_file: Path | None = None, *, require_allowlist: bool = True) -> BotConfig:
    """Read root .env literally; process environment has priority. Never rewrite it."""
    values: dict[str, str | None] = dict(
        dotenv_values(env_file or Path(__file__).resolve().parents[3] / ".env", interpolate=False)
    )
    values.update({key: value for key, value in os.environ.items() if key.startswith("TELEGRAM_")})
    raw_ids = values.get("TELEGRAM_ALLOWED_CHAT_IDS") or ""
    if raw_ids and not re.fullmatch(r"\s*[0-9]+(?:\s*,\s*[0-9]+)*\s*", raw_ids):
        raise BotError("TELEGRAM_ALLOWED_CHAT_IDS phải là danh sách ID số, cách nhau bởi dấu phẩy.")
    ids = frozenset(int(value.strip()) for value in raw_ids.split(",") if value.strip())
    raw_public = (values.get("TELEGRAM_PUBLIC_DEMO") or "false").strip().lower()
    if raw_public not in {"true", "false"}:
        raise BotError("TELEGRAM_PUBLIC_DEMO phải là true hoặc false.")
    public_demo = raw_public == "true"
    if require_allowlist and not ids and not public_demo:
        raise BotError("Cần TELEGRAM_ALLOWED_CHAT_IDS trước khi chạy bot.")
    return BotConfig(
        values.get("TELEGRAM_BOT_TOKEN") or "", ids,
        values.get("TELEGRAM_BACKEND_URL") or "http://127.0.0.1:8000",
        public_demo,
    )


def format_result(payload: Mapping[str, Any]) -> str:
    """Render validated server decisions, without echoing raw input or model evidence."""
    result = AnalysisResponse.model_validate(payload)

    def visible(value: str, limit: int = 300) -> str:
        omitted = redact_url_candidates(value, lambda _: "[liên kết đã ẩn]")
        return _shorten(" ".join(redact_labelled_secrets(mask_text(omitted)).split()), limit)

    risk = {
        "SAFE": "🟢 CHƯA PHÁT HIỆN RỦI RO", "SUSPICIOUS": "🟠 ĐÁNG NGỜ",
        "DANGEROUS": "🔴 NGUY HIỂM", "UNKNOWN": "⚪ CẦN KIỂM TRA THÊM",
    }[result.risk_level]
    sections = [f"{risk}\nShipCODE SENTINAL"]
    if result.risk_level == "UNKNOWN":
        sections[0] += "\nChưa thể kết luận an toàn hay lừa đảo."
    for title, items in (
        ("🔎 Vì sao?", result.reasons_vi), ("🛡 Bạn nên làm", result.recommendations_vi),
    ):
        bullets = ["• " + text for item in items[:3] if (text := visible(item))]
        if bullets:
            sections.append("\n".join([title, *bullets]))
    if result.receipt_assessment is not None:
        document = (
            "Biên lai chuyển tiền" if result.receipt_assessment.document_type == "transfer_receipt"
            else "Hóa đơn"
        )
        sections.append(f"🧾 {document}\nChưa xác minh ảnh thật hoặc giao dịch thành công.")
    status = {
        "ANALYZED": "Đã phân tích", "NEED_REVIEW": "Cần xác minh thêm",
        "PARTIAL": "Mới kiểm tra được một phần", "ERROR": "Chưa phân tích được",
    }[result.status]
    mode = {
        "REAL": "Phân tích thực tế", "RULES_ONLY": "Chỉ dùng bộ quy tắc",
        "MOCK": "GIẢ LẬP — không dùng để đánh giá thật",
    }[result.analysis_mode]
    scope = [f"ℹ️ {status} · {mode}"]
    scope.extend("• " + text for item in result.limitations_vi[:2]
                 if (text := visible(item, 250)))
    sections.append("\n".join(scope))
    sections.append("Kết quả chỉ hỗ trợ đánh giá, không bảo đảm an toàn hay xác nhận tiền đã vào.")
    return "\n\n".join(sections)


class TelegramBot:
    """Clients, clock and sleep are injected so tests need no network or bot token."""

    def __init__(
        self, config: BotConfig, telegram_client: httpx.AsyncClient,
        backend_client: httpx.AsyncClient, *, clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.config, self.telegram, self.backend = config, telegram_client, backend_client
        self.clock, self.sleep = clock, sleep
        self._requests: dict[int, deque[float]] = {}
        self._analysis_requests: deque[float] = deque()
        self._notices: OrderedDict[int, float] = OrderedDict()
        self._lock = asyncio.Lock()

    async def _json(
        self, client: httpx.AsyncClient, url: str, **kwargs: Any,
    ) -> dict[str, Any]:
        try:
            async with client.stream("POST", url, follow_redirects=False, **kwargs) as response:
                if response.status_code != 200:
                    raise BotError(ERROR)
                body = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    body.extend(chunk)
                    if len(body) > 1024 * 1024:
                        raise BotError(ERROR)
                data = json.loads(body)
                if not isinstance(data, dict):
                    raise BotError(ERROR)
                return data
        except (httpx.HTTPError, ValueError, TypeError):
            raise BotError(ERROR) from None

    async def _call(self, method: str, **payload: Any) -> Any:
        data = await self._json(
            self.telegram, f"https://api.telegram.org/bot{self.config.token}/{method}",
            json=payload, timeout=30,
        )
        if data.get("ok") is not True or "result" not in data:
            raise BotError(ERROR)
        return data["result"]

    async def _send(self, chat: int, text: str) -> None:
        await self._call(
            "sendMessage", chat_id=chat,
            text=_shorten(text.replace(self.config.token, "[đã che]"), 3500),
            link_preview_options={"is_disabled": True},
        )
        LOGGER.info("Telegram: đã gửi phản hồi thành công.")

    async def _notice(self, chat: int, text: str) -> None:
        """At most one access/rate notice per minute; bounded even for unknown chats."""
        now = self.clock()
        previous = self._notices.get(chat)
        if previous is not None and now - previous < 60:
            return
        self._notices[chat] = now
        self._notices.move_to_end(chat)
        while len(self._notices) > MAX_NOTICE_CHATS:
            self._notices.popitem(last=False)
        await self._send(chat, text)

    @staticmethod
    def _private_chat(message: Any) -> int | None:
        if not isinstance(message, dict):
            return None
        chat, sender = message.get("chat"), message.get("from")
        if not isinstance(chat, dict) or not isinstance(sender, dict):
            return None
        chat_id = chat.get("id")
        if (chat.get("type") != "private" or type(chat_id) is not int or chat_id <= 0
                or sender.get("is_bot") is not False or type(sender.get("id")) is not int
                or sender.get("id") != chat_id):
            return None
        return chat_id

    async def discover_chat_ids(self) -> list[int]:
        """One read only: no offset, content output, sendMessage or getFile."""
        updates = await self._call("getUpdates", timeout=0, limit=100)
        if not isinstance(updates, list) or len(updates) > 100:
            raise BotError(ERROR)
        return sorted({chat for update in updates if isinstance(update, dict)
                       if (chat := self._private_chat(update.get("message"))) is not None})

    async def _photo(self, photos: Any) -> tuple[bytes, str]:
        if not isinstance(photos, list) or not photos or len(photos) > 20:
            raise BotError(ERROR)
        photo = photos[-1]
        if not isinstance(photo, dict):
            raise BotError(ERROR)
        file_id, size = photo.get("file_id"), photo.get("file_size", 0)
        if (not isinstance(file_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", file_id)
                or type(size) is not int or not 0 <= size <= MAX_PHOTO_BYTES):
            raise BotError(ERROR)
        metadata = await self._call("getFile", file_id=file_id)
        path = metadata.get("file_path") if isinstance(metadata, dict) else None
        if (not isinstance(path, str) or len(path) > 512
                or not re.fullmatch(r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.(?:jpe?g|png)", path)):
            raise BotError(ERROR)
        async with self.telegram.stream(
            "GET", f"https://api.telegram.org/file/bot{self.config.token}/{path}",
            follow_redirects=False, timeout=30,
        ) as response:
            if response.status_code != 200:
                raise BotError(ERROR)
            mime = response.headers.get("content-type", "").split(";", 1)[0].lower()
            if mime not in {"image/jpeg", "image/png", "application/octet-stream"}:
                raise BotError(ERROR)
            data = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=65536):
                data.extend(chunk)
                if len(data) > MAX_PHOTO_BYTES:
                    raise BotError(ERROR)
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            return bytes(data), "png"
        if data.startswith(b"\xff\xd8\xff"):
            return bytes(data), "jpeg"
        raise BotError(ERROR)

    async def handle_update(self, update: Any) -> None:
        async with self._lock:
            await self._handle_update(update)

    async def _handle_update(self, update: Any) -> None:
        message = update.get("message") if isinstance(update, dict) else None
        chat = self._private_chat(message)
        if not isinstance(message, dict) or chat is None:
            return
        try:
            if not self.config.public_demo and chat not in self.config.allowed_chat_ids:
                await self._notice(
                    chat, "🔒 Bot đang giới hạn cho team thử nghiệm.\n\n"
                    f"Chat ID của bạn: {chat}\n\n"
                    "Gửi số này cho Trung Nghĩa để được cấp quyền, rồi thử lại. "
                    "Đây là ID chat của bạn, không phải token BotFather.",
                )
                return
            now = self.clock()
            if chat not in self._requests:
                self._requests = {
                    key: times for key, times in self._requests.items()
                    if times and now - times[-1] < 60
                }
                if len(self._requests) >= MAX_REQUEST_CHATS:
                    await self._notice(chat, BUSY)
                    return
                self._requests[chat] = deque()
            window = self._requests[chat]
            while window and now - window[0] >= 60:
                window.popleft()
            if len(window) >= 5:
                await self._notice(chat, RATE_LIMIT)
                return
            window.append(now)
            unsupported = ("audio", "voice", "video", "document", "animation")
            if any(kind in message for kind in unsupported):
                await self._send(chat, HELP)
                return
            text = message.get("text", message.get("caption", ""))
            if not isinstance(text, str) or len(text) > 10_000:
                raise BotError(ERROR)
            if text.strip().lower() in {"/start", "/help"}:
                await self._send(chat, HELP)
                return
            if text.strip().lower() == "/id":
                await self._send(chat, f"🪪 Chat ID của bạn: {chat}\n\nChat này đã được cấp quyền.")
                return
            if "photo" not in message and (not text.strip() or text.lstrip().startswith("/")):
                await self._send(chat, HELP)
                return
            while self._analysis_requests and now - self._analysis_requests[0] >= 60:
                self._analysis_requests.popleft()
            if len(self._analysis_requests) >= 20:
                await self._notice(chat, BUSY)
                return
            self._analysis_requests.append(now)
            fields = {"input_type": "text", "text": text, "source": "manual", "language": "vi"}
            endpoint = self.config.backend_url.rstrip("/") + "/api/v1/analyze"
            if "photo" in message:
                data, extension = await self._photo(message["photo"])
                fields["input_type"] = "image"
                result = await self._json(
                    self.backend, endpoint, data=fields,
                    files={"file": (f"image.{extension}", data, f"image/{extension}")}, timeout=65,
                )
            else:
                result = await self._json(self.backend, endpoint, json=fields, timeout=65)
            await self._send(chat, format_result(result))
        except Exception:
            # Do not print exception objects: HTTP errors can contain the bot token URL.
            LOGGER.warning("Telegram: chưa xử lý được yêu cầu; chi tiết riêng tư đã được ẩn.")
            try:
                await self._send(chat, ERROR)
            except Exception:
                pass

    async def run(self) -> None:
        if not self.config.allowed_chat_ids and not self.config.public_demo:
            raise BotError("Cần allowlist trước khi chạy bot.")
        LOGGER.info(
            "Telegram đang chạy: %s. Chỉ nhận chat riêng; không chạy thêm poller.",
            "demo công khai" if self.config.public_demo else "giới hạn theo allowlist",
        )
        offset, backoff = 0, 1
        while True:
            try:
                updates = await self._call("getUpdates", offset=offset, timeout=20, limit=100)
                if not isinstance(updates, list) or len(updates) > 100:
                    raise BotError(ERROR)
                for update in updates:
                    if not isinstance(update, dict) or type(update.get("update_id")) is not int:
                        continue
                    if update["update_id"] < offset:
                        continue
                    offset = max(offset, update["update_id"] + 1)
                    await self.handle_update(update)  # Global sequential processing.
                backoff = 1
            except (BotError, httpx.HTTPError):
                LOGGER.warning(
                    "Telegram polling tạm lỗi; thử lại sau %s giây. "
                    "Kiểm tra mạng và bảo đảm chỉ có một poller.", backoff,
                )
                await self.sleep(backoff)
                backoff = min(backoff * 2, 30)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true", help="Bật bot theo cấu hình quyền chat private")
    mode.add_argument(
        "--discover-chat", action="store_true", help="Đọc ID private đang pending một lần",
    )
    args = parser.parse_args(argv)
    if not args.run and not args.discover_chat:
        parser.print_help()
        return 0

    async def start() -> None:
        config = load_config(require_allowlist=args.run)
        # These libraries log request URLs at INFO/DEBUG, including Telegram credentials.
        for name in ("httpx", "httpcore"):
            logging.getLogger(name).disabled = True
        LOGGER.setLevel(logging.INFO)
        LOGGER.propagate = False
        if not LOGGER.handlers:
            LOGGER.addHandler(logging.StreamHandler())
        async with httpx.AsyncClient(trust_env=False) as telegram:
            async with httpx.AsyncClient(trust_env=False) as backend:
                bot = TelegramBot(config, telegram, backend)
                if args.discover_chat:
                    for chat in await bot.discover_chat_ids():
                        print(chat)
                else:
                    await bot.run()
    try:
        asyncio.run(start())
    except KeyboardInterrupt:
        return 0
    except Exception:
        print("Bot chưa chạy được. Kiểm tra token, allowlist và backend local; không in secret.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
