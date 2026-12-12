"""Long's case lifecycle binding for TK-01. This does not enable any media route."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from app.services.context import AnalysisContext, AnalysisFailure
from app.services.preprocessing.files import FileLimits, UploadLike, ValidatedFile, prepare_file


@asynccontextmanager
async def validated_media(
    upload: UploadLike,
    input_type: Literal["image", "qr", "audio"],
    context: AnalysisContext,
    limits: FileLimits,
    *,
    temp_dir: Path | None = None,
) -> AsyncIterator[ValidatedFile]:
    """Validate first, bind this case's handle, clear it BEFORE TK's file cleanup.

    OCR/ASR/QR work must be awaited inside this scope. Detached tasks retaining a
    file/path are forbidden; timeouts must await their cancellation before exit.
    """
    if context.validated_file is not None:
        raise AnalysisFailure("MODULE_FAILED")
    async with prepare_file(upload, input_type, limits, temp_dir=temp_dir) as file:
        context.validated_file = file
        try:
            yield file
        finally:
            context.validated_file = None
