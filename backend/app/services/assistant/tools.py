"""Fixed tool list for the SENTINAL assistant (text chat and Live voice).

Each check tool maps to one existing input of ``POST /api/v1/analyze``. Tools only
run content the user actually supplied: the model's argument is grounded against
the user's own messages (chat) or speech transcript (Live) before anything runs.
No shell, SQL, arbitrary URL fetch or model-chosen endpoint exists here.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import extract_entities_bounded

RISK_LABEL_VI = {
    "SAFE": "Chưa thấy dấu hiệu rõ ràng",
    "SUSPICIOUS": "Cần kiểm tra thêm",
    "DANGEROUS": "Nguy cơ cao",
    "UNKNOWN": "Chưa đủ dữ liệu",
}
CHECK_TOOLS = frozenset({"check_message", "check_link", "check_job"})
TOOL_NAMES = CHECK_TOOLS | {"open_check"}
# App screens the assistant may suggest. image/qr/voice need a file the user picks.
OPEN_KINDS = {
    "image": "message",
    "message": "message",
    "qr": "link",
    "link": "link",
    "job": "job",
    "voice": "voice",
}
CHECK_KIND = {"check_message": "message", "check_link": "link", "check_job": "job"}
CHECK_LABEL_VI = {
    "check_message": "Đang kiểm tra nội dung",
    "check_link": "Đang kiểm tra đường link",
    "check_job": "Đang kiểm tra tin tuyển dụng",
}
_SOURCE = "Kết quả của bộ kiểm tra SENTINAL. Giữ nguyên mức rủi ro này khi trả lời."


def declarations(*, live: bool) -> list[dict[str, Any]]:
    """Function declarations; Live waits for each result (BLOCKING) before speaking."""
    blocking: dict[str, Any] = {"behavior": "BLOCKING"} if live else {}
    said = "người dùng đã đọc lên" if live else "người dùng đã gửi"
    return [
        {
            "name": "check_message",
            "description": (
                "Chạy bộ kiểm tra lừa đảo SENTINAL cho nội dung tin nhắn, lời mời chuyển tiền, "
                f"thông báo trúng thưởng, hóa đơn hoặc biên lai dạng chữ mà {said}. "
                "Truyền nguyên văn nội dung cần kiểm tra, không tóm tắt, không thêm chữ."
            ),
            "parameters": {
                "type": "OBJECT",
                "required": ["text"],
                "properties": {"text": {"type": "STRING", "description": "Nguyên văn nội dung."}},
            },
            **blocking,
        },
        {
            "name": "check_link",
            "description": (
                f"Kiểm tra một đường link hoặc tên miền mà {said} bằng bộ phát hiện giả mạo "
                "của SENTINAL. Không tự mở hay đoán đường link."
            ),
            "parameters": {
                "type": "OBJECT",
                "required": ["url"],
                "properties": {
                    "url": {"type": "STRING", "description": "Đường link đúng như người dùng đưa."}
                },
            },
            **blocking,
        },
        {
            "name": "check_job",
            "description": (
                f"Kiểm tra dấu hiệu lừa đảo trong tin tuyển dụng hoặc lời mời làm việc mà {said}."
            ),
            "parameters": {
                "type": "OBJECT",
                "required": ["text"],
                "properties": {
                    "text": {"type": "STRING", "description": "Nguyên văn tin tuyển dụng."}
                },
            },
            **blocking,
        },
        {
            "name": "open_check",
            "description": (
                "Hiện nút để người dùng tự mở màn hình kiểm tra trong ứng dụng. Dùng khi cần ảnh "
                "chụp (image), mã QR (qr), bản ghi âm cuộc gọi nghi giả giọng (voice), "
                "hoặc khi người dùng muốn tự nhập (message, link, job). Không tự gửi dữ liệu."
            ),
            "parameters": {
                "type": "OBJECT",
                "required": ["kind"],
                "properties": {
                    "kind": {"type": "STRING", "enum": sorted(OPEN_KINDS)},
                    "reason": {"type": "STRING", "description": "Một câu ngắn vì sao nên mở."},
                },
            },
            **blocking,
        },
    ]


class _TextArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=10_000)


class _LinkArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str = Field(min_length=3, max_length=2048)


class _OpenArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["image", "message", "qr", "link", "job", "voice"]
    reason: str | None = Field(default=None, max_length=240)


@dataclass
class ToolResult:
    name: str
    for_model: dict[str, Any]
    check: dict[str, Any] | None = None
    action: dict[str, Any] | None = None


@dataclass
class Grounding:
    """What the user really provided. Chat keeps raw messages; Live keeps transcripts."""

    mode: Literal["chat", "live"]
    user_texts: list[str] = field(default_factory=list)


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(c for c in folded if unicodedata.category(c) != "Mn")


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[\w*]+", _plain(text)) if len(w) >= 2}


def _overlap(candidate: str, source: str) -> float:
    words = _words(candidate)
    return len(words & _words(source)) / len(words) if words else 0.0


def _grounded_text(text: str, grounding: Grounding) -> str | None:
    """Return the user's own text to analyze, or None when the model invented it."""
    if grounding.mode == "live":
        heard = " ".join(grounding.user_texts)
        return text if _overlap(text, heard) >= 0.5 else None
    best: tuple[float, int] = (0.0, -1)
    for index, raw in enumerate(grounding.user_texts):
        # The model saw masked text; compare in that space, then run the raw original.
        score = _overlap(text, mask_text(raw))
        if score >= best[0]:
            best = (score, index)
    return grounding.user_texts[best[1]] if best[0] >= 0.6 else None


def _host(url: str) -> str:
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return ""
    return host.casefold().removeprefix("www.")


