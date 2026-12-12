"""Local QR extraction from a case-bound upload; never opens a decoded URL.

Only bounded image bytes reach the worker. Cancellation may leave native decoding
finishing in its thread, but it never retains a private path or upload handle.
The caller owns ``validated_media`` scope and the upload's cleanup.
"""

from __future__ import annotations

import asyncio
import io
import stat
import unicodedata
import warnings

from app.schemas.analysis import ErrorCode, ExtractionResult
from app.services.context import AnalysisContext, AnalysisFailure
from app.services.preprocessing.files import FileLimits, ValidatedFile

_LIMITS = FileLimits()
_MAX_TEXT_CHARS = 10_000
_MAX_DECODE_SECONDS = 10.0


def _incomplete(message: str, code: ErrorCode = "QR_UNREADABLE") -> ExtractionResult:
    return ExtractionResult(
        text=None,
        complete=False,
        analysis_mode="RULES_ONLY",
        limitations_vi=[message],
        error_code=code,
    )


def _decode_bytes(data: bytes, media_type: str) -> ExtractionResult:
    """Decode RAM only; optional dependencies do not enable any network access."""
    try:
        import zxingcpp
        from PIL import Image
    except ImportError:
        return _incomplete("Chưa cài thư viện QR local; không thể đọc mã QR.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                expected = {"image/png": "PNG", "image/jpeg": "JPEG"}[media_type]
                width, height = image.size
                if (
                    image.format != expected
                    or width <= 0
                    or height <= 0
                    or width * height > _LIMITS.max_image_pixels
                    or getattr(image, "n_frames", 1) != 1
                ):
                    return _incomplete("Ảnh QR không hợp lệ hoặc vượt giới hạn kích thước.")
                # Pixel bound is checked before decoding compressed image data.
                with image.convert("L") as grayscale:
                    codes = zxingcpp.read_barcodes(
                        grayscale,
                        formats=zxingcpp.BarcodeFormats(zxingcpp.BarcodeFormat.QRCode),
                        text_mode=zxingcpp.TextMode.Plain,
                    )
        if not codes:
            return _incomplete("Không đọc được mã QR; hãy chụp rõ toàn bộ mã.")
        payloads: set[str] = set()
        for code in codes:
            text = code.text
            if (
                code.error is not None
                or code.content_type != zxingcpp.ContentType.Text
                or not isinstance(text, str)
                or not text.strip()
                or len(text) > _MAX_TEXT_CHARS
                or any(
                    unicodedata.category(char).startswith("C") and char not in "\n\r\t"
                    for char in text
                )
            ):
                return _incomplete("QR chứa dữ liệu rỗng, nhị phân hoặc văn bản không hỗ trợ.")
            payloads.add(text)
        if len(payloads) != 1:
            return _incomplete("Ảnh có nhiều mã QR khác nội dung; hãy gửi từng mã riêng.")
        return ExtractionResult(
            text=payloads.pop(),
            complete=True,
            analysis_mode="RULES_ONLY",
            limitations_vi=[
                "Chỉ giải mã QR tại chỗ; chưa truy cập hay xác minh đích URL hoặc nội dung."
            ],
        )
    except Exception:
        # Decoder exceptions may contain content or paths; never propagate them.
        return _incomplete("Ảnh QR bị hỏng hoặc không thể giải mã.")


async def decode_qr(file: ValidatedFile, context: AnalysisContext) -> ExtractionResult:
    """Read one active validated image and return private URL/plain text to routing.

    Requires the exact object bound by the server, not an equal copy carrying a
    user-controlled path. No external-AI consent is needed for this local step.
    Raw ``result.text`` must stay internal until downstream masking is applied.
    """
    if not isinstance(file, ValidatedFile) or context.get_validated_file(file.file_id) is not file:
        raise AnalysisFailure("EXTRACTION_FAILED")
    if file.input_type not in {"qr", "image"} or file.media_type not in {
        "image/png",
        "image/jpeg",
    }:
        return _incomplete("QR chỉ nhận ảnh PNG hoặc JPEG đã được kiểm tra.")
    if not 0 < file.size_bytes <= _LIMITS.max_bytes:
        return _incomplete("Ảnh QR rỗng hoặc vượt giới hạn dung lượng.")
    remaining = context.budget.seconds_remaining()
    if remaining <= 0:
        return _incomplete("Đã hết thời gian giải mã QR.", "MODULE_TIMEOUT")
    try:
        # Read while lifecycle is active. The worker never sees the private path.
        if not stat.S_ISREG(file.path.lstat().st_mode):
            return _incomplete("Ảnh QR không còn khả dụng trong lượt phân tích.")
        with file.path.open("rb") as stream:
            data = stream.read(_LIMITS.max_bytes + 1)
        if len(data) != file.size_bytes or len(data) > _LIMITS.max_bytes:
            return _incomplete("Ảnh QR đã thay đổi hoặc vượt giới hạn dung lượng.")
    except OSError:
        return _incomplete("Ảnh QR không còn khả dụng trong lượt phân tích.")
    try:
        timeout = min(_MAX_DECODE_SECONDS, context.budget.seconds_remaining())
        async with asyncio.timeout(timeout):
            return await asyncio.to_thread(_decode_bytes, data, file.media_type)
    except TimeoutError:
        return _incomplete("Đã hết thời gian giải mã QR.", "MODULE_TIMEOUT")
