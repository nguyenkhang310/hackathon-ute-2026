"""Image boundary tests. Network/OCR results here are simulations only."""

import asyncio
import io
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import BaseModel

from app.modules.job_scam.ai import GeminiJobProvider
from app.modules.job_scam.image import read_image_bytes
from app.modules.job_scam.service import JobScamModule, make_context
from app.services.context import AnalysisContext, AnalysisFailure

Image = pytest.importorskip("PIL.Image")
PngImagePlugin = pytest.importorskip("PIL.PngImagePlugin")


def test_image_validation_reencodes_and_removes_metadata(tmp_path: Path) -> None:
    path = tmp_path / "image.bin"  # Decode content; do not trust the extension.
    meta = PngImagePlugin.PngInfo()
    meta.add_text("Comment", "private-metadata-marker")
    Image.new("RGB", (100, 50), "white").save(path, format="PNG", pnginfo=meta)
    data, mime = read_image_bytes(path)
    assert mime == "image/png"
    assert b"private-metadata-marker" not in data
    with Image.open(io.BytesIO(data)) as decoded:
        assert decoded.size == (100, 50)


@pytest.mark.parametrize("payload", [b"not an image", b"", b"x" * (10 * 1024 * 1024 + 1)])
def test_bad_images_fail_before_ai(tmp_path: Path, payload: bytes) -> None:
    path = tmp_path / "fake.png"
    path.write_bytes(payload)
    with pytest.raises(AnalysisFailure):
        read_image_bytes(path)


def test_gif_and_excessive_dimensions_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "fake.png"
    Image.new("RGB", (2, 2)).save(path, format="GIF")
    with pytest.raises(AnalysisFailure, match="UNSUPPORTED_MODALITY"):
        read_image_bytes(path)
    Image.new("1", (5000, 4001)).save(path, format="PNG")
    with pytest.raises(AnalysisFailure, match="UNSUPPORTED_MODALITY"):
        read_image_bytes(path)


def test_ocr_and_semantic_share_three_attempt_budget(tmp_path: Path) -> None:
    path = tmp_path / "job.png"
    Image.new("RGB", (5, 5)).save(path)
    calls: list[str] = []

    async def request(content: object, schema: type[BaseModel], ctx: AnalysisContext) -> object:
        calls.append(schema.__name__)
        if schema.__name__ == "JobImageText":
            return {"text": "Ứng viên phải đóng phí để nhận việc.", "complete": True}
        return {"analysis_complete": True, "signals": []}

    provider = GeminiJobProvider("synthetic-key", "synthetic-model", request=request)
    ctx = make_context(provider, external_ai_allowed=True)
    # The injection below is a simulation, not proof of Gemini/OCR quality.
    ctx.budget.max_calls = 2
    report = asyncio.run(JobScamModule().assess_image(path, ctx))
    assert calls == ["JobImageText", "JobSemanticAnalysis"]
    assert ctx.ai_budget.calls_used == 2
    assert report.risk_level == "SUSPICIOUS"
    assert not report.module_result.coverage_complete
    assert report.module_result.analysis_mode == "MOCK"


@pytest.mark.parametrize(
    "extracted",
    [
        {"text": None, "complete": False},
        {"text": "  ", "complete": True},
    ],
)
def test_unreadable_image_is_not_replaced_with_example_text(
    tmp_path: Path,
    extracted: dict[str, object],
) -> None:
    path = tmp_path / "image.png"
    Image.new("RGB", (5, 5)).save(path)

    async def request(content: object, schema: type[BaseModel], ctx: AnalysisContext) -> object:
        return extracted

    ctx = make_context(
        GeminiJobProvider("synthetic-key", "model", request=request), external_ai_allowed=True
    )
    with pytest.raises(AnalysisFailure, match="EXTRACTION_FAILED"):
        asyncio.run(JobScamModule().assess_image(path, ctx))
    assert ctx.ai_budget.calls_used == 1


def test_partial_ocr_keeps_observed_rules_without_complete_coverage(tmp_path: Path) -> None:
    path = tmp_path / "image.png"
    Image.new("RGB", (5, 5)).save(path)

    async def request(content: object, schema: type[BaseModel], ctx: AnalysisContext) -> object:
        if schema.__name__ == "JobImageText":
            return {"text": "Phải đóng phí để nhận việc.", "complete": False}
        return {"analysis_complete": True, "signals": []}

    ctx = make_context(
        GeminiJobProvider("synthetic-key", "model", request=request), external_ai_allowed=True
    )
    report = asyncio.run(JobScamModule().assess_image(path, ctx))
    assert report.module_result.error_code == "EXTRACTION_FAILED"
    assert report.module_result.signals and not report.module_result.coverage_complete


