"""SENTINAL assistant endpoints: chat (HTTP) and SENTINAL Live (WebSocket)."""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections import OrderedDict, deque
from typing import Any

from fastapi import APIRouter, HTTPException, Request, WebSocket
from pydantic import ValidationError

from app.services.assistant import chat, live
from app.services.assistant.config import AssistantConfig

router = APIRouter(prefix="/api/v1/assistant")
MAX_CHAT_BODY = 64 * 1024
CHAT_PER_MINUTE = 12
MAX_LIVE_SESSIONS = 3
_LOCAL_ORIGIN = re.compile(r"^https?://(localhost|127\.0\.0\.1)(:\d{1,5})?$")


def _failure(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message_vi": message})


def _config(state: Any) -> AssistantConfig:
    value = getattr(state, "assistant", None)
    return value if isinstance(value, AssistantConfig) else AssistantConfig()


def _peer(scope_client: Any) -> str:
    return str((scope_client or ("unknown",))[0])


class _Window:
    """Per-peer sliding minute window, in-process like the shared RequestGuards."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.peers: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, peer: str) -> bool:
        now = time.monotonic()
        history = self.peers.setdefault(peer, deque())
        self.peers.move_to_end(peer)
        while history and history[0] <= now - 60:
            history.popleft()
        if len(history) >= self.limit:
            return False
        history.append(now)
        while len(self.peers) > 1024:
            self.peers.popitem(last=False)
        return True


def _state(app_state: Any) -> dict[str, Any]:
    shared = getattr(app_state, "assistant_runtime", None)
    if shared is None:
        shared = {
            "chat_window": _Window(CHAT_PER_MINUTE),
            "chat_slots": asyncio.Semaphore(4),
            "live_peers": set(),
        }
        app_state.assistant_runtime = shared
    return shared


@router.get("/status")
async def status(request: Request) -> dict[str, Any]:
    config = _config(request.app.state)
    return {
        "chat": "ai" if config.chat_ready else "basic",
        "live": "available" if config.live_ready else "unavailable",
    }


@router.post("/chat")
async def assistant_chat(request: Request) -> dict[str, Any]:
    runtime = _state(request.app.state)
    peer = _peer(request.client)
    if not runtime["chat_window"].allow(peer):
        raise _failure(429, "RATE_LIMITED", "Bạn hỏi hơi nhanh. Chờ một chút rồi thử lại nhé.")
    if request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/json":
        raise _failure(415, "UNSUPPORTED_MEDIA_TYPE", "Chỉ nhận JSON.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_CHAT_BODY:
            raise _failure(413, "BODY_TOO_LARGE", "Cuộc trò chuyện quá dài. Hãy bắt đầu cuộc mới.")
    try:
        parsed = chat.ChatRequest.model_validate(json.loads(body))
    except (ValueError, ValidationError, RecursionError):
        raise _failure(422, "INVALID_INPUT", "Tin nhắn chưa hợp lệ.") from None
    slots: asyncio.Semaphore = runtime["chat_slots"]
    try:
        async with asyncio.timeout(1):
            await slots.acquire()
    except TimeoutError:
        raise _failure(429, "RATE_LIMITED", "Trợ lý đang bận, thử lại sau nhé.") from None
    try:
        async with asyncio.timeout(110):
            return await chat.reply(request.app, peer, _config(request.app.state), parsed)
    except TimeoutError:
        raise _failure(
            504, "ASSISTANT_TIMEOUT", "Trợ lý trả lời quá lâu. Bạn thử lại nhé."
        ) from None
    finally:
        slots.release()


def _origin_allowed(socket: WebSocket) -> bool:
    origin = socket.headers.get("origin")
    if origin is None:
        return True  # Native apps send no Origin; TrustedHost still bounds Host.
    from app.main import ORIGINS

    return origin in ORIGINS or bool(_LOCAL_ORIGIN.fullmatch(origin))


@router.websocket("/live")
async def assistant_live(socket: WebSocket) -> None:
    if not _origin_allowed(socket):
        await socket.close(code=1008)
        return
    runtime = _state(socket.app.state)
    peers: set[str] = runtime["live_peers"]
    peer = _peer(socket.client)
    await socket.accept()
    if peer in peers or len(peers) >= MAX_LIVE_SESSIONS:
        await socket.send_json(
            {
                "type": "error",
                "message": "Đang có một phiên SENTINAL Live mở. Đóng phiên cũ rồi thử lại.",
            }
        )
        await socket.close()
        return
    peers.add(peer)
    try:
        await live.serve(socket, _config(socket.app.state), peer)
    finally:
        peers.discard(peer)
