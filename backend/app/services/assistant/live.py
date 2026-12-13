"""SENTINAL Live: server-side relay between the app and the Gemini Live API.

The Gemini key stays on the server (no key or token reaches the client). The app
streams 16 kHz PCM; the relay forwards it, returns 24 kHz speech and transcripts,
and executes only the fixed tool list in ``tools.py``.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import time
import uuid
from contextlib import suppress
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus, WebSocketException

from .config import LIVE_VOICES, AssistantConfig
from .prompts import LIVE_INSTRUCTION
from .tools import CHECK_LABEL_VI, CHECK_TOOLS, Grounding, declarations, run_tool

logger = logging.getLogger(__name__)
GEMINI_LIVE_URL = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)
SESSION_SECONDS = 600  # Audio-only Live sessions are capped at 15 minutes upstream.
MAX_CLIENT_MESSAGE = 64_000
MAX_TOOLS_PER_TURN = 3
CONNECT_SECONDS = 12

PROVIDER_MESSAGES = {
    "rate_limited": "SENTINAL Live đang quá tải lượt dùng. Bạn thử lại sau ít phút nhé.",
    "rejected": "SENTINAL Live chưa được cấp quyền dùng giọng nói. Hãy báo người vận hành.",
    "configuration": "SENTINAL Live chưa cấu hình đúng. Hãy báo người vận hành.",
    "unavailable": "SENTINAL Live tạm thời chưa kết nối được. Bạn thử lại sau nhé.",
}


class LiveFailure(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason if reason in PROVIDER_MESSAGES else "unavailable"
        super().__init__(PROVIDER_MESSAGES[self.reason])

    def event(self) -> dict[str, Any]:
        return {
            "type": "error",
            "code": "live_provider_" + self.reason,
            "message": str(self),
            "retryable": self.reason == "unavailable",
        }


class ClientError(Exception):
    """Malformed client traffic; the message is safe to show."""


def provider_failure(error: BaseException) -> LiveFailure:
    if isinstance(error, LiveFailure):
        return error
    if isinstance(error, InvalidStatus):
        status = error.response.status_code
        return LiveFailure(
            "rate_limited"
            if status == 429
            else "rejected"
            if status in (401, 403)
            else "configuration"
            if status in (400, 404)
            else "unavailable"
        )
    if isinstance(error, ConnectionClosed) and error.rcvd is not None:
        reason = error.rcvd.reason.casefold()
        if "resource_exhausted" in reason or "quota" in reason or "rate" in reason:
            return LiveFailure("rate_limited")
        if "api key" in reason or "permission" in reason or "unauthenticated" in reason:
            return LiveFailure("rejected")
        if error.rcvd.code == 1007:
            return LiveFailure("configuration")
    return LiveFailure("unavailable")


def check_packet(packet: dict[str, Any]) -> None:
    error = packet.get("error")
    if not isinstance(error, dict):
        return
    code, status = error.get("code"), error.get("status")
    if code == 429 or status == "RESOURCE_EXHAUSTED":
        raise LiveFailure("rate_limited")
    if code in (401, 403) or status in ("UNAUTHENTICATED", "PERMISSION_DENIED"):
        raise LiveFailure("rejected")
    if code in (400, 404) or status in ("INVALID_ARGUMENT", "NOT_FOUND"):
        raise LiveFailure("configuration")
    raise LiveFailure("unavailable")


def live_setup(model: str, language: str, voice: str) -> dict[str, Any]:
    return {
        "setup": {
            "model": "models/" + model,
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": LIVE_VOICES[language][voice]}
                    }
                },
            },
            "systemInstruction": {"parts": [{"text": LIVE_INSTRUCTION[language]}]},
            "inputAudioTranscription": {
                "languageCodes": ["vi-VN" if language == "vi" else "en-US"],
                "customVocabulary": [
                    "SENTINAL",
                    "OTP",
                    "Zalo",
                    "chuyển khoản",
                    "mã QR",
                    "đường link",
                    "tuyển dụng",
                    "trúng thưởng",
                    "công an",
                    "ngân hàng",
                    "lừa đảo",
                ],
            },
            "outputAudioTranscription": {},
            # Older speakers pause more: wait longer before ending their turn.
            "realtimeInputConfig": {
                "automaticActivityDetection": {
                    "prefixPaddingMs": 300,
                    "silenceDurationMs": 1000,
                    "endOfSpeechSensitivity": "END_SENSITIVITY_LOW",
                }
            },
            "tools": [{"functionDeclarations": declarations(live=True)}],
        }
    }


def read_json(message: Any, limit: int) -> dict[str, Any]:
    if not isinstance(message, (str, bytes)) or len(message) > limit:
        raise ClientError("Gói dữ liệu Live không hợp lệ.")
    try:
        data = json.loads(message)
    except (ValueError, UnicodeError):
        raise ClientError("Gói dữ liệu Live không hợp lệ.") from None
    if not isinstance(data, dict):
        raise ClientError("Gói dữ liệu Live không hợp lệ.")
    return data


class Turn:
    def __init__(self) -> None:
        self.id = str(uuid.uuid4())
        self.user = ""
        self.assistant = ""
        self.checks: list[dict[str, Any]] = []
        self.actions: list[dict[str, Any]] = []
        self.tools = 0


class LiveSession:
    def __init__(self, socket: WebSocket, upstream: Any, peer: str, language: str) -> None:
        self.socket = socket
        self.upstream = upstream
        self.peer = peer
        self.language = language
        self.turn = Turn()
        self.heard: list[str] = []
        self.started = time.monotonic()
        self.audio_seconds = 0.0
        self.audio_frames = 0
        self.run_id = 0
        self.tool_task: asyncio.Task[Any] | None = None
        self.send_lock = asyncio.Lock()

    async def emit(self, event: dict[str, Any]) -> None:
        async with self.send_lock:
            await self.socket.send_json(event)

    # Client -> Gemini -------------------------------------------------------
    async def microphone(self) -> bool:
        """Return True on a clean finish request from the app."""
        async for message in self.socket.iter_text():
            data = read_json(message, MAX_CLIENT_MESSAGE)
            kind = data.get("type")
            if kind == "finish":
                return True
            if kind == "cancel":
                if self.tool_task is not None and not self.tool_task.done():
                    self.tool_task.cancel()
                continue
            if kind == "mute":
                # Tell server VAD the stream paused so it can close the current utterance.
                await self.upstream.send('{"realtimeInput":{"audioStreamEnd":true}}')
                continue
            if kind in ("turn", "speech_start"):
                continue  # Server-side activity detection owns turn boundaries.
            rate = data.get("rate")
            if kind != "audio" or type(rate) is not int or not 8000 <= rate <= 48000:
                raise ClientError("Định dạng micro không được hỗ trợ.")
            encoded = data.get("data")
            try:
                pcm = base64.b64decode(encoded if isinstance(encoded, str) else "", validate=True)
            except (ValueError, binascii.Error):
                raise ClientError("Âm thanh micro không hợp lệ.") from None
            if not pcm or len(pcm) % 2 or len(pcm) > rate:
                raise ClientError("Gói âm thanh micro không hợp lệ.")
            self.audio_seconds += len(pcm) / (rate * 2)
            if self.audio_seconds > time.monotonic() - self.started + 3:
                raise ClientError("Âm thanh gửi quá nhanh. Bạn mở lại phiên nhé.")
            await self.upstream.send(
                json.dumps(
                    {
                        "realtimeInput": {
                            "audio": {"mimeType": f"audio/pcm;rate={rate}", "data": encoded}
                        }
                    }
                )
            )
            self.audio_frames += 1
            if self.audio_frames == 1:
                await self.emit({"type": "audio_received"})
        return False

    # Gemini -> client -------------------------------------------------------
    async def caption(self, role: str, piece: Any, final: bool) -> None:
        if not isinstance(piece, str) or not piece:
            if not final:
                return
            piece = ""
        if role == "user":
            self.turn.user += piece
            text = self.turn.user
        else:
            self.turn.assistant += piece
            text = self.turn.assistant
        if text.strip():
            await self.emit(
                {
                    "type": "transcript",
                    "role": role,
                    "text": text.strip()[:4000],
                    "final": final,
                    "snapshot": True,
                    "turn_id": self.turn.id,
                }
            )

    async def tool_calls(self, calls: list[Any]) -> None:
        replies = []
        for call in calls:
            if not isinstance(call, dict):
                continue
            name, call_id = call.get("name"), call.get("id")
            if not isinstance(name, str) or not isinstance(call_id, str):
                continue
            if self.turn.tools >= MAX_TOOLS_PER_TURN:
                replies.append(
                    {
                        "id": call_id,
                        "name": name,
                        "response": {"ok": False, "error_vi": "Đã kiểm tra đủ trong lượt này."},
                    }
                )
                continue
            self.turn.tools += 1
            if name in CHECK_TOOLS:
                await self.emit(
                    {"type": "checking", "label": CHECK_LABEL_VI[name], "turn_id": self.turn.id}
                )
            grounding = Grounding("live", [*self.heard, self.turn.user])
            self.tool_task = asyncio.create_task(
                run_tool(self.socket.app, self.peer, name, call.get("args") or {}, grounding)
            )
            try:
                outcome = await self.tool_task
            except asyncio.CancelledError:
                if asyncio.current_task() and asyncio.current_task().cancelling():  # type: ignore[union-attr]
                    raise
                await self.emit({"type": "check_cancelled", "turn_id": self.turn.id})
                replies.append(
                    {
                        "id": call_id,
                        "name": name,
                        "response": {
                            "ok": False,
                            "error_vi": "Người dùng đã hủy lượt kiểm tra này.",
                        },
                    }
                )
                continue
            finally:
                self.tool_task = None
            if outcome.check is not None:
                self.turn.checks.append(outcome.check)
                await self.emit(
                    {"type": "check_result", "check": outcome.check, "turn_id": self.turn.id}
                )
            if outcome.action is not None:
                self.turn.actions.append(outcome.action)
                await self.emit(
                    {"type": "action", "action": outcome.action, "turn_id": self.turn.id}
                )
            replies.append({"id": call_id, "name": name, "response": outcome.for_model})
        if replies:
            await self.upstream.send(
                json.dumps(
                    {"toolResponse": {"functionResponses": replies}},
                    ensure_ascii=False,
                    default=str,
                )
            )

    async def finish_turn(self) -> None:
        turn = self.turn
        self.turn = Turn()
        if turn.user.strip():
            self.heard = [*self.heard, turn.user.strip()][-12:]
        await self.emit({"type": "audio_end"})
        if not (turn.user.strip() or turn.assistant.strip() or turn.checks or turn.actions):
            await self.emit({"type": "turn_end", "turn_id": turn.id, "clear_captions": True})
            return
        await self.emit({"type": "turn_end", "turn_id": turn.id})
        self.run_id += 1
        await self.emit(
            {
                "type": "turn_saved",
                "turn": {
                    "message": turn.user.strip() or "(Lượt nói)",
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "response": {
                        "run_id": 10_000_000 + self.run_id,
                        "conversation_id": None,
                        "answer": turn.assistant.strip(),
                        "intent": "unknown",
                        "mode": "ai",
                        "provider": "gemini",
                        "model": None,
                        "fallback_reason": None,
                        "tool": None,
                        "facts": {
                            "live_turn_id": turn.id,
                            "voice": True,
                            "live_language": self.language,
                        },
                        "proposal": None,
                        "product_draft": None,
                        "integration_mode": "local_store",
                        "suggestions": [],
                        "checks": turn.checks,
                        "actions": turn.actions,
                    },
                },
            }
        )

    async def speaker(self) -> None:
        while True:
            data = read_json(await self.upstream.recv(), 2_000_000)
            check_packet(data)
            if "goAway" in data:
                raise LiveFailure("unavailable")
            content = data.get("serverContent") or {}
            if content.get("interrupted"):
                await self.emit({"type": "interrupted"})
            transcription = content.get("inputTranscription") or {}
            if transcription:
                await self.caption(
                    "user", transcription.get("text"), transcription.get("finished") is True
                )
            for part in (content.get("modelTurn") or {}).get("parts", []):
                audio = part.get("inlineData") or {}
                encoded = audio.get("data")
                if (
                    not part.get("thought")
                    and isinstance(encoded, str)
                    and len(encoded) <= 512_000
                    and str(audio.get("mimeType", "")).startswith("audio/pcm")
                ):
                    await self.emit({"type": "audio", "data": encoded})
            transcription = content.get("outputTranscription") or {}
            if transcription:
                await self.caption(
                    "assistant", transcription.get("text"), transcription.get("finished") is True
                )
            if content.get("generationComplete"):
                await self.emit({"type": "audio_end"})
            calls = (data.get("toolCall") or {}).get("functionCalls")
            if isinstance(calls, list) and calls:
                await self.tool_calls(calls)
            if content.get("turnComplete") and content.get("interactionStatus") != "IN_PROGRESS":
                await self.finish_turn()

    async def relay(self) -> dict[str, Any] | None:
        await self.emit({"type": "ready", "seconds": SESSION_SECONDS, "turn_protocol": 0})
        microphone = asyncio.create_task(self.microphone())
        tasks = {microphone, asyncio.create_task(self.speaker())}
        try:
            done, _ = await asyncio.wait(
                tasks, timeout=SESSION_SECONDS, return_when=asyncio.FIRST_COMPLETED
            )
            if not done:
                return {
                    "type": "ended",
                    "message": "Phiên SENTINAL Live đã hết 10 phút. Bạn mở lại để nói tiếp nhé.",
                }
            for task in done:
                task.result()  # Re-raise client/provider failures.
            if microphone in done:
                # True: the app asked to finish. False: the app socket already closed.
                return {"type": "finished"} if microphone.result() else None
            return {"type": "ended", "message": "Phiên SENTINAL Live đã đóng."}
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


async def open_upstream(config: AssistantConfig, language: str, voice: str) -> tuple[Any, Any]:
    setup = json.dumps(live_setup(config.live_model, language, voice), ensure_ascii=False)
    last = LiveFailure("unavailable")
    for key in config.keys[:3]:
        transport = connect(
            GEMINI_LIVE_URL,
            additional_headers={"x-goog-api-key": key},
            open_timeout=CONNECT_SECONDS,
            close_timeout=2,
            max_size=2_000_000,
            max_queue=16,
        )
        try:
            async with asyncio.timeout(CONNECT_SECONDS):
                upstream: ClientConnection = await transport.__aenter__()
                try:
                    await upstream.send(setup)
                    ready = read_json(await upstream.recv(), 1_000_000)
                    check_packet(ready)
                    if "setupComplete" not in ready:
                        raise LiveFailure("unavailable")
                except BaseException:
                    await transport.__aexit__(None, None, None)
                    raise
            return transport, upstream
        except (LiveFailure, WebSocketException, OSError, TimeoutError, ClientError) as error:
            last = (
                provider_failure(error)
                if not isinstance(error, ClientError)
                else LiveFailure("unavailable")
            )
            logger.warning("Live setup failed: model=%s reason=%s", config.live_model, last.reason)
            if last.reason == "configuration":
                break
    raise last


async def serve(socket: WebSocket, config: AssistantConfig, peer: str) -> None:
    """Run one accepted socket until finish, timeout or failure. Always closes."""
    try:
        hello = read_json(await asyncio.wait_for(socket.receive_text(), 6), 512)
        language = hello.get("language")
        voice = hello.get("voice")
        if (
            hello.get("type") != "start"
            or language not in LIVE_VOICES
            or voice not in ("male", "female")
        ):
            raise ClientError("Cài đặt giọng hoặc ngôn ngữ Live không hợp lệ.")
        if not config.live_ready:
            raise ClientError(
                "SENTINAL Live chưa được bật trên máy chủ. Bạn vẫn có thể nhắn tin với trợ lý."
            )
        transport, upstream = await open_upstream(config, language, voice)
        try:
            terminal = await LiveSession(socket, upstream, peer, language).relay()
        finally:
            await transport.__aexit__(None, None, None)
        if terminal:
            await socket.send_json(terminal)
    except WebSocketDisconnect:
        return
    except ClientError as error:
        with suppress(Exception):
            await socket.send_json({"type": "error", "message": str(error)})
    except (LiveFailure, ConnectionClosed, WebSocketException, OSError, TimeoutError) as error:
        failure = provider_failure(error)
        logger.warning("Live session ended: reason=%s", failure.reason)
        with suppress(Exception):
            await socket.send_json(failure.event())
    except Exception:
        logger.exception("Live session crashed")
        with suppress(Exception):
            await socket.send_json(LiveFailure("unavailable").event())
    finally:
        with suppress(Exception):
            await socket.close()
