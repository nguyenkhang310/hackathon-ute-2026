"""Compatibility smoke for selected PSL/QR dependencies, NOT N-02 decoder tests."""

import io
import socket
from unittest.mock import patch

import pytest
import tldextract
from google.genai import types

from app.modules.job_scam.semantic import JobSemanticAnalysis


def test_locked_sdk_accepts_shared_schema_and_explicit_single_attempt() -> None:
    # Config objects only: no key, client, network request or model claim.
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=JobSemanticAnalysis,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    options = types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))
    assert config.response_schema is JobSemanticAnalysis
    assert config.tools is None
    assert config.automatic_function_calling is not None
    assert config.automatic_function_calling.disable
    assert options.retry_options is not None
    assert options.retry_options.attempts == 1


def test_bundled_psl_works_without_network_or_cache() -> None:
    with patch.object(socket.socket, "connect", side_effect=AssertionError("Network forbidden")):
        extract = tldextract.TLDExtract(
            suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True
        )
        parsed = extract("jobs.example.co.uk")
        assert parsed.domain == "example"
        assert parsed.suffix == "co.uk"
        assert extract("tenant.blogspot.com").domain == "tenant"


@pytest.mark.parametrize("payload", ["https://recruitment.example/jobs", "Nội dung QR giả lập"])
def test_qr_wheel_can_encode_and_decode_synthetic_png_offline(payload: str) -> None:
    zxingcpp = pytest.importorskip("zxingcpp", reason="Install the optional qr extra")
    image = pytest.importorskip("PIL.Image", reason="Install the optional qr extra")
    with patch.object(socket.socket, "connect", side_effect=AssertionError("Network forbidden")):
        barcode = zxingcpp.create_barcode(payload, zxingcpp.BarcodeFormat.QRCode)
        png = io.BytesIO()
        image.fromarray(barcode.to_image(scale=5)).save(png, format="PNG")
        png.seek(0)
        with image.open(png) as qr_image:
            decoded = zxingcpp.read_barcodes(qr_image)
        assert [item.text for item in decoded] == [payload]
