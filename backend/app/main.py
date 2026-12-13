"""Canonical FastAPI application. Run from backend: uvicorn app.main:app."""

from __future__ import annotations

import asyncio
import os
import re
import time
from collections import OrderedDict, deque
from collections.abc import AsyncIterator, MutableMapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.ai_defense import router as ai_defense_router
from app.api.analysis import router
from app.api.assistant import router as assistant_router
from app.api.phishing import router as phishing_router
from app.modules.ai_defense.http_guard import SecurityHeaders
from app.modules.ai_defense.runtime import AIDefenseRuntime
from app.services.preprocessing.privacy import mask_text

MAX_BODY_BYTES = 10 * 1024 * 1024 + 128 * 1024
MAX_BODY = MAX_BODY_BYTES
ORIGINS = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
}


class RequestGuards:
    """Bound incoming bytes, including chunked bodies, before multipart parsing.

    Rate limiting is per process and uses the socket peer, never a client-supplied
    forwarded header. Deployments with a proxy need a separately reviewed policy.
    """

    def __init__(self, app: Any, *, limit: int = 20, origins: set[str] | None = None) -> None:
        self.app = app
        self.limit = limit
        self.origins = ORIGINS if origins is None else origins
        self.peers: OrderedDict[str, deque[float]] = OrderedDict()
        self.upload_slots = asyncio.Semaphore(4)

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            origin = dict(scope.get("headers", [])).get(b"origin", b"").decode("latin1")
            if origin and origin not in self.origins:
                response = JSONResponse(
                    {
                        "error": {
                            "code": "ORIGIN_DENIED",
                            "message_vi": "Nguồn truy cập chưa được cho phép.",
                        }
                    },
                    status_code=403,
                )
                await response(scope, receive, send)
                return
            original_send = send

            async def safe_send(message: Any) -> None:
                if message["type"] == "http.response.start":
                    message["headers"] = [
                        *message.get("headers", []),
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                    ]
                await original_send(message)

            send = safe_send
        ai_defense_write = scope["type"] == "http" and (
            scope.get("method") == "POST" and scope["path"].startswith("/api/v1/ai-defense/")
        )
        if scope["type"] != "http" or (
            scope["path"].rstrip("/") not in {"/api/v1/analyze", "/api/v1/phishing/graph"}
            and not ai_defense_write
        ):
            await self.app(scope, receive, send)
            return
        try:
            async with asyncio.timeout(0.05):
                await self.upload_slots.acquire()
        except TimeoutError:
            response = JSONResponse(
                {
                    "error": {
                        "code": "ANALYSIS_BUSY",
                        "message_vi": "Hệ thống đang bận, thử lại sau.",
                    }
                },
                status_code=503,
                headers={"Retry-After": "1"},
            )
            await response(scope, receive, send)
            return
        try:
            await self._bounded(scope, receive, send)
        finally:
            self.upload_slots.release()

    async def _bounded(self, scope: dict[str, Any], receive: Any, send: Any) -> None:

        async def reject(status: int, code: str, message: str) -> None:
            headers = {"Retry-After": "60"} if status == 429 else None
            response = JSONResponse(
                {"error": {"code": code, "message_vi": message}},
                status_code=status,
                headers=headers,
            )
            await response(scope, receive, send)

        now = time.monotonic()
        peer = (scope.get("client") or ("unknown",))[0]
        if scope["path"].startswith("/api/v1/ai-defense/"):
            # Own budget: AI Defense decisions must not eat the analysis allowance.
            peer = f"{peer}|ai-defense"
        for key in list(self.peers):
            if not self.peers[key] or self.peers[key][-1] <= now - 60:
                del self.peers[key]
        history = self.peers.setdefault(peer, deque())
        self.peers.move_to_end(peer)
        while history and history[0] <= now - 60:
            history.popleft()
        if len(history) >= self.limit:
            await reject(429, "RATE_LIMITED", "Đã vượt giới hạn yêu cầu, hãy thử lại sau.")
            return
        history.append(now)
        if len(self.peers) > 1024:
            self.peers.popitem(last=False)
        headers = dict(scope.get("headers", []))
        small_body = scope["path"].startswith(("/api/v1/phishing/", "/api/v1/ai-defense/"))
        body_limit = 32 * 1024 if small_body else MAX_BODY_BYTES
        try:
            declared = int(headers.get(b"content-length", b"0"))
            if declared < 0:
                raise ValueError
        except ValueError:
            await reject(400, "INVALID_INPUT", "Độ dài yêu cầu không hợp lệ.")
            return
        if declared > body_limit:
            await reject(413, "BODY_TOO_LARGE", "Yêu cầu vượt giới hạn dung lượng.")
            return
        body = bytearray()
        size = 0
        try:
            async with asyncio.timeout(30):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    size += len(message.get("body", b""))
                    if size > body_limit:
                        await reject(413, "BODY_TOO_LARGE", "Yêu cầu vượt giới hạn dung lượng.")
                        return
                    body.extend(message.get("body", b""))
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            await reject(408, "REQUEST_TIMEOUT", "Gửi yêu cầu quá thời gian.")
            return

        replayed = False

        async def replay() -> dict[str, Any]:
            nonlocal replayed
            if replayed:
                return cast(dict[str, Any], await receive())
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


