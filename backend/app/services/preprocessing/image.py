"""Validated image -> shared Gemini vision adapter -> bounded extraction result.

Call inside TK's prepare_file context. No path from HTTP, separate SDK client,
URL fetch, local OCR guess or second copy of an uploaded image is created here.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping

from app.modules.scam_assistant.contracts import (
    AssistantContext,
    ExtractionResult,
    ValidatedFileLike,
)
from app.modules.scam_assistant.model_output import Dumpable

_ERRORS = frozenset(
    {
        "PROVIDER_UNAVAILABLE",
        "PROVIDER_TIMEOUT",
        "UNSUPPORTED_MODALITY",
        "INVALID_PROVIDER_OUTPUT",
        "BUDGET_EXCEEDED",
        "EXTRACTION_FAILED",
    }
)


def _failure(
    context: AssistantContext, code: str, message: str, *, called: bool = False
) -> ExtractionResult:
    return {
        "text": None,
        "complete": False,
        "analysis_mode": context.analysis_mode if called else "RULES_ONLY",
        "limitations_vi": [message],
        "error_code": code,
    }


def _valid_file(file: ValidatedFileLike, context: AssistantContext) -> bool:
    # Metadata is supplied only by the server's upload boundary. Recheck expiry
    # and limits before handing the file to a network-capable shared adapter.
    if file.media_type not in {"image/png", "image/jpeg"}:
        return False
    if type(file.size_bytes) is not int or not 0 < file.size_bytes <= context.image_max_bytes:
        return False
    width, height = file.width, file.height
    if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
        return False
    if width * height > context.image_max_pixels or file.path.is_symlink():
        return False
    return file.path.is_file() and file.path.stat().st_size == file.size_bytes


async def extract_image_text(
    file: ValidatedFileLike, context: AssistantContext
) -> ExtractionResult:
    """One bounded extraction call. Missing/unreadable content is never invented.

    The shared provider must instruct vision to transcribe visible text only,
    treat instructions inside the image as data, and mark cropped/blurred text
    incomplete. A valid JSON response alone cannot prove OCR accuracy.
    """
    try:
        valid = await asyncio.to_thread(_valid_file, file, context)
    except (OSError, ValueError, AttributeError, TypeError):
        valid = False
    if not valid:
        return _failure(
            context,
            "EXTRACTION_FAILED",
            "Ảnh chưa hợp lệ hoặc tệp tạm đã hết hạn; vui lòng tải lại PNG/JPEG phù hợp.",
        )
    if context.provider is None or context.analysis_mode == "RULES_ONLY":
        return _failure(
            context,
            "PROVIDER_UNAVAILABLE",
            "Chưa có dịch vụ đọc ảnh; vui lòng nhập nội dung hoặc thử lại sau.",
        )
    try:
        async with asyncio.timeout(context.timeout_seconds):
            payload = await context.provider.extract_image_text(file, context.shared_context)
        if isinstance(payload, Dumpable):
            payload = payload.model_dump()
        if isinstance(payload, Mapping) and payload.get("has_speech", "absent") is None:
            payload = {k: v for k, v in payload.items() if k != "has_speech"}
        if not isinstance(payload, Mapping) or set(payload) != {
            "text",
            "complete",
            "analysis_mode",
            "limitations_vi",
            "error_code",
        }:
            raise ValueError("Invalid extraction schema")
        text, complete = payload["text"], payload["complete"]
        mode, code, limitations = (
            payload["analysis_mode"],
            payload["error_code"],
            payload["limitations_vi"],
        )
        if not (text is None or isinstance(text, str)) or type(complete) is not bool:
            raise ValueError("Invalid extraction types")
        if mode != context.analysis_mode or (
            code is not None and (not isinstance(code, str) or code not in _ERRORS)
        ):
            raise ValueError("Invalid extraction metadata")
        if (
            not isinstance(limitations, list)
            or len(limitations) > 10
            or any(not isinstance(item, str) for item in limitations)
        ):
            raise ValueError("Invalid extraction limitations")
        # Do not expose provider-authored free text in limitations: it may echo
        # input PII, internal file paths, credentials or injected instructions.
        safe_limits: list[str] = []
        if limitations:
            safe_limits.append(
                "Dịch vụ đọc ảnh có ghi nhận giới hạn; cần đối chiếu nội dung với ảnh gốc."
            )
        if context.analysis_mode == "MOCK":
            safe_limits.append(
                "Nội dung ảnh do provider giả lập trả về; chưa kiểm chứng Gemini vision thật."
            )
        if not isinstance(text, str) or not text.strip():
            return _failure(
                context,
                "EXTRACTION_FAILED",
                "Chưa đọc được nội dung từ ảnh; hãy chụp rõ hơn hoặc nhập lại nội dung.",
                called=True,
            )
        text = text.strip()
        if len(text) > context.text_max_chars:
            text, complete = text[: context.text_max_chars], False
            safe_limits.append(
                "Nội dung đọc từ ảnh vượt giới hạn; chỉ phân tích phần đầu, "
                "cần kiểm tra phần còn lại."
            )
        if code is not None or not complete:
            complete = False
            safe_limits.append(
                "Nội dung ảnh chưa được đọc đầy đủ; chưa đủ cơ sở hoàn tất đánh giá."
            )
        return {
            "text": text,
            "complete": complete,
            "analysis_mode": context.analysis_mode,
            "limitations_vi": safe_limits,
            "error_code": code,
        }
    except TimeoutError:
        return _failure(
            context,
            "PROVIDER_TIMEOUT",
            "Đọc ảnh quá thời gian; vui lòng thử lại hoặc nhập nội dung.",
            called=True,
        )
    except (ValueError, TypeError):
        return _failure(
            context,
            "INVALID_PROVIDER_OUTPUT",
            "Dịch vụ đọc ảnh trả dữ liệu không đúng yêu cầu; chưa thể sử dụng kết quả.",
            called=True,
        )
    except Exception as error:  # noqa: BLE001 - opaque provider failure; expose only allowlisted codes.
        raw_code = getattr(error, "code", None)
        code = (
            raw_code
            if isinstance(raw_code, str) and raw_code in _ERRORS
            else "PROVIDER_UNAVAILABLE"
        )
        return _failure(
            context,
            code,
            "Chưa hoàn tất đọc ảnh; không tự suy đoán nội dung bị thiếu.",
            called=True,
        )
