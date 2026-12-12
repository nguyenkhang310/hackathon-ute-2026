"""Bounded Vietnamese warning patterns; each signal quotes its actual trigger.

These heuristics prioritize explainable requests and contextual negation. They
cannot establish identity, authenticity of a receipt or whether a crime occurred.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .normalization import NormalizedText, fold

_ACTION = (
    r"(?:gui|doc|cung cap|chia se|dua|nhan tin|nhan lai|bao|noi|chup|"
    r"cho (?:toi|anh|em|nhan vien) biet)"
)
_JOIN = r"\s+(?:(?!(?:khong|dung|tranh)\b)\w+\s+){0,4}?"
_OTP = r"(?:ma\s*)?(?:o[ .-]*t[ .-]*p|0tp|o te pe|ma xac thuc|ma bao mat)"
_PASSWORD = r"(?:mat khau|password|ma\s*pin)"
_TRANSFER = (
    r"(?:chuyen\s+(?:khoan|tien|them|tra|nham|vao|toan bo|so du|\d)|"
    r"nop\s+(?:tien|phi)|dong\s+(?:phi|tien)|gui\s+tien|thanh\s+toan)"
)
_URGENCY = r"(?:ngay lap tuc|ngay bay gio|khan cap|gap|trong \d+ phut|truoc khi.{0,30}bi khoa)"
_AUTHORITY = r"(?:cong an|vien kiem sat|toa an|canh sat|ngan hang|co quan thue|dien luc)"
_SECRET = r"(?:giu bi mat|khong (?:duoc )?(?:noi|ke|lien he|goi)|dung (?:noi|goi|lien he))"
_REMOTE = r"(?:dieu khien tu xa|chia se man hinh|teamviewer|anydesk|rustdesk|\.apk\b)"
_FINANCIAL = rf"(?:{_TRANSFER}|{_OTP}|{_PASSWORD}|tai khoan|ngan hang)"
_REWARD = r"(?:de|truoc khi).{0,40}(?:nhan thuong|giai thuong|hoan tien|mo khoa tai khoan)"
_INVESTIGATION = r"(?:tai khoan an toan|xac minh dieu tra|de phuc vu dieu tra)"
_NEGATION = re.compile(
    r"(?:\bkhong(?:\s+(?:bao gio|duoc|nen|can))?"
    r"(?:\s+yeu cau(?:\s+(?:ban|khach hang|quy khach))?)?"
    r"|\bdung|\bcho|\btranh|\btuyet doi khong)"
    # Carry negation over at most two actions, not punctuation or a contrast.
    r"(?:\s+(?:gui|doc|cung cap|chia se|tiet lo)"
    r"(?:\s+(?!(?:nhung|tuy|song)\b)\w+){0,3}?\s+(?:hoac|hay|va)){0,2}\s*$"
)
_QUOTE_BOUNDARY = re.compile(r"(?:[!?;]+|\.(?=\s|$)|\n+)")
_EDUCATIONAL = re.compile(
    r"^(?:vi du (?:tin nhan|kich ban) lua dao|canh bao (?:thu doan|lua dao)|"
    r"huong dan phong tranh)\b"
)


@dataclass(frozen=True, slots=True)
class RuleHit:
    code: str
    evidence: str = field(repr=False)
    hard_allowed: bool = True


def negated_action(text: str, start: int, end: int) -> bool:
    before, after = text[max(0, start - 90) : start], text[end : end + 120]
    negation = _NEGATION.search(before)
    if negation is None:
        return False
    coercion = (
        re.search(r"\bneu\s*$", before[: negation.start()])
        and negation.group().startswith("khong")
        and re.search(r"(?:se|thi|bi).{0,90}(?:khoa|bat|phat|mat tien)", after)
    )
    return not bool(coercion)


def _active_match(pattern: str, text: str) -> re.Match[str] | None:
    for match in re.finditer(rf"(?<!\w)(?:{pattern})(?!\w)", text):
        if negated_action(text, match.start(), match.end()):
            continue
        if re.search(r"\b(?:da|vua)\s*$", text[max(0, match.start() - 20) : match.start()]):
            continue  # A completed transaction is not itself a request.
        if match.group().startswith("bao") and re.search(r"\bthong\s*$", text[: match.start()]):
            continue
        return match
    return None


def _sentences(source: str) -> list[str]:
    return [s.strip() for s in _QUOTE_BOUNDARY.split(source) if s.strip()]


def detect_rules(source: str) -> list[RuleHit]:
    hits: list[RuleHit] = []
    reported_question = bool(
        re.search(r"(?:co phai|dung khong|on khong|co nen|kiem tra giup)", fold(source))
        and re.search(r"(?:tin nhan|nguoi ta bao|vi du|[\"'“”])", fold(source))
    )
    for sentence in _sentences(source):
        normalized = NormalizedText.from_text(sentence)
        text = normalized.text
        if _EDUCATIONAL.search(text.lstrip()):
            continue

        def add(
            code: str,
            *anchors: re.Match[str] | None,
            current: NormalizedText = normalized,
        ) -> None:
            present = [anchor for anchor in anchors if anchor is not None]
            if not present:
                return
            start, end = min(a.start() for a in present), max(a.end() for a in present)
            if end - start > 260:
                return  # Distant clauses need context review, not truncated proof.
            evidence = (
                current.source
                if len(current.source) <= 320
                else current.excerpt(
                    max(0, start - 20), min(len(current.text), end + 30), limit=320
                )
            )
            hits.append(RuleHit(code, evidence, hard_allowed=not reported_question))

        otp = _active_match(rf"{_ACTION}{_JOIN}{_OTP}", text)
        password = _active_match(rf"{_ACTION}{_JOIN}{_PASSWORD}", text)
        transfer = _active_match(_TRANSFER, text)
        authority, urgency = re.search(_AUTHORITY, text), re.search(_URGENCY, text)
        if otp:
            add("SA_OTP_REQUEST", otp)
        if password:
            add("SA_PASSWORD_REQUEST", password)
        entry = _active_match(rf"nhap\s+{_OTP}", text)
        link = re.search(r"(?:link|duong dan|website|truy cap|bam vao)", text)
        if entry and link:
            add("SA_OTP_LINK_ENTRY", entry, link)
        if authority and (
            otp or password or (transfer and (urgency or re.search(_INVESTIGATION, text)))
        ):
            add("SA_AUTHORITY_PRESSURE", authority, otp or password or transfer)
        if transfer and urgency:
            add("SA_URGENT_TRANSFER", transfer, urgency)
        secrecy = re.search(_SECRET, text)
        if secrecy and (transfer or otp or password):
            add("SA_SECRECY_REQUEST", secrecy, transfer or otp or password)
        relative = re.search(r"(?:me oi|ba oi|con dang|con bi|nguoi than)", text)
        emergency = re.search(r"(?:cap cuu|benh vien|mat dien thoai|so moi|khan cap|gap)", text)
        if transfer and relative and emergency:
            add("SA_FAMILY_EMERGENCY", transfer, relative, emergency)
        remote = _active_match(rf"(?:cai|tai|mo|bat|cho phep|hay).{{0,60}}{_REMOTE}", text)
        financial = re.search(_FINANCIAL, text)
        if remote and financial:
            add("SA_REMOTE_CONTROL_REQUEST", remote, financial)
        reward, investigation = (
            re.search(_REWARD, text),
            re.search(_INVESTIGATION, text),
        )
        if transfer and reward:
            add("SA_ADVANCE_FEE_REWARD", transfer, reward)
        if transfer and investigation:
            add("SA_TRANSFER_FOR_INVESTIGATION", transfer, investigation)
        receipt = re.search(r"(?:da chuyen tien|bien lai|da thanh toan)", text)
        goods = _active_match(r"(?:giao hang ngay|hoan tien ngay|gui hang ngay)", text)
        if receipt and goods:
            add("SA_RECEIPT_PRESSURE", receipt, goods)
        extra = re.search(r"(?:chuyen nham|chuyen them|chuyen tra|tai khoan khac)", text)
        if transfer and extra:
            add("SA_EXTRA_PAYMENT_REQUEST", transfer, extra)
    return list({(hit.code, hit.evidence): hit for hit in hits}.values())


def model_quote_is_negated(code: str, quote: str, source: str) -> bool:
    """Reject quotes hiding a negation or lacking their code's subject matter.

    This conservative check does not prove model claims are correct.
    """
    needle, full = fold(quote), fold(source)
    start = full.find(needle)
    if start < 0:
        return True
    containing = next((s for s in _sentences(source) if needle in fold(s)), quote)
    if _EDUCATIONAL.search(fold(containing).lstrip()):
        return True
    topics = {
        "SA_OTP_REQUEST": _OTP,
        "SA_PASSWORD_REQUEST": _PASSWORD,
        "SA_OTP_LINK_ENTRY": _OTP,
        "SA_AUTHORITY_PRESSURE": _AUTHORITY,
        "SA_URGENT_TRANSFER": _TRANSFER,
        "SA_SECRECY_REQUEST": _SECRET,
        "SA_FAMILY_EMERGENCY": r"(?:me|ba|con|nguoi than|benh vien)",
        "SA_REMOTE_CONTROL_REQUEST": _REMOTE,
        "SA_ADVANCE_FEE_REWARD": _REWARD,
        "SA_TRANSFER_FOR_INVESTIGATION": _INVESTIGATION,
        "SA_RECEIPT_PRESSURE": r"(?:bien lai|da chuyen tien|da thanh toan)",
        "SA_EXTRA_PAYMENT_REQUEST": r"(?:chuyen nham|chuyen them|chuyen tra|tai khoan khac)",
    }
    if not re.search(topics[code], needle):
        return True
    action_pattern = (
        rf"(?:{_ACTION}|nhap)"
        if code in {"SA_OTP_REQUEST", "SA_PASSWORD_REQUEST", "SA_OTP_LINK_ENTRY"}
        else rf"(?:{_TRANSFER}|cai|tai|chia se|giao hang|giu bi mat|khong duoc noi)"
    )
    if code == "SA_AUTHORITY_PRESSURE":
        # An authority claim can pressure the reader for credentials as well as
        # money. Bare "tai" also means "tài" in "tài khoản", not just "tải".
        action_pattern = rf"(?:{_TRANSFER}|{_ACTION}(?=.{{0,100}}(?:{_OTP}|{_PASSWORD})))"
    action = _active_match(action_pattern, needle)
    if action is None:
        return True
    return negated_action(full, start + action.start(), start + action.end())
