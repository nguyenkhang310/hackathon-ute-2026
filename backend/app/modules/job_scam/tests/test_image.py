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
