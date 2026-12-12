"""Local PNG/JPEG input for the standalone CLI; never accepts client file paths in HTTP."""

import io
from pathlib import Path

from app.services.context import AnalysisFailure


def read_image_bytes(path: Path) -> tuple[bytes, str]:
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError:
        raise AnalysisFailure("UNSUPPORTED_MODALITY") from None
    try:
        with path.open("rb") as source:
            data = source.read(10 * 1024 * 1024 + 1)
        if not data or len(data) > 10 * 1024 * 1024:
            raise AnalysisFailure("EXTRACTION_FAILED")
        with Image.open(io.BytesIO(data)) as image:
            if (
                image.format not in {"PNG", "JPEG"}
                or image.width * image.height > 20_000_000
                or getattr(image, "n_frames", 1) != 1
            ):
                raise AnalysisFailure("UNSUPPORTED_MODALITY")
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            # Re-encode to remove metadata/extra appended payloads, not visible PII.
            image.load()
            output = io.BytesIO()
            image.convert("RGB").save(output, format="PNG")
            normalized = output.getvalue()
            if len(normalized) > 10 * 1024 * 1024:
                raise AnalysisFailure("EXTRACTION_FAILED")
            return normalized, "image/png"
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        raise AnalysisFailure("EXTRACTION_FAILED") from None
