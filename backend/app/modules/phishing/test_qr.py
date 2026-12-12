"""Synthetic local QR integration; never fetch a decoded destination."""

import io
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import zxingcpp
from PIL import Image

from app.modules.phishing.qr import decode_qr
from app.services.context import AnalysisBudget, AnalysisContext, AnalysisFailure
from app.services.media import validated_media
from app.services.preprocessing.files import FileLimits


def png_bytes(*payloads):
    """Generate our own fixtures with the already installed native QR library."""
    images = [
        Image.fromarray(
            zxingcpp.create_barcode(text, zxingcpp.BarcodeFormat.QRCode).to_image(scale=5)
        )
        for text in payloads
    ]
    width = sum(image.width for image in images) + 40 * (len(images) + 1)
    height = max((image.height for image in images), default=160) + 80
    canvas = Image.new("L", (width, height), 255)
    offset = 40
    for image in images:
        canvas.paste(image, (offset, 40))
        offset += image.width + 40
        image.close()
    with io.BytesIO() as stream:
        canvas.save(stream, format="PNG")
        data = stream.getvalue()
    canvas.close()
    return data


class Upload:
    filename = "synthetic.png"
    content_type = "image/png"

    def __init__(self, data):
        self.stream = io.BytesIO(data)

    async def read(self, size):
        return self.stream.read(size)


class LocalQRTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.network = [
            self.enterContext(patch(target, side_effect=AssertionError("Network forbidden")))
            for target in (
                "socket.socket.connect",
                "socket.getaddrinfo",
                "socket.create_connection",
            )
        ]

    async def asyncTearDown(self):
        for guard in self.network:
            guard.assert_not_called()
        self.assertEqual([], list(self.directory.iterdir()))

    def context(self, **updates):
        return AnalysisContext(
            mask_text=lambda value: value,
            extract_entities=lambda value: None,
            **updates,
        )

    async def extract(self, data, shared=None):
        shared = shared or self.context()
        async with validated_media(
            Upload(data), "qr", shared, FileLimits(), temp_dir=self.directory
        ) as file:
            result = await decode_qr(file, shared)
        self.assertIsNone(shared.validated_file)
        self.assertEqual(0, shared.budget.calls_used)
        return result

    async def test_url_decoded_verbatim_without_network_or_ai_consent(self):
        payload = "https://login.example.invalid/?token=synthetic-private-marker"
        result = await self.extract(png_bytes(payload))
        self.assertTrue(result.complete)
        self.assertEqual(payload, result.text)
        self.assertEqual("RULES_ONLY", result.analysis_mode)
        self.assertIsNone(result.error_code)
        self.assertNotIn("synthetic-private-marker", repr(result))

    async def test_plain_vietnamese_text_is_returned_for_orchestrator(self):
        payload = "Nội dung thử tổng hợp, không phải đường dẫn."
        result = await self.extract(png_bytes(payload))
        self.assertEqual(payload, result.text)
        self.assertTrue(result.complete)
        self.assertIsNone(result.has_speech)

    async def test_blank_image_is_unreadable_not_empty_success(self):
        result = await self.extract(png_bytes())
        self.assertFalse(result.complete)
        self.assertIsNone(result.text)
        self.assertEqual("QR_UNREADABLE", result.error_code)
        self.assertTrue(result.limitations_vi)

    async def test_multiple_distinct_codes_need_separate_uploads(self):
        result = await self.extract(png_bytes("first synthetic", "second synthetic"))
        self.assertFalse(result.complete)
        self.assertIsNone(result.text)
        self.assertEqual("QR_UNREADABLE", result.error_code)

    async def test_duplicate_identical_codes_have_one_unambiguous_payload(self):
        result = await self.extract(png_bytes("same synthetic", "same synthetic"))
        self.assertTrue(result.complete)
        self.assertEqual("same synthetic", result.text)

    async def test_expired_common_deadline_does_not_decode(self):
        shared = self.context(budget=AnalysisBudget(deadline=time.monotonic() - 1))
        with patch("app.modules.phishing.qr._decode_bytes") as decoder:
            result = await self.extract(png_bytes("synthetic"), shared)
        self.assertFalse(result.complete)
        self.assertEqual("MODULE_TIMEOUT", result.error_code)
        decoder.assert_not_called()

    async def test_equal_copy_is_not_the_bound_server_object(self):
        shared = self.context()
        async with validated_media(
            Upload(png_bytes("synthetic")), "qr", shared, FileLimits(), temp_dir=self.directory
        ) as file:
            with self.assertRaises(AnalysisFailure) as raised:
                await decode_qr(replace(file), shared)
        self.assertEqual("EXTRACTION_FAILED", raised.exception.code)

    async def test_other_case_and_cleared_handle_are_rejected(self):
        shared = self.context()
        async with validated_media(
            Upload(png_bytes("synthetic")), "qr", shared, FileLimits(), temp_dir=self.directory
        ) as file:
            with self.assertRaises(AnalysisFailure) as raised:
                await decode_qr(file, self.context())
            self.assertEqual("EXTRACTION_FAILED", raised.exception.code)
        with self.assertRaises(AnalysisFailure) as raised:
            await decode_qr(file, shared)
        self.assertEqual("EXTRACTION_FAILED", raised.exception.code)

    async def test_corrupt_same_size_image_is_unreadable(self):
        shared = self.context()
        async with validated_media(
            Upload(png_bytes("synthetic")), "qr", shared, FileLimits(), temp_dir=self.directory
        ) as file:
            file.path.write_bytes(b"x" * file.size_bytes)
            result = await decode_qr(file, shared)
        self.assertFalse(result.complete)
        self.assertEqual("QR_UNREADABLE", result.error_code)

    async def test_changed_file_size_is_rejected_before_decoder(self):
        shared = self.context()
        async with validated_media(
            Upload(png_bytes("synthetic")), "qr", shared, FileLimits(), temp_dir=self.directory
        ) as file:
            with file.path.open("ab") as stream:
                stream.write(b"changed")
            with patch("app.modules.phishing.qr._decode_bytes") as decoder:
                result = await decode_qr(file, shared)
            decoder.assert_not_called()
        self.assertEqual("QR_UNREADABLE", result.error_code)
        self.assertFalse(result.complete)


if __name__ == "__main__":
    unittest.main()
