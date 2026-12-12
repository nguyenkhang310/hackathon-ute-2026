"""Single local HTTP entrypoint. Run from backend: uv run uvicorn app.main:app."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

from dotenv import dotenv_values
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.schemas.http import AnalysisRequest, AnalysisResponse
from app.services.ai_provider.provider import GeminiProvider
from app.services.analysis import analyze_request
from app.services.context import AnalysisContext
from app.services.preprocessing.files import FileValidationError, UploadLike, cleanup_stale_files
from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import extract_entities

ORIGINS = {"http://127.0.0.1:5173", "http://localhost:5173"}
MAX_BODY = 11 * 1024 * 1024
# Server-selected deterministic rules; semantic model cannot set this policy.
REVIEWED_RULES = frozenset({"SA_OTP_REQUEST", "SA_PASSWORD_REQUEST", "SA_ADVANCE_FEE_REWARD"})


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "error": {"code": code, "message_vi": message},
            "request_id": str(uuid4()),
        },
        headers={"Cache-Control": "no-store"},
    )


class LocalBoundary:
    """Bound request bodies before multipart parsing; local origins only, no payload logs."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        origin = headers.get(b"origin", b"").decode("latin1")
        if origin and origin not in ORIGINS:
            await error_response(403, "ORIGIN_DENIED", "Nguồn truy cập chưa được cho phép.")(
                scope, receive, send
            )
            return
        if scope["method"] == "POST":
            chunks, total = [], 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                total += len(chunk)
                if total > MAX_BODY:
                    await error_response(
                        413, "BODY_TOO_LARGE", "Yêu cầu vượt giới hạn kích thước."
                    )(scope, receive, send)
                    return
                chunks.append(chunk)
                if not message.get("more_body", False):
                    break
            body = b"".join(chunks)
            sent = False
            original_receive = receive

            async def bounded_receive() -> Any:
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return await original_receive()

            receive = bounded_receive

        async def safe_send(message: Any) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [
                    *message.get("headers", []),
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                ]
            await send(message)

        await self.app(scope, receive, safe_send)


def configured_provider() -> GeminiProvider | None:
    # Only backend reads the root private environment. No interpolation.
    values = {
        **dotenv_values(Path(__file__).resolve().parents[2] / ".env", interpolate=False),
        **os.environ,
    }
    if values.get("AI_PROVIDER") != "gemini" or not values.get("GEMINI_API_KEY"):
        return None
    return GeminiProvider(
        api_key=values["GEMINI_API_KEY"],
        model=values.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        privacy_filter=mask_text,
    )


def create_app(*, provider: Any = None, from_env: bool = False) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.provider = configured_provider() if from_env else provider
        cleanup_stale_files()
        try:
            yield
        finally:
            close = getattr(app.state.provider, "aclose", None)
            if callable(close):
                await close()
            app.state.provider = None

    app = FastAPI(title="ShipCODE SENTINAL", lifespan=lifespan)
    app.state.provider = provider
    app.add_middleware(LocalBoundary)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )
    slots = asyncio.Semaphore(2)
    recent: deque[float] = deque()

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException) -> JSONResponse:
        return error_response(
            error.status_code, "REQUEST_REJECTED", "Yêu cầu chưa được hỗ trợ hoặc chưa hợp lệ."
        )

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, error: Exception) -> JSONResponse:
        return error_response(500, "INTERNAL_ERROR", "Chưa hoàn tất xử lý. Vui lòng thử lại.")

    @app.get("/api/v1/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "ShipCODE SENTINAL"}

    @app.post("/api/v1/analyze", response_model=AnalysisResponse)
    async def analyze(request: Request) -> AnalysisResponse | JSONResponse:
        now = time.monotonic()
        while recent and now - recent[0] >= 60:
            recent.popleft()
        if len(recent) >= 20 or slots.locked():
            return error_response(429, "RATE_LIMITED", "Vui lòng chờ một chút rồi thử lại.")
        recent.append(now)
        async with slots:
            upload: UploadFile | None = None
            form = None
            try:
                content_type = request.headers.get("content-type", "").split(";")[0].strip()
                if content_type == "application/json":
                    data = AnalysisRequest.model_validate(await request.json())
                    if data.input_type not in {"text", "url", "job", "video"}:
                        raise HTTPException(422)
                elif content_type == "multipart/form-data":
                    form = await request.form(max_files=1, max_fields=6, max_part_size=40_000)
                    items = list(form.multi_items())
                    if len({key for key, _ in items}) != len(items):
                        raise HTTPException(422)
                    file_part = form.get("file")
                    if not isinstance(file_part, UploadFile):
                        raise HTTPException(422)
                    upload = file_part
                    data = AnalysisRequest.model_validate({k: v for k, v in items if k != "file"})
                    if data.input_type not in {"image", "qr", "audio", "video"}:
                        raise HTTPException(422)
                else:
                    raise HTTPException(415)
                # Job Scam route added by TK (12/12, user request): job text, or an image
                # explicitly sent from the Job tab. Other modules stay unbound.
                job_route = (
                    data.input_type == "job" and data.module_hint in {None, "job_scam"}
                ) or (data.input_type == "image" and data.module_hint == "job_scam")
                voice_route = data.input_type == "audio" and data.module_hint in {
                    None,
                    "voice_scam",
                }
                if (
                    not job_route
                    and not voice_route
                    and (
                        data.input_type not in {"text", "image"}
                        or data.module_hint not in {None, "scam_assistant"}
                    )
                ):
                    return error_response(
                        415,
                        "UNSUPPORTED_MODALITY",
                        "Hiện hỗ trợ tin nhắn, tin tuyển dụng, ảnh PNG/JPEG và audio WAV/MP3; "
                        "module khác chưa được nối.",
                    )
                context = AnalysisContext(
                    mask_text=mask_text,
                    extract_entities=extract_entities,
                    provider=app.state.provider,
                    analysis_mode="REAL" if app.state.provider is not None else "RULES_ONLY",
                    external_ai_allowed=app.state.provider is not None
                    and (not voice_route or data.audio_processing == "external_ai"),
                    reviewed_hard_rules=REVIEWED_RULES,
                )
                async with asyncio.timeout(60):
                    # Starlette UploadFile implements read/filename/content_type;
                    # its read-only content_type property needs this protocol cast.
                    return await analyze_request(data, context, cast(UploadLike | None, upload))
            except (ValidationError, ValueError, json.JSONDecodeError):
                return error_response(
                    422, "INVALID_INPUT", "Nội dung chưa hợp lệ; tối đa 10.000 ký tự."
                )
            except FileValidationError as error:
                return error_response(error.http_status, error.code, error.message_vi)
            except TimeoutError:
                return error_response(
                    504, "ANALYSIS_TIMEOUT", "Phân tích quá thời gian. Vui lòng thử lại."
                )
            finally:
                if form is not None:
                    await form.close()

    return app


app = create_app(from_env=True)
