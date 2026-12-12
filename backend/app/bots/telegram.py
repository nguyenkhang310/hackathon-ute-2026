"""Optional private-chat transport for the shared backend; no detection logic here."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import time
import unicodedata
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
    "👋 Chào bạn, mình là trợ lý tư vấn phòng chống lừa đảo ShipCODE SENTINAL.\n\n"
    "Bạn đang phân vân trước một tin nhắn, lời mời làm việc hay đường link lạ? "
    "Hãy gửi cho mình để cùng kiểm tra nhé:\n"
    "• Tin nhắn, tình huống cần tư vấn hoặc liên kết (tối đa 10.000 ký tự).\n"
    "• Ảnh chụp màn hình PNG/JPEG (tối đa 10 MiB), có thể kèm câu hỏi.\n\n"
    "Lệnh nhanh: /id xem Chat ID · /help xem hướng dẫn.\n"
    "Tối đa 5 yêu cầu/phút; ảnh có thể cần khoảng một phút để đọc chữ. "
    "Hiện mình chưa hỗ trợ file âm thanh.\n\n"
    "🔒 Bạn nhớ che thông tin cá nhân nhạy cảm trước khi gửi nhé (nội dung đi qua Telegram; "
    "ảnh có thể được gửi tới dịch vụ đọc chữ của Google khi bật OCR).\n"
    "Mình hỗ trợ nhận diện dấu hiệu rủi ro chứ không xác minh danh tính hay giao dịch thật."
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


_OFFICIAL_PORTALS = (
    "dolab.moha.gov.vn",
    "dangkykinhdoanh.gov.vn",
    "dichvucong.gov.vn",
    "bocongan.gov.vn",
    "ais.gov.vn",
    "canhbao.ncsc.gov.vn",
    "chongluadao.vn",
    "tinnhiemmang.vn",
)
_OFFICIAL_PORTAL_RE = re.compile(
    r"(?<![\w@/.-])(?:https?://)?("
    + "|".join(re.escape(host) for host in _OFFICIAL_PORTALS)
    + r")/?(?!(?:\.[A-Za-z0-9_-]|:\d|/\S|[?#=&]))",
    re.IGNORECASE,
)
_LEADING_QUOTE_RE = re.compile(r'^\s*[“"][^”"]{1,360}[”"]\s*[—–-]\s*')
_INLINE_QUOTE_RE = re.compile(r':\s*[“"][^”"]{1,360}[”"]\s*[—–-]\s*')
_PAREN_QUOTE_RE = re.compile(r'\s*\([“"][^”"]{1,360}[”"]\)(?=\s*:)')
_SCORECARD_HEADLINE_RE = re.compile(r"^Chỉ số rủi ro\s+[^:]{1,60}:\s*", re.IGNORECASE)
_GENERIC_LIMITATION_PREFIXES = (
    "Chưa xác minh danh tính người gửi",
    "Chưa xác minh doanh nghiệp, danh tính",
    "Chỉ đánh giá nội dung; chưa xác minh người gửi",
    "Chưa cấu hình lưu kết quả;",
    "Đối chiếu doanh nghiệp chỉ dùng danh mục nguồn có sẵn",
    "Doanh nghiệp chưa có trong danh mục nguồn tin cậy",
    "Chỉ số rủi ro là tổng điểm",
    "Chỉ số theo bộ tiêu chí công khai",
    "Đã bỏ qua tín hiệu từ khóa",
    "Chưa đối chiếu đầy đủ bài đang kiểm tra với đường dẫn tin chính thức",
    "Có bước giả lập; chỉ dùng kiểm thử",
    "Kết quả AI không hợp lệ hoặc bằng chứng không khớp",
    "Một số dẫn chứng AI không khớp nội dung",
)
_JOB_DIRECT_RE = re.compile(
    r"\b(?:"
    r"tuyen dung|ung tuyen|tin tuyen|nha tuyen dung|phong van|"
    r"xin viec|tim viec|nhan viec|mo ta cong viec|vi tri tuyen|"
    r"viec nhe luong cao|viec nhe|luong cao|thu nhap cao|"
    r"cong tac vien|tuyen ctv|lam ctv|ctv online|"
    r"viec lam tai nha|lam viec tai nha|lam them tai nha|viec lam online|"
    r"xuat khau lao dong|xkld|lao dong nuoc ngoai|"
    r"lam nhiem vu|chot don ao|tang tuong tac|nhan hoa hong|rut hoa hong|"
    r"phi giu cho|phi dong phuc|phi ho so|phi dao tao|dat coc nhan viec|coc giu suat"
    r")\b"
)
_ABROAD_PLACE_RE = re.compile(
    r"\b(?:campuchia|cambodia|myanmar|philippines|dubai|nuoc ngoai|xuat canh|"
    r"bien gioi|tieu ngach)\b|\b(?:qua|sang|di|ben|o|tai)\s+(?:cam|lao|thai)\b"
)
_ABROAD_WORK_RE = re.compile(
    r"\b(?:lam\b|viec\b|luong\b|thu nhap|tuyen|xkld|bao an o|bao ve)"
)
_JOB_TOPIC_RE = re.compile(
    r"\b(?:viec lam|cong viec|di lam|lam them|nhan vien|thuc tap|"
    r"part[\s-]?time|full[\s-]?time|hr)\b"
)
_JOB_DETAIL_RE = re.compile(
    r"\b(?:luong|thu nhap|hoa hong|dat coc|dong phi|nop phi|ung truoc|nap tien|"
    r"giu cccd|giu giay to|ho chieu|ma so thue|dong phuc|ho so)\b"
)


def _fold_vi(text: str) -> str:
    lowered = text.lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped).strip()


def _infer_module_hint(text: str) -> str | None:
    """Add job_scam hint when natural-language text asks about jobs or work-abroad offers."""
    if not text or not text.strip() or text.lstrip().startswith("/"):
        return None
    folded = _fold_vi(text[:10_000])
    if _JOB_DIRECT_RE.search(folded):
        return "job_scam"
    if _ABROAD_PLACE_RE.search(folded) and _ABROAD_WORK_RE.search(folded):
        return "job_scam"
    if _JOB_TOPIC_RE.search(folded) and _JOB_DETAIL_RE.search(folded):
        return "job_scam"
    return None


def _visible(value: str, limit: int = 280) -> str:
    kept: list[tuple[str, str]] = []

    def _hold_official(match: re.Match[str]) -> str:
        placeholder = f"XOFFICIALPORTAL{len(kept)}Z"
        while placeholder in value:
            placeholder = f"X{placeholder}Z"
        kept.append((placeholder, match.group(1).lower()))
        return placeholder

    staged = _OFFICIAL_PORTAL_RE.sub(_hold_official, value)
    omitted = redact_url_candidates(staged, lambda _: "[liên kết đã ẩn]")
    cleaned = " ".join(redact_labelled_secrets(mask_text(omitted)).split())
    for placeholder, host in kept:
        cleaned = cleaned.replace(placeholder, host)
    return _shorten(cleaned, limit)


def _advisory_reasons(result: AnalysisResponse) -> list[str]:
    raw_candidates: list[str] = []
    headline_fallback: str | None = None
    for item in result.reasons_vi:
        without_quotes = _INLINE_QUOTE_RE.sub(": ", _LEADING_QUOTE_RE.sub("", item))
        stripped = _PAREN_QUOTE_RE.sub("", without_quotes).strip()
        if not stripped:
            continue
        if _SCORECARD_HEADLINE_RE.match(stripped):
            tail = _SCORECARD_HEADLINE_RE.sub("", stripped).strip()
            if tail and headline_fallback is None:
                headline_fallback = tail[0].upper() + tail[1:]
            continue
        if stripped == "Chưa thấy dấu hiệu cảnh báo rõ trong phần nội dung đã xử lý.":
            stripped = (
                "Trong phần nội dung bạn gửi chưa xuất hiện các mẫu lừa đảo phổ biến như "
                "đòi mã OTP, mật khẩu, phí giữ chỗ hay thúc ép chuyển tiền gấp."
            )
        raw_candidates.append(stripped)

    if isinstance(result.job_details, dict):
        criteria = result.job_details.get("criteria")
        if isinstance(criteria, list):
            for entry in criteria:
                if len(raw_candidates) >= 3 or not isinstance(entry, dict):
                    break
                points = entry.get("points")
                label = entry.get("label_vi")
                why = entry.get("why_vi")
                if (
                    entry.get("status") == "HIT"
                    and isinstance(points, int)
                    and not isinstance(points, bool)
                    and points > 0
                    and isinstance(label, str)
                    and isinstance(why, str)
                    and label.strip()
                    and why.strip()
                ):
                    prefix = label.strip().lower()
                    if not any(existing.lower().startswith(prefix) for existing in raw_candidates):
                        raw_candidates.append(f"{label.strip()}: {why.strip()}")

    if result.risk_level in {"SUSPICIOUS", "DANGEROUS"}:
        positive = [
            item
            for item in raw_candidates
            if not item.startswith(("Chưa thấy dấu hiệu", "Trong phần nội dung bạn gửi chưa"))
        ]
        if positive:
            raw_candidates = positive

    if not raw_candidates and headline_fallback:
        raw_candidates.append(headline_fallback)

    bullets: list[str] = []
    for item in raw_candidates:
        if (text := _visible(item, 280)) and text not in bullets:
            bullets.append(text)
        if len(bullets) >= 3:
            break
    return bullets


def _advisory_recommendations(result: AnalysisResponse) -> list[str]:
    bullets: list[str] = []
    for item in result.recommendations_vi:
        rewritten = item.strip()
        generic_advice = (
            "Xác minh nguồn gửi bằng kênh chính thức đã biết trước khi làm theo yêu cầu nhạy cảm."
        )
        if rewritten == generic_advice:
            rewritten = (
                "Hãy chủ động kiểm tra lại người liên hệ hoặc đơn vị được nhắc tới qua kênh "
                "chính thức đã biết trước khi chuyển tiền, đi gặp hay gửi thông tin cá nhân."
            )
        if (text := _visible(rewritten, 280)) and text not in bullets:
            bullets.append(text)
        if len(bullets) >= 3:
            break
    return bullets


def format_result(payload: Mapping[str, Any]) -> str:
    """Render validated server decisions in a conversational advisory voice without raw quotes."""
    result = AnalysisResponse.model_validate(payload)
    is_job = "job_scam" in result.modules_run or result.category == "JOB_SCAM"
    risk_title = {
        "SAFE": "🟢 CHƯA PHÁT HIỆN RỦI RO RÕ",
        "SUSPICIOUS": "🟠 CÓ DẤU HIỆU ĐÁNG NGỜ",
        "DANGEROUS": "🔴 MỨC RỦI RO CAO — NGUY HIỂM",
        "UNKNOWN": "⚪ CẦN KIỂM TRA THÊM",
    }[result.risk_level]
    opening = {
        "SAFE": (
            "Qua nội dung bạn gửi, hiện mình chưa thấy dấu hiệu lừa đảo điển hình; "
            "tuy nhiên bạn vẫn nên giữ sự cẩn trọng khi giao dịch hoặc chia sẻ thông tin nhé."
        ),
        "SUSPICIOUS": (
            "Mình khuyên bạn nên hết sức cảnh giác — chưa nên nhận lời, đi theo hay đóng "
            "bất kỳ khoản tiền nào trước khi tự kiểm chứng thật kỹ nhé."
            if is_job
            else "Mình khuyên bạn nên hết sức cảnh giác — khoan tin hoặc làm theo lời đề nghị "
            "này khi chưa tự kiểm chứng qua kênh chính thức nhé."
        ),
        "DANGEROUS": (
            "Mình khuyên bạn tuyệt đối KHÔNG làm theo yêu cầu này — không chuyển tiền và "
            "không cung cấp mã OTP, mật khẩu hay giấy tờ cá nhân nhé."
        ),
        "UNKNOWN": (
            "Chưa thể kết luận an toàn hay lừa đảo. Hiện mình chưa có đủ cơ sở chắc chắn "
            "từ thông tin này, nên bạn khoan vội tin hay làm theo ngay nhé."
        ),
    }[result.risk_level]
    header = [risk_title, opening]
    if result.analysis_mode == "MOCK":
        header.append("⚠️ Chế độ GIẢ LẬP — không dùng để đánh giá thật.")
    sections = ["\n".join(header)]

    reasons = _advisory_reasons(result)
    if reasons:
        sections.append(
            "\n".join(["💬 Nhận định về tình huống của bạn", *("• " + text for text in reasons)])
        )
    advice = _advisory_recommendations(result)
    if advice:
        sections.append(
            "\n".join(["👉 Lời khuyên dành cho bạn", *("• " + text for text in advice)])
        )

    if result.receipt_assessment is not None:
        document = (
            "Biên lai chuyển tiền"
            if result.receipt_assessment.document_type == "transfer_receipt"
            else "Hóa đơn"
        )
        sections.append(
            f"🧾 Lưu ý về {document}\n"
            "Chưa xác minh ảnh thật hoặc giao dịch thành công — bạn hãy tự mở ứng dụng "
            "ngân hàng của mình để kiểm tra số dư thực tế nhé."
        )

    notes: list[str] = []
    status_note = {
        "ANALYZED": "",
        "NEED_REVIEW": "Tình huống này cần kiểm tra thêm từ nguồn chính thức.",
        "PARTIAL": "Mới kiểm tra được một phần thông tin.",
        "ERROR": "Hệ thống chưa phân tích trọn vẹn được nội dung này.",
    }[result.status]
    if result.analysis_mode == "RULES_ONLY":
        status_note = (
            f"{status_note[:-1]} (tạm phân tích bằng bộ quy tắc)."
            if status_note
            else "Đang phân tích nhanh bằng bộ quy tắc nội bộ."
        )
    if status_note:
        notes.append(status_note)
    extra_limits = [
        text
        for item in result.limitations_vi
        if not item.strip().startswith(_GENERIC_LIMITATION_PREFIXES)
        and (text := _visible(item, 220))
    ][:2]
    notes.extend("• " + text for text in extra_limits)
    closing = (
        "Mình tư vấn dựa trên nội dung bạn chia sẻ, chưa xác minh được danh tính ngoài đời "
        "của người rủ hay nhà tuyển dụng — ngay cả khi là người quen, bạn vẫn nên tự tra cứu "
        "giấy phép chính thức trước khi quyết định nhé."
        if is_job
        else "Mình tư vấn dựa trên nội dung bạn chia sẻ, chưa xác minh được danh tính thật "
        "của người gửi — bạn hãy luôn kiểm chứng qua kênh chính thức trước khi quyết định nhé."
    )
    notes.append(closing)
    sections.append("📌 Lưu ý nhỏ\n" + "\n".join(notes))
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
            if (hint := _infer_module_hint(text)) is not None:
                fields["module_hint"] = hint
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