def create_app(
    *,
    provider: Any = None,
    from_env: bool = False,
    load_environment: bool | None = None,
    settings: MutableMapping[str, str] | None = None,
    rate_limit: int = 20,
) -> FastAPI:
    if load_environment is None:
        load_environment = from_env
    if load_environment:
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False, interpolate=False)
    config = (os.environ if load_environment else {}) if settings is None else settings
    origins = set(ORIGINS)
    extension_id = config.get("CHROME_EXTENSION_ID", "").strip()
    if extension_id:
        if not re.fullmatch("[a-p]{32}", extension_id):
            raise ValueError("CHROME_EXTENSION_ID must be a 32-character Chrome ID")
        origins.add(f"chrome-extension://{extension_id}")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        runtime = None
        owned_provider = None
        from app.services.preprocessing.files import cleanup_stale_files

        cleanup_stale_files()
        if application.state.database_configured:
            try:
                from app.core.database import create_database_runtime
                from app.database.repository import SQLAlchemyAnalysisRepository

                runtime = create_database_runtime(config.get("DATABASE_URL", ""))
                application.state.repository = SQLAlchemyAnalysisRepository(
                    session_factory=runtime.session_factory,
                )
            except Exception:
                application.state.repository = None
        if provider is None and config.get("AI_PROVIDER", "rules_only").lower() == "gemini":
            from app.services.ai_provider.provider import GeminiProvider

            owned_provider = GeminiProvider(
                api_key=config.get("GEMINI_API_KEYS") or config.get("GEMINI_API_KEY"),
                model=config.get("GEMINI_MODEL"),
                privacy_filter=mask_text,
            )
            application.state.provider = owned_provider
        try:
            yield
        finally:
            if owned_provider is not None:
                await owned_provider.aclose()
            if runtime is not None:
                await runtime.close()

    application = FastAPI(
        title="ShipCODE SENTINAL",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    application.state.provider = provider
    application.state.repository = None
    application.state.database_configured = bool(config.get("DATABASE_URL"))
    application.state.threat_configured = bool(
        config.get("SAFE_BROWSING_API_KEY") or config.get("PHISHING_THREAT_DB_PATH")
    )
    application.state.external_ai_allowed = (
        provider is not None or config.get("AI_PROVIDER", "").lower() == "gemini"
    )
    application.state.allow_external_media = (
        config.get("ALLOW_EXTERNAL_MEDIA", "true" if provider is not None else "false").lower()
        == "true"
        and application.state.external_ai_allowed
    )
    # SENTINAL assistant: server-only Gemini config for chat tools and Live relay.
    from app.services.assistant.config import AssistantConfig

    application.state.assistant = AssistantConfig.from_settings(config)
    application.state.analysis_slots = asyncio.Semaphore(4)
    application.state.voice_slots = asyncio.Semaphore(1)
    # AI Defense (TK): in-memory gateway events/proposals for this process only.
    application.state.ai_defense = AIDefenseRuntime()
    application.add_middleware(RequestGuards, limit=rate_limit, origins=origins)
    application.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(origins),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    # AI Defense (TK): outermost, so every answer (errors, 429, CORS) carries the headers.
    application.add_middleware(SecurityHeaders)

    @application.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        detail = (
            exc.detail
            if isinstance(exc.detail, dict)
            else {
                "code": "HTTP_ERROR",
                "message_vi": "Yêu cầu chưa được xử lý.",
            }
        )
        return JSONResponse({"error": detail}, status_code=exc.status_code)

    @application.exception_handler(RequestValidationError)
    async def validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            {"error": {"code": "INVALID_INPUT", "message_vi": "Dữ liệu đầu vào không hợp lệ."}},
            status_code=422,
        )

    @application.exception_handler(Exception)
    async def unexpected_error(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse(
            {
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message_vi": "Tạm thời chưa xử lý được yêu cầu.",
                }
            },
            status_code=500,
        )

    application.include_router(router)
    application.include_router(phishing_router)
    application.include_router(ai_defense_router)
    application.include_router(assistant_router)
    return application


app = create_app(from_env=True)
