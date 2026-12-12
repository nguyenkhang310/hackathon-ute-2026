"""Small opt-in investigations. Stateless, no public history or risk overrides."""

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.phishing.investigations import request_graph
from app.modules.phishing.redirects import inspect_redirects

router = APIRouter(prefix="/api/v1/phishing")
URLText = Annotated[str, StringConstraints(min_length=1, max_length=2048)]


class GraphRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    urls: list[URLText] = Field(min_length=1, max_length=10, repr=False)


class RedirectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: URLText = Field(repr=False)
    consent: bool


@router.post("/graph")
async def graph(payload: GraphRequest) -> dict[str, Any]:
    return request_graph(payload.urls)


@router.post("/redirects")
async def redirects(payload: RedirectRequest, request: Request) -> dict[str, Any]:
    slot = request.app.state.redirect_slots
    try:
        async with asyncio.timeout(0.05):
            await slot.acquire()
    except TimeoutError:
        raise HTTPException(
            503,
            detail={
                "code": "ANALYSIS_BUSY",
                "message_vi": "Worker đang bận; hãy thử lại sau.",
            },
        ) from None
    try:
        return await inspect_redirects(
            payload.url,
            enabled=payload.consent and request.app.state.redirect_enabled,
        )
    finally:
        slot.release()
