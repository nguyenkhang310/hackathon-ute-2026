"""Experimental audio model diagnostics, separate from scam risk and identity."""

from typing import Literal, Self

from pydantic import Field, model_validator

from app.schemas.analysis import ContractModel


class VoiceSegment(ContractModel):
    start_seconds: float = Field(ge=0, le=60, allow_inf_nan=False)
    end_seconds: float = Field(gt=0, le=60, allow_inf_nan=False)
    bonafide_logit: float = Field(allow_inf_nan=False)
    spoof_logit: float = Field(allow_inf_nan=False)
    model_preference: Literal["SPOOF_LIKE", "BONAFIDE_LIKE"]

    @model_validator(mode="after")
    def valid_interval(self) -> Self:
        if self.start_seconds >= self.end_seconds:
            raise ValueError("Invalid interval")
        expected = "SPOOF_LIKE" if self.spoof_logit > self.bonafide_logit else "BONAFIDE_LIKE"
        if self.model_preference != expected:
            raise ValueError("Invalid model preference")
        return self


class VoiceReport(ContractModel):
    model: Literal["AASIST-L"] = "AASIST-L"
    revision: Literal["a04c9863f63d44471dde8a6abcb3b082b07cd1d1"] = (
        "a04c9863f63d44471dde8a6abcb3b082b07cd1d1"
    )
    weights_sha256: Literal["814331d088032bb4c3fa61cc014789eadeed464209dd094ab3a2dd6ffbdce27a"] = (
        "814331d088032bb4c3fa61cc014789eadeed464209dd094ab3a2dd6ffbdce27a"
    )
    device: Literal["cpu", "mps"] = "cpu"
    status: Literal["NEED_REVIEW", "SCORED_UNVALIDATED"] = "NEED_REVIEW"
    authenticity: Literal["UNKNOWN"] = "UNKNOWN"
    vietnamese_validated: Literal[False] = False
    duration_seconds: float = Field(default=0, ge=0, le=60, allow_inf_nan=False)
    elapsed_seconds: float = Field(default=0, ge=0, allow_inf_nan=False)
    error_code: str | None = Field(default=None, pattern=r"^[A-Z_]{1,50}$")
    segments: list[VoiceSegment] = Field(default_factory=list, max_length=15)
    limitations_vi: list[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def valid_coverage(self) -> Self:
        if self.status == "SCORED_UNVALIDATED" and (not self.segments or self.error_code):
            raise ValueError("Scored result needs observations")
        previous = 0.0
        for segment in self.segments:
            if segment.start_seconds != previous or segment.end_seconds > self.duration_seconds:
                raise ValueError("Noncontiguous intervals")
            previous = segment.end_seconds
        if self.segments and previous != self.duration_seconds:
            raise ValueError("Incomplete audio coverage")
        return self
