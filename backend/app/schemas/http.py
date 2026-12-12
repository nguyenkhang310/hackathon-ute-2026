"""Public v1 boundary; shared PreparedInput remains internal."""

from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, JsonValue, model_validator

from app.modules.scam_assistant.receipt import ReceiptAssessment
from app.modules.voice_scam.contracts import VoiceReport
from app.schemas.analysis import (
    AnalysisMode,
    ContractModel,
    Entities,
    ErrorCode,
    ModuleName,
    ModuleStatus,
    Signal,
)


class AnalysisRequest(ContractModel):
    input_type: Literal["text", "url", "job", "image", "qr", "audio", "video"]
    text: str | None = Field(default=None, max_length=10_000, repr=False)
    url: str | None = Field(default=None, max_length=2048, repr=False)
    module_hint: ModuleName | None = None
    source: Literal["web", "manual"] = "web"
    language: Literal["vi"] = "vi"
    audio_processing: Literal["local_only", "external_ai"] = "local_only"

    @model_validator(mode="after")
    def validate_content(self) -> Self:
        if self.input_type != "audio" and self.audio_processing != "local_only":
            raise ValueError("Audio consent applies to audio only")
        if self.input_type in {"text", "job"} and (not self.text or not self.text.strip()):
            raise ValueError("Missing text")
        if self.input_type == "url":
            parsed = urlsplit(self.url or "")
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
                raise ValueError("Invalid URL")
        elif self.url is not None:
            raise ValueError("Unexpected URL")
        if self.module_hint == "voice_scam" and self.input_type != "audio":
            raise ValueError("Incompatible module hint")
        return self


class ModuleExecution(ContractModel):
    module: ModuleName
    status: ModuleStatus
    error_code: ErrorCode | None


class AnalysisResponse(ContractModel):
    case_id: str
    status: Literal["ANALYZED", "NEED_REVIEW", "PARTIAL", "ERROR"]
    category: Literal["PHISHING", "GENERIC_SCAM", "VOICE_SCAM", "JOB_SCAM", "MULTI", "UNKNOWN"]
    risk_level: Literal["SAFE", "SUSPICIOUS", "DANGEROUS", "UNKNOWN"]
    risk_score: None = None
    analysis_mode: AnalysisMode
    signals: list[Signal] = Field(max_length=200)
    reasons_vi: list[str] = Field(max_length=3)
    recommendations_vi: list[str] = Field(max_length=3)
    entities: Entities
    modules_run: list[ModuleName]
    module_statuses: list[ModuleExecution]
    limitations_vi: list[str]
    voice_assessment: VoiceReport | None = None
    receipt_assessment: ReceiptAssessment | None = None
    phishing_details: dict[str, JsonValue] | None = None
    visual_assessment: dict[str, JsonValue] | None = None
    # Job Scam scorecard (TK): explainable criteria index 0-100, not a probability; risk_score
    # stays null per D-06.
    job_details: dict[str, JsonValue] | None = None

    @model_validator(mode="after")
    def validate_safe(self) -> Self:
        if self.receipt_assessment is not None and self.risk_level == "SAFE":
            raise ValueError("Document content cannot certify payment or authenticity")
        if self.voice_assessment is not None and self.risk_level == "SAFE":
            raise ValueError("Unvalidated acoustic assessment cannot certify safe audio")
        if self.risk_level == "SAFE" and (
            self.status != "ANALYZED" or self.analysis_mode != "REAL" or self.signals
        ):
            raise ValueError("Incomplete assessment cannot be safe")
        return self