def _grounded_url(url: str, grounding: Grounding) -> str | None:
    candidate = url.strip().strip("<>\"'")
    if not re.match(r"(?i)^https?://", candidate):
        candidate = "https://" + candidate
    host = _host(candidate)
    if not host or "." not in host:
        return None
    if grounding.mode == "live":
        label = re.sub(r"[^a-z0-9]", "", _plain(host.split(".")[0]))
        heard = re.sub(r"[^a-z0-9]", "", _plain(" ".join(grounding.user_texts)))
        return candidate if len(label) >= 3 and label in heard else None
    for raw in reversed(grounding.user_texts):
        entities, _ = extract_entities_bounded(raw)
        for found in entities.urls:
            if _host(found) == host:
                return str(found)
        if host in raw.casefold():
            return candidate
    return None


def _preview(text: str) -> str:
    compact = " ".join(mask_text(text).split())
    return compact if len(compact) <= 120 else compact[:117] + "…"


def model_summary(result: dict[str, Any]) -> dict[str, Any]:
    risk = result.get("risk_level", "UNKNOWN")
    return {
        "ok": True,
        "risk_level": risk,
        "risk_label_vi": RISK_LABEL_VI.get(risk, RISK_LABEL_VI["UNKNOWN"]),
        "status": result.get("status"),
        "reasons_vi": list(result.get("reasons_vi") or [])[:3],
        "recommendations_vi": list(result.get("recommendations_vi") or [])[:3],
        "limitations_vi": list(result.get("limitations_vi") or [])[:2],
        "source": _SOURCE,
    }


def summary_text(result: dict[str, Any]) -> str:
    """Deterministic short reply: verdict, up to three reasons, next step."""
    risk = result.get("risk_level", "UNKNOWN")
    lines = [f"SENTINAL đánh giá: {RISK_LABEL_VI.get(risk, RISK_LABEL_VI['UNKNOWN'])}."]
    lines += [f"• {reason}" for reason in list(result.get("reasons_vi") or [])[:3]]
    advice = list(result.get("recommendations_vi") or [])
    if advice:
        lines.append(f"Nên làm: {advice[0]}")
    return "\n".join(lines)


async def call_analyze(app: Any, peer: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Run the public analyze contract in-process, keeping its guards and rate limit per peer."""
    transport = httpx.ASGITransport(app=app, client=(peer, 0))
    async with httpx.AsyncClient(
        transport=transport, base_url="http://127.0.0.1", timeout=75
    ) as client:
        response = await client.post("/api/v1/analyze", json=payload)
    try:
        body = response.json()
    except ValueError:
        body = {}
    return response.status_code, body if isinstance(body, dict) else {}


def _failure(name: str, message: str, subject: str = "") -> ToolResult:
    check = None
    if name in CHECK_TOOLS:
        check = {
            "id": str(uuid.uuid4()),
            "tool": name,
            "kind": CHECK_KIND[name],
            "subject": subject,
            "status": "error",
            "result": None,
            "error_vi": message,
        }
    return ToolResult(name, {"ok": False, "error_vi": message}, check=check)


async def run_tool(app: Any, peer: str, name: str, args: Any, grounding: Grounding) -> ToolResult:
    if name not in TOOL_NAMES or not isinstance(args, dict):
        return ToolResult(str(name)[:40], {"ok": False, "error_vi": "Công cụ không được phép."})
    try:
        if name == "open_check":
            chosen = _OpenArgs.model_validate(args)
            kind = OPEN_KINDS[chosen.kind]
            action = {"type": "open_check", "kind": kind, "variant": chosen.kind}
            return ToolResult(
                name,
                {
                    "ok": True,
                    "shown": "Ứng dụng đã hiện nút để người dùng tự mở màn hình kiểm tra.",
                },
                action=action,
            )
        if name == "check_link":
            url = _grounded_url(_LinkArgs.model_validate(args).url, grounding)
            if url is None:
                return _failure(
                    name,
                    "Chưa nhận rõ đường link người dùng đưa. Nhờ người dùng nhắn đúng đường link "
                    "trong khung chat để kiểm tra chính xác.",
                )
            payload: dict[str, Any] = {"input_type": "url", "url": url}
            subject = _preview(url)
        else:
            text = _grounded_text(_TextArgs.model_validate(args).text, grounding)
            if text is None:
                return _failure(
                    name,
                    "Chỉ kiểm tra nội dung người dùng đã gửi hoặc đọc lên. "
                    "Hỏi người dùng gửi nguyên văn nội dung cần kiểm tra.",
                )
            payload = {
                "input_type": "job" if name == "check_job" else "text",
                "text": text[:10_000],
            }
            subject = _preview(text)
    except ValidationError:
        return _failure(name, "Thông tin gửi vào công cụ chưa hợp lệ.")

    try:
        status, body = await call_analyze(app, peer, payload)
    except Exception:
        return _failure(name, "Chưa kiểm tra được vì dịch vụ đang gián đoạn.", subject)
    if status != 200:
        error = body.get("error")
        message = error.get("message_vi") if isinstance(error, dict) else None
        message = message if isinstance(message, str) else None
        return _failure(
            name, f"Chưa kiểm tra được. {message or 'Dịch vụ kiểm tra đang bận.'}", subject
        )
    if body.get("status") == "ERROR":
        return _failure(name, "Chưa kiểm tra được nội dung này. Có thể thử lại sau.", subject)
    check = {
        "id": str(uuid.uuid4()),
        "tool": name,
        "kind": CHECK_KIND[name],
        "subject": subject,
        "status": "done",
        "result": body,
        "error_vi": None,
    }
    return ToolResult(name, model_summary(body), check=check)
