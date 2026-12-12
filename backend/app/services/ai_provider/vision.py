"""Validated, consented image boundary for the shared Gemini transport."""

import io
import os
import re
import stat

from PIL import Image, ImageOps
from pydantic import Field

from app.schemas.analysis import ContractModel
from app.services.context import AnalysisFailure
from app.services.preprocessing.files import ValidatedFile


class ImageObservation(ContractModel):
    text: str | None = Field(max_length=10_000)
    complete: bool


def image_bytes(file: object, context: object) -> bytes:
    """Accept only this request's live handle; strip metadata without a second file.

    Pixels themselves can contain PII. The UI must disclose external processing
    and ask users to redact their image; metadata stripping cannot redact pixels.
    """
    if not isinstance(file, ValidatedFile):
        raise AnalysisFailure("EXTRACTION_FAILED")
    active: object = getattr(context, "validated_file", None)
    if (
        active is not file
        or file.input_type != "image"
        or file.media_type not in {"image/png", "image/jpeg"}
        or not 0 < file.size_bytes <= 10 * 1024 * 1024
    ):
        raise AnalysisFailure("EXTRACTION_FAILED")
    try:
        if (
            type(file.size_bytes) is not int
            or not re.fullmatch(r"[0-9a-f]{32}", file.file_id)
            or not file.path.is_absolute()
            or file.path.name
            != file.file_id + {"image/png": ".png", "image/jpeg": ".jpg"}[file.media_type]
        ):
            raise ValueError("Invalid file metadata")
        before = file.path.lstat()
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size != file.size_bytes
            or getattr(before, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError("Expired handle")
        descriptor = os.open(
            file.path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        )
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_size != file.size_bytes
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or (before.st_dev, before.st_ino) != (info.st_dev, info.st_ino)
            ):
                raise ValueError("Expired handle")
            with Image.open(stream) as image:
                if (
                    image.size != (file.width, file.height)
                    or image.width * image.height > 20_000_000
                    or getattr(image, "n_frames", 1) != 1
                ):
                    raise ValueError("Invalid dimensions")
                image.load()
                clean = ImageOps.exif_transpose(image).convert("RGB")
                clean.info.clear()
                output = io.BytesIO()
                # Explicit empty metadata, preserve pixels rather than resize text.
                clean.save(output, format="PNG")
                if output.tell() > 14 * 1024 * 1024:
                    raise ValueError("Reencoded image exceeds request limit")
                return output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise AnalysisFailure("EXTRACTION_FAILED") from None