def test_real_ocr_mode_survives_semantic_failure(tmp_path: Path) -> None:
    path = tmp_path / "image.png"
    Image.new("RGB", (5, 5)).save(path)
    provider = GeminiJobProvider("synthetic-key", "model")
    ctx = make_context(provider, external_ai_allowed=True)

    async def request(
        content: object, schema: type[BaseModel], used_ctx: AnalysisContext
    ) -> object:
        if schema.__name__ == "JobImageText":
            return {"text": "Tuyển nhân viên hỗ trợ.", "complete": True}
        raise AnalysisFailure("PROVIDER_UNAVAILABLE")

    # Patch the network boundary to test mode propagation; still NOT a real SDK smoke.
    with patch.object(provider, "_request", request):
        report = asyncio.run(JobScamModule().assess_image(path, ctx))
    assert report.module_result.analysis_mode == "REAL"
    assert not report.module_result.coverage_complete
    assert report.risk_level == "UNKNOWN"


def test_image_needs_permission_and_readable_text(tmp_path: Path) -> None:
    ctx = make_context()
    with pytest.raises(AnalysisFailure, match="UNSUPPORTED_MODALITY"):
        asyncio.run(JobScamModule().assess_image(tmp_path / "not-opened", ctx))


# ---- TK-J02 regressions (found by probing/fuzzing read_image_bytes, 2026-12-12) ----


def _png_with_bad_chunk_crc() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(buffer, format="PNG")
    data = bytearray(buffer.getvalue())
    idat = data.index(b"IDAT")
    data[idat + 4] ^= 0xFF  # corrupt the first IDAT byte; its CRC no longer matches
    return bytes(data)


def test_png_with_broken_checksum_is_a_controlled_failure(tmp_path: Path) -> None:
    """Pillow raises SyntaxError for broken PNG chunks; it used to escape as a crash."""
    path = tmp_path / "broken.png"
    path.write_bytes(_png_with_bad_chunk_crc())
    with pytest.raises(AnalysisFailure, match="EXTRACTION_FAILED"):
        read_image_bytes(path)


@pytest.mark.parametrize("seed", range(60))
def test_mutated_images_only_raise_analysis_failure(tmp_path: Path, seed: int) -> None:
    import random

    rng = random.Random(seed)
    buffer = io.BytesIO()
    Image.new("RGB", (120, 80), (200, 30, 30)).save(buffer, format=rng.choice(["PNG", "JPEG"]))
    data = bytearray(buffer.getvalue())
    for _ in range(rng.randint(1, 8)):
        position = rng.randrange(len(data))
        data[position] = rng.randrange(256)
    path = tmp_path / "mutated.bin"
    path.write_bytes(bytes(data))
    try:
        read_image_bytes(path)
    except AnalysisFailure:
        pass


def test_large_camera_photo_falls_back_to_jpeg_without_metadata(tmp_path: Path) -> None:
    """A 12 MP photo re-encoded as PNG exceeds 10 MB and used to be rejected."""
    exif = Image.Exif()
    exif[0x010F] = "private-camera-maker"
    path = tmp_path / "photo.jpg"
    Image.effect_noise((4000, 3000), 25).convert("RGB").save(
        path, format="JPEG", quality=80, exif=exif.tobytes()
    )
    data, mime = read_image_bytes(path)
    assert mime == "image/jpeg"
    assert len(data) <= 10 * 1024 * 1024
    assert b"private-camera-maker" not in data
    with Image.open(io.BytesIO(data)) as decoded:
        assert decoded.size == (4000, 3000)
        assert not decoded.getexif()


def test_exif_rotation_is_applied_before_metadata_is_removed(tmp_path: Path) -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # stored landscape, displayed rotated 90 degrees
    path = tmp_path / "rotated.jpg"
    Image.new("RGB", (300, 100), "white").save(path, format="JPEG", exif=exif.tobytes())
    data, mime = read_image_bytes(path)
    assert mime == "image/png"
    with Image.open(io.BytesIO(data)) as decoded:
        assert decoded.size == (100, 300)


def test_payload_appended_after_png_end_is_removed(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    Image.new("RGB", (50, 50), "white").save(buffer, format="PNG")
    path = tmp_path / "payload.png"
    path.write_bytes(buffer.getvalue() + b"<?php echo 'x'; ?>")
    data, _ = read_image_bytes(path)
    assert b"<?php" not in data


def test_animated_png_is_rejected(tmp_path: Path) -> None:
    frames = [Image.new("RGB", (40, 40), colour) for colour in ("red", "blue")]
    path = tmp_path / "animated.png"
    frames[0].save(path, format="PNG", save_all=True, append_images=frames[1:])
    with pytest.raises(AnalysisFailure, match="UNSUPPORTED_MODALITY"):
        read_image_bytes(path)


def test_acceptance_images_decode_and_rotated_photo_comes_out_upright() -> None:
    folder = Path(__file__).resolve().parents[1] / "fixtures" / "acceptance_images"
    files = sorted(folder.iterdir())
    assert len(files) == 6
    for path in files:
        data, mime = read_image_bytes(path)
        with Image.open(io.BytesIO(data)) as decoded:
            assert mime == "image/png"
            width, height = decoded.size
            assert height > width  # phone screenshots are portrait, including the EXIF one
