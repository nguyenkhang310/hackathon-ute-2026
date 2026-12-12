"""Local PNG/JPEG input for the standalone CLI; never accepts client file paths in HTTP."""

import io
import struct
from pathlib import Path

from app.services.context import AnalysisFailure

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 20_000_000


def read_image_bytes(path: Path) -> tuple[bytes, str]:
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
    except ImportError:
        raise AnalysisFailure("UNSUPPORTED_MODALITY") from None
    try:
        with path.open("rb") as source:
            data = source.read(MAX_BYTES + 1)
        if not data or len(data) > MAX_BYTES:
            raise AnalysisFailure("EXTRACTION_FAILED")
        with Image.open(io.BytesIO(data)) as image:
            if (
                image.format not in {"PNG", "JPEG"}
                or image.width * image.height > MAX_PIXELS
                or getattr(image, "n_frames", 1) != 1
            ):
                raise AnalysisFailure("UNSUPPORTED_MODALITY")
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            # Apply the EXIF rotation before metadata is dropped, so OCR sees upright text.
            upright = ImageOps.exif_transpose(image).convert("RGB")
        # Re-encode to remove metadata/extra appended payloads, not visible PII.
        output = io.BytesIO()
        upright.save(output, format="PNG")
        if output.tell() <= MAX_BYTES:
            return output.getvalue(), "image/png"
        # Large camera photos do not fit as PNG; JPEG keeps them readable without metadata.
        output = io.BytesIO()
        upright.save(output, format="JPEG", quality=90)
        if output.tell() <= MAX_BYTES:
            return output.getvalue(), "image/jpeg"
        raise AnalysisFailure("EXTRACTION_FAILED")
    except (
        OSError,
        ValueError,
        SyntaxError,  # Pillow reports broken PNG chunks/checksums as SyntaxError.
        EOFError,
        IndexError,
        struct.error,
        UnidentifiedImageError,
        Image.DecompressionBombError,
    ):
        raise AnalysisFailure("EXTRACTION_FAILED") from None
