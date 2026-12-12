"""Offline document cues, never proof of payment or image authenticity."""

import re
from typing import Literal

from pydantic import Field

from app.schemas.analysis import ContractModel

from .normalization import fold

ReceiptField = Literal[
    "amount", "transaction_reference", "account", "timestamp", "bank",
    "merchant", "tax_code", "invoice_reference",
]


class ReceiptAssessment(ContractModel):
    document_type: Literal["transfer_receipt", "invoice"]
    observed_fields: list[ReceiptField] = Field(min_length=2, max_length=8)
    extraction_complete: bool
    settlement: Literal["UNVERIFIED"] = "UNVERIFIED"
    image_authenticity: Literal["UNVERIFIED"] = "UNVERIFIED"


_TRANSFER = re.compile(
    r"\b(?:bien lai|chuyen (?:khoan|tien) thanh cong|giao dich thanh cong|"
    r"xac nhan chuyen (?:khoan|tien)|uy nhiem chi)\b"
)
_INVOICE = re.compile(r"\b(?:hoa don(?: dien tu| gia tri gia tang| vat)?|invoice)\b")
_FIELDS: dict[ReceiptField, str] = {
    "amount": r"\b(?:so tien|tong tien|thanh tien|tong thanh toan|amount)\s*[:：\n]",
    "transaction_reference": r"\b(?:ma giao dich|so giao dich|transaction id)\s*[:：\n]",
    "account": r"\b(?:so tai khoan|tai khoan (?:nhan|thu huong)|stk)\s*[:：\n]",
    "timestamp": r"\b(?:thoi gian|ngay giao dich|ngay lap|ngay xuat|date)\s*[:：\n]",
    "bank": r"\b(?:ngan hang|bank)\s*[:：\n]",
    "merchant": r"\b(?:nguoi ban|don vi ban|don vi cung cap|seller)\s*[:：\n]",
    "tax_code": r"\b(?:ma so thue|mst|tax code)\s*[:：\n]",
    "invoice_reference": r"\b(?:so hoa don|ky hieu hoa don|invoice (?:no|number))\s*[:：\n]",
}


def assess_receipt(text: str, *, extraction_complete: bool) -> ReceiptAssessment | None:
    """Recognize a document marker plus two field labels, keeping all values private.

    Field labels alone or a casual mention of a receipt are insufficient. OCR
    mistakes and cropped labels can cause misses; this is not forensic detection.
    """
    normalized = "\n".join(fold(line) for line in text[:10_000].splitlines())
    invoice, transfer = _INVOICE.search(normalized), _TRANSFER.search(normalized)
    if not (invoice or transfer):
        return None
    fields = [name for name, pattern in _FIELDS.items() if re.search(pattern, normalized)]
    if len(fields) < 2:
        return None
    return ReceiptAssessment(
        document_type="transfer_receipt" if transfer else "invoice",
        observed_fields=fields,
        extraction_complete=extraction_complete,
    )
