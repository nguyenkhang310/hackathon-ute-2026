"""Receipt cues describe observed labels, never payment or image authenticity."""

import unicodedata

import pytest

from app.modules.scam_assistant.receipt import assess_receipt


@pytest.mark.parametrize(
    ("text", "document_type", "fields"),
    [
        (
            "BIÊN LAI CHUYỂN KHOẢN\nSố tiền：250000 VND\nMã giao dịch: synthetic-ref"
            "\nSố tài khoản: 090123456789",
            "transfer_receipt",
            {"amount", "transaction_reference", "account"},
        ),
        (
            "HOÁ ĐƠN ĐIỆN TỬ\nTổng thanh toán\n250000\nMã số thuế\nsynthetic-tax"
            "\nSố hóa đơn: synthetic-invoice\nNgười bán: synthetic-seller",
            "invoice",
            {"amount", "tax_code", "invoice_reference", "merchant"},
        ),
        (
            "Xác nhận chuyển tiền\nThời gian: 12/12/2026\nNgân hàng: synthetic-bank",
            "transfer_receipt",
            {"timestamp", "bank"},
        ),
    ],
)
@pytest.mark.parametrize("decomposed", [False, True])
def test_receipt_recognizes_accented_newline_labels_without_exposing_values(
    text, document_type, fields, decomposed
):
    if decomposed:
        text = unicodedata.normalize("NFD", text)
    result = assess_receipt(text, extraction_complete=True)
    assert result is not None
    assert result.document_type == document_type
    assert set(result.observed_fields) == fields
    assert result.extraction_complete is True
    assert result.settlement == result.image_authenticity == "UNVERIFIED"
    serialized = result.model_dump_json()
    for private in ("250000", "synthetic-ref", "090123456789", "synthetic-tax",
                    "synthetic-invoice", "synthetic-seller", "synthetic-bank", "12/12/2026"):
        assert private not in serialized


@pytest.mark.parametrize(
    "text",
    [
        "Bạn gửi lại biên lai giúp tôi nhé.",
        "Ngày mai mình lấy hóa đơn.",
        "Số tiền: 250000\nMã giao dịch: synthetic-ref",
        "BIÊN LAI\nSố tiền: 250000",
        "HÓA ĐƠN\nNgười bán: synthetic-seller",
        "BIÊN LAI ghi số tiền và tài khoản nhưng không đọc rõ nhãn.",
        "",
    ],
)
def test_receipt_requires_document_marker_and_at_least_two_field_labels(text):
    assert assess_receipt(text, extraction_complete=True) is None


def test_partial_ocr_remains_partial_and_unverified():
    result = assess_receipt(
        "Biên lai\nSố tiền: 250000\nMã giao dịch: synthetic-ref",
        extraction_complete=False,
    )
    assert result is not None
    assert result.extraction_complete is False
    assert result.settlement == result.image_authenticity == "UNVERIFIED"
