"""Strict model-output validation with exact-quote grounding and negation checks."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, Protocol, cast, runtime_checkable

from .catalog import PATTERNS
from .contracts import Confidence
from .evidence import grounded_quote
from .prompts import MODEL_LIMITATIONS
from .rules import model_quote_is_negated


class InvalidModelOutput(ValueError):
    def __init__(self) -> None:
        super().__init__("INVALID_PROVIDER_OUTPUT")


@dataclass(frozen=True, slots=True)
class Candidate:
    code: str
    quote: str = field(repr=False)
    confidence: Confidence


@dataclass(frozen=True, slots=True)
class Observation:
    assessment: Literal["has_signals", "no_clear_signals", "insufficient_evidence"]
    candidates: tuple[Candidate, ...]
    limitations: tuple[str, ...]
    rejected_count: int


def _unique_pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    output: dict[str, object] = {}
    for key, value in items:
        if key in output:
            raise InvalidModelOutput()
        output[key] = value
    return output


def _constant(_: str) -> object:
    raise InvalidModelOutput()


@runtime_checkable
class Dumpable(Protocol):
    def model_dump(self) -> dict[str, object]: ...


def parse_observation(payload: object, masked_source: str) -> Observation:
    if isinstance(payload, str):
        if len(payload) > 32_000:
            raise InvalidModelOutput()
        try:
            payload = json.loads(payload, object_pairs_hook=_unique_pairs, parse_constant=_constant)
        except (ValueError, RecursionError):
            raise InvalidModelOutput() from None
    elif isinstance(payload, Dumpable):
        payload = payload.model_dump()
    if not isinstance(payload, Mapping) or set(payload) != {
        "assessment",
        "signals",
        "limitations",
    }:
        raise InvalidModelOutput()
    assessment = payload["assessment"]
    if not isinstance(assessment, str) or assessment not in {
        "has_signals",
        "no_clear_signals",
        "insufficient_evidence",
    }:
        raise InvalidModelOutput()
    raw_signals, limitations = payload["signals"], payload["limitations"]
    if not isinstance(raw_signals, list) or len(raw_signals) > 12:
        raise InvalidModelOutput()
    if (
        not isinstance(limitations, list)
        or len(limitations) > 3
        or any(not isinstance(item, str) or item not in MODEL_LIMITATIONS for item in limitations)
    ):
        raise InvalidModelOutput()
    if len(set(limitations)) != len(limitations):
        raise InvalidModelOutput()
    if (assessment == "no_clear_signals" and raw_signals) or (
        assessment == "has_signals" and not raw_signals
    ):
        raise InvalidModelOutput()
    candidates: list[Candidate] = []
    rejected = 0
    for value in raw_signals:
        if not isinstance(value, Mapping) or set(value) != {
            "code",
            "quote",
            "confidence",
        }:
            raise InvalidModelOutput()
        code, confidence = value["code"], value["confidence"]
        if not isinstance(code, str) or code not in PATTERNS:
            raise InvalidModelOutput()
        if not isinstance(confidence, str) or confidence not in {
            "low",
            "medium",
            "high",
        }:
            raise InvalidModelOutput()
        quote = grounded_quote(value["quote"], masked_source)
        if quote is None or model_quote_is_negated(code, quote, masked_source):
            rejected += 1
            continue
        candidates.append(Candidate(code, quote, cast(Confidence, confidence)))
    return Observation(
        cast(
            Literal["has_signals", "no_clear_signals", "insufficient_evidence"],
            assessment,
        ),
        tuple(candidates),
        tuple(MODEL_LIMITATIONS[item] for item in limitations),
        rejected,
    )
