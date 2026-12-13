"""Text chat: Gemini with a fixed tool list, or a direct check when Gemini is unavailable."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import extract_entities_bounded

from .config import AssistantConfig
from .prompts import CHAT_INSTRUCTION
from .tools import Grounding, ToolResult, declarations, run_tool, summary_text

MAX_TOOL_ROUNDS = 3
MAX_CALLS = 3
_ABSOLUTE = (
    (
        re.compile(r"(?i)chắc chắn (là )?an toàn|an toàn tuyệt đối|an toàn 100 ?%|100 ?% an toàn"),
        "chưa thấy dấu hiệu nguy hiểm rõ ràng",
    ),
    (re.compile(r"(?i)chắc chắn (là )?(lừa đảo|giả mạo|giả)"), "rất có thể là lừa đảo"),
)
_REASSURING = re.compile(r"(?i)yên tâm|không (có )?(gì )?đáng lo|không phải lừa đảo|an toàn")


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    messages: list[ChatTurn] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def last_is_user(self) -> Self:
        if self.messages[-1].role != "user" or not self.messages[-1].text.strip():
            raise ValueError("last message must come from the user")
        if sum(len(turn.text) for turn in self.messages) > 24_000:
            raise ValueError("conversation too long")
        return self


def tidy(text: str) -> str:
    text = re.sub(r"\*\*|__|^#+\s*", "", text, flags=re.M)
    text = re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.M)
    for pattern, replacement in _ABSOLUTE:
        text = pattern.sub(replacement, text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text if len(text) <= 1500 else text[:1497].rstrip() + "…"


def suggestions(checks: list[dict[str, Any]]) -> list[str]:
    risks = {c["result"]["risk_level"] for c in checks if c.get("result")}
    if risks & {"DANGEROUS", "SUSPICIOUS"}:
        return [
            "Tôi lỡ làm theo rồi thì sao?",
            "Báo cáo lừa đảo ở đâu?",
            "Lần sau nhận biết thế nào?",
        ]
    return [
        "Các chiêu lừa đảo hay gặp",
        "Kiểm tra một đường link",
        "Con tôi nhắn mượn tiền, giọng hơi lạ",
    ]


def _reply(
    answer: str, results: list[ToolResult], mode: Literal["ai", "fallback"]
) -> dict[str, Any]:
    checks = [r.check for r in results if r.check is not None]
    actions = [r.action for r in results if r.action is not None]
    done = [c for c in checks if c.get("result")]
    worst = next(
        (c["result"] for c in done if c["result"]["risk_level"] == "DANGEROUS"),
        None,
    )
    if worst is not None and _REASSURING.search(answer) and "chưa thấy" not in answer.casefold():
        # Conversation text must never soften a detector's high-risk verdict.
        answer = summary_text(worst)
    return {
        "answer": answer,
        "checks": checks,
        "actions": list({a["kind"]: a for a in actions}.values())[:2],
        "suggestions": suggestions(checks),
        "mode": mode,
    }


async def fallback_reply(
    app: Any, peer: str, request: ChatRequest, note: str = ""
) -> dict[str, Any]:
    """Without Gemini: run the shared checker on substantive content, otherwise ask for it."""
    latest = request.messages[-1].text.strip()
    grounding = Grounding("chat", [latest])
    entities, _ = extract_entities_bounded(latest)
    results: list[ToolResult] = []
    if entities.urls and len(latest.split()) <= 3:
        results.append(
            await run_tool(app, peer, "check_link", {"url": str(entities.urls[0])}, grounding)
        )
    elif entities.urls or len(latest.split()) >= 8:
        results.append(await run_tool(app, peer, "check_message", {"text": latest}, grounding))
    check = results[0].check if results else None
    if check and check.get("result"):
        answer = summary_text(check["result"])
    elif check:
        answer = check["error_vi"]
    else:
        answer = (
            "Bạn gửi giúp mình nội dung cần kiểm tra nhé: dán tin nhắn hoặc đường link vào đây, "
            "hoặc bấm nút + để gửi ảnh, mã QR, bản ghi âm."
        )
    if note:
        answer = f"{note}\n\n{answer}"
    return _reply(answer, results, "fallback")


def _client(config: AssistantConfig, attempt: int) -> Any:
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=config.keys[attempt % len(config.keys)],
        http_options=types.HttpOptions(
            timeout=30_000, retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )


async def gemini_reply(
    app: Any, peer: str, config: AssistantConfig, request: ChatRequest
) -> dict[str, Any]:
    from google.genai import types

    grounding = Grounding("chat", [t.text for t in request.messages if t.role == "user"])
    contents: list[Any] = [
        types.Content(
            role="user" if turn.role == "user" else "model",
            parts=[types.Part(text=mask_text(turn.text))],
        )
        for turn in request.messages
    ]
    tools = [types.Tool(function_declarations=declarations(live=False))]
    results: list[ToolResult] = []
    client = _client(config, 0)
    for round_index in range(MAX_TOOL_ROUNDS + 1):
        final_round = round_index == MAX_TOOL_ROUNDS or len(results) >= MAX_CALLS
        settings = types.GenerateContentConfig(
            system_instruction=CHAT_INSTRUCTION,
            tools=tools,
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(
                    mode="NONE" if final_round else "AUTO"
                )
            ),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.3,
            max_output_tokens=900,
            # Short replies need little reasoning; keeps chat latency near a second.
            thinking_config=types.ThinkingConfig(thinking_level="low")
            if config.chat_model.startswith("gemini-3")
            else None,
        )
        async with asyncio.timeout(32):
            response = await client.aio.models.generate_content(
                model=config.chat_model, contents=contents, config=settings
            )
        calls = [] if final_round else list(response.function_calls or [])
        if not calls:
            text = tidy(response.text or "")
            if not text:
                raise RuntimeError("empty model answer")
            return _reply(text, results, "ai")
        contents.append(response.candidates[0].content)
        parts = []
        for call in calls[: MAX_CALLS - len(results)]:
            outcome = await run_tool(app, peer, call.name or "", call.args or {}, grounding)
            results.append(outcome)
            parts.append(
                types.Part(
                    function_response=types.FunctionResponse(
                        id=call.id, name=call.name, response=outcome.for_model
                    )
                )
            )
        contents.append(types.Content(role="user", parts=parts))
    raise RuntimeError("tool loop did not finish")


async def reply(
    app: Any, peer: str, config: AssistantConfig, request: ChatRequest
) -> dict[str, Any]:
    if not config.chat_ready:
        return await fallback_reply(app, peer, request)
    try:
        return await gemini_reply(app, peer, config, request)
    except Exception:
        # Provider down, quota or malformed output: never fake an answer, check directly.
        return await fallback_reply(
            app, peer, request, note="Trợ lý trò chuyện đang bận, mình dùng bộ kiểm tra trực tiếp."
        )
