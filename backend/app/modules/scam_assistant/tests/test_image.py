"""Synthetic images + actual shared upload/cleanup, mocked extraction only."""

import asyncio
import io
import json
import tempfile
from dataclasses import replace
from pathlib import Path
from unittest import IsolatedAsyncioTestCase

from pydantic import BaseModel

from app.modules.scam_assistant import AssistantContext, analyze_image
from app.services.preprocessing.files import FileValidationError, prepare_file
from app.services.preprocessing.image import extract_image_text

from .helpers import Provider, extraction

IMAGES = Path(__file__).parents[1] / "fixtures/images"
TEXT = "Ngân hàng yêu cầu gửi mã OTP để xác minh tài khoản."


class Upload:
    def __init__(
        self,
        data: bytes,
        filename: str = "screenshot.png",
        content_type: str = "image/png",
    ):
        self.filename, self.content_type = filename, content_type
        self.stream = io.BytesIO(data)

    async def read(self, size: int = -1) -> bytes:
        return self.stream.read(size)


def upload(name="otp_request.png"):
    return Upload((IMAGES / name).read_bytes())


class ImageTests(IsolatedAsyncioTestCase):
    async def test_real_extraction_mode_preserved_when_no_text_is_readable(self):
        # Unit test of stage metadata only; this provider is still an in-memory double.
        payload = extraction(None, complete=False)
        payload["analysis_mode"] = "REAL"
        provider = Provider(image=payload)
        with tempfile.TemporaryDirectory() as directory:
            async with prepare_file(
                upload("unreadable.png"), "image", temp_dir=Path(directory)
            ) as file:
                result = await analyze_image(
                    file, AssistantContext(provider=provider, analysis_mode="REAL")
                )
                self.assertEqual(result["analysis_mode"], "REAL")
                self.assertFalse(result["coverage_complete"])
                self.assertEqual(len(provider.calls), 1)

    async def test_ordinary_image_does_not_create_hard_warning(self):
        provider = Provider(
            image=extraction(
                "Không gửi mã OTP cho bất kỳ ai. Ngày mai mình họp nhóm lúc 9 giờ nhé."
            )
        )
        with tempfile.TemporaryDirectory() as directory:
            async with prepare_file(
                upload("ordinary.png"), "image", temp_dir=Path(directory)
            ) as file:
                result = await analyze_image(
                    file, AssistantContext(provider=provider, analysis_mode="MOCK")
                )
                self.assertEqual(result["signals"], [])
                self.assertTrue(result["coverage_complete"])
                self.assertEqual(result["analysis_mode"], "MOCK")

    async def test_provider_pydantic_extraction_accepted(self):
        class Extraction(BaseModel):
            text: str
            complete: bool = True
            analysis_mode: str = "MOCK"
            limitations_vi: list[str] = []
            error_code: str | None = None

        provider = Provider(image=Extraction(text=TEXT))
        with tempfile.TemporaryDirectory() as directory:
            async with prepare_file(upload(), "image", temp_dir=Path(directory)) as file:
                result = await extract_image_text(
                    file, AssistantContext(provider=provider, analysis_mode="MOCK")
                )
                self.assertEqual(result["text"], TEXT)
                self.assertTrue(result["complete"])

    async def test_cancellation_propagates_and_upload_still_cleans_up(self):
        class CancelledProvider(Provider):
            async def extract_image_text(self, file, context):
                raise asyncio.CancelledError()

        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(asyncio.CancelledError):
                async with prepare_file(upload(), "image", temp_dir=Path(directory)) as file:
                    path = file.path
                    await extract_image_text(
                        file,
                        AssistantContext(provider=CancelledProvider(), analysis_mode="MOCK"),
                    )
            self.assertFalse(path.exists())

    async def test_validated_image_to_module_calls_extraction_once_then_text_once(self):
        provider = Provider(image=extraction(TEXT))
        global_context = object()
        with tempfile.TemporaryDirectory() as directory:
            async with prepare_file(upload(), "image", temp_dir=Path(directory)) as file:
                self.assertEqual(file.width, 900)
                self.assertEqual(file.height, 320)
                private_path = file.path
                result = await analyze_image(
                    file,
                    AssistantContext(
                        provider=provider,
                        analysis_mode="MOCK",
                        provider_context=global_context,
                    ),
                )
                self.assertTrue(private_path.is_file())
                self.assertTrue(any(s["code"] == "SA_OTP_REQUEST" for s in result["signals"]))
                self.assertEqual(result["analysis_mode"], "MOCK")
                self.assertEqual(len(provider.calls), 2)
                self.assertTrue(all(c["context"] is global_context for c in provider.calls))
            self.assertFalse(private_path.exists())

    async def test_blur_no_text_is_partial_and_never_analyzed_with_fabricated_text(
        self,
    ):
        provider = Provider(image=extraction(None, complete=False))
        with tempfile.TemporaryDirectory() as directory:
            async with prepare_file(
                upload("unreadable.png"), "image", temp_dir=Path(directory)
            ) as file:
                result = await analyze_image(
                    file, AssistantContext(provider=provider, analysis_mode="MOCK")
                )
                self.assertEqual(result["signals"], [])
                self.assertFalse(result["coverage_complete"])
                self.assertEqual(result["analysis_mode"], "MOCK")
                self.assertEqual(len(provider.calls), 1)
                self.assertNotIn(str(file.path), json.dumps(result))

    async def test_partial_ocr_still_keeps_detectable_hard_signal(self):
        provider = Provider(image=extraction(TEXT, complete=False))
        with tempfile.TemporaryDirectory() as directory:
            async with prepare_file(upload(), "image", temp_dir=Path(directory)) as file:
                result = await analyze_image(
                    file, AssistantContext(provider=provider, analysis_mode="MOCK")
                )
                self.assertTrue(any(s["hard"] for s in result["signals"]))
                self.assertFalse(result["coverage_complete"])

    async def test_missing_provider_no_fake_ocr(self):
        with tempfile.TemporaryDirectory() as directory:
            async with prepare_file(upload(), "image", temp_dir=Path(directory)) as file:
                result = await extract_image_text(file, AssistantContext())
                self.assertIsNone(result["text"])
                self.assertFalse(result["complete"])
                self.assertEqual(result["analysis_mode"], "RULES_ONLY")

    async def test_image_size_pixel_type_and_expiry_rechecked_before_provider(self):
        provider = Provider(image=extraction(TEXT))
        with tempfile.TemporaryDirectory() as directory:
            async with prepare_file(upload(), "image", temp_dir=Path(directory)) as file:
                context = AssistantContext(provider=provider, analysis_mode="MOCK")
                for invalid in [
                    replace(file, width=30_000, height=30_000),
                    replace(file, media_type="image/svg+xml"),
                    replace(file, size_bytes=0),
                    replace(file, size_bytes=11 * 1024 * 1024),
                    replace(file, width=None),
                    replace(file, size_bytes=file.size_bytes + 1),
                ]:
                    result = await extract_image_text(invalid, context)
                    self.assertFalse(result["complete"])
                result = await extract_image_text(file, replace(context, image_max_pixels=100))
                self.assertFalse(result["complete"])
            result = await extract_image_text(file, context)
            self.assertEqual(result["error_code"], "EXTRACTION_FAILED")
            self.assertEqual(provider.calls, [])

    async def test_bad_provider_schema_or_mode_is_not_accepted(self):
        bads = [
            None,
            {},
            {"text": "invented"},
            extraction(123),
            {**extraction(TEXT), "complete": "true"},
            {**extraction(TEXT), "analysis_mode": "REAL"},
            {**extraction(TEXT), "error_code": "RAW SECRET"},
            {**extraction(TEXT), "limitations_vi": "oops"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            async with prepare_file(upload(), "image", temp_dir=Path(directory)) as file:
                for bad in bads:
                    provider = Provider(image=bad)
                    result = await extract_image_text(
                        file, AssistantContext(provider=provider, analysis_mode="MOCK")
                    )
                    self.assertEqual(result["error_code"], "INVALID_PROVIDER_OUTPUT")
                    self.assertFalse(result["complete"])

    async def test_ocr_text_limit_and_provider_limitations_are_safe(self):
        payload = extraction(TEXT * 300)
        payload["limitations_vi"] = ["private path /secret/key and OTP 123456"]
        provider = Provider(image=payload)
        with tempfile.TemporaryDirectory() as directory:
            async with prepare_file(upload(), "image", temp_dir=Path(directory)) as file:
                result = await extract_image_text(
                    file, AssistantContext(provider=provider, analysis_mode="MOCK")
                )
                self.assertEqual(len(result["text"]), 10_000)
                self.assertFalse(result["complete"])
                self.assertNotIn("/secret/key", str(result["limitations_vi"]))

    async def test_cleanup_on_provider_exception_or_timeout(self):
        for provider, expected in [
            (
                Provider(error=RuntimeError("private internal detail")),
                "PROVIDER_UNAVAILABLE",
            ),
            (Provider(delay=0.05), "PROVIDER_TIMEOUT"),
        ]:
            with tempfile.TemporaryDirectory() as directory:
                async with prepare_file(upload(), "image", temp_dir=Path(directory)) as file:
                    path = file.path
                    result = await extract_image_text(
                        file,
                        AssistantContext(
                            provider=provider,
                            analysis_mode="MOCK",
                            timeout_seconds=0.001,
                        ),
                    )
                    self.assertEqual(result["error_code"], expected)
                    self.assertNotIn("private internal", str(result))
                self.assertFalse(path.exists())

    async def test_upload_boundary_rejects_spoofed_mime_and_corrupt_file(self):
        for bad in [
            Upload(b"not an image"),
            Upload(
                (IMAGES / "otp_request.png").read_bytes(),
                content_type="application/pdf",
            ),
        ]:
            with tempfile.TemporaryDirectory() as directory:
                with self.assertRaises(FileValidationError):
                    async with prepare_file(bad, "image", temp_dir=Path(directory)):
                        self.fail("Invalid upload admitted")
                self.assertEqual(
                    await asyncio.to_thread(lambda: list(Path(directory).glob("*"))), []
                )
