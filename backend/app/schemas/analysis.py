"""Module-facing subset of API v1. HTTP and final fusion schemas come with L-01/02."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ModuleName = Literal["phishing", "scam_assistant", "voice_scam", "job_scam"]
AnalysisMode = Literal["REAL", "RULES_ONLY", "MOCK"]
ModuleStatus = Literal["SUCCEEDED", "PARTIAL", "FAILED", "NOT_SUPPORTED"]
Severity = Literal["low", "medium", "high", "critical"]
Confidence = Literal["low", "medium", "high"]
ErrorCode = Literal[
    "PROVIDER_UNAVAILABLE",
    "PROVIDER_TIMEOUT",
    "UNSUPPORTED_MODALITY",
    "INVALID_PROVIDER_OUTPUT",
    "BUDGET_EXCEEDED",
    "EXTRACTION_FAILED",
    "NO_SPEECH_DETECTED",
    "QR_UNREADABLE",
    "MODULE_TIMEOUT",
    "MODULE_FAILED",
    "PERSISTENCE_UNAVAILABLE",
]
NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_assignment=True)


class PreparedInput(ContractModel):
    """Internal input only. Never use this as the public HTTP request model."""

    input_type: Literal["text", "url", "image", "qr", "audio", "job"]
    text: str | None = Field(default=None, max_length=10_000, repr=False)
    urls: list[str] = Field(default_factory=list, max_length=100, repr=False)
    file_id: str | None = Field(default=None, repr=False)
    extraction_source: Literal["user_text", "ocr", "transcript", "qr", "url"] | None = None
    extraction_complete: bool = False
    module_hint: ModuleName | None = None
    source: Literal["web", "manual"] = "manual"
    language: Literal["vi"] = "vi"


class Entities(ContractModel):
    """Public entities: caller must apply the shared privacy helper before construction."""

    urls: list[str] = Field(default_factory=list, max_length=100)
    phones_masked: list[str] = Field(default_factory=list, max_length=100)
    bank_accounts_masked: list[str] = Field(default_factory=list, max_length=100)


class ExtractedEntities(ContractModel):
    """Helper output: URLs stay private in RAM until explicitly redacted for a result."""

    urls: list[str] = Field(default_factory=list, max_length=100)
    phones_masked: list[str] = Field(default_factory=list, max_length=100)
    bank_accounts_masked: list[str] = Field(default_factory=list, max_length=100)


class ExtractionResult(ContractModel):
    """Internal OCR/ASR/QR result; never proof of speaker or company identity."""

    text: str | None = Field(default=None, max_length=10_000, repr=False)
    complete: bool
    analysis_mode: AnalysisMode
    limitations_vi: list[NonEmptyText] = Field(default_factory=list, max_length=20)
    error_code: ErrorCode | None = None
    has_speech: bool | None = None  # ASR-only; None for OCR/QR or unverified speech.

    @model_validator(mode="after")
    def validate_extraction(self) -> Self:
        if self.complete and (not self.text or not self.text.strip() or self.error_code):
            raise ValueError("Complete extraction requires nonempty text and no error")
        if self.has_speech is False and (self.complete or self.text is not None):
            raise ValueError("No speech cannot produce a transcript or complete extraction")
        return self


class Contributor(ContractModel):
    module: ModuleName
    source: Literal["rule", "model", "reputation"]


class Signal(ContractModel):
    module: ModuleName
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,79}$")
    severity: Severity
    hard: bool = False
    message_vi: NonEmptyText = Field(max_length=240)
    evidence: NonEmptyText = Field(max_length=320)
    source: Literal["rule", "model", "reputation"]
    confidence: Confidence
    contributors: list[Contributor] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_hard_source(self) -> Self:
        if self.hard and (self.source != "rule" or self.severity not in {"high", "critical"}):
            raise ValueError("Only reviewed high/critical rules may produce hard signals")
        return self


class ModuleResult(ContractModel):
    module: ModuleName
    status: ModuleStatus
    coverage_complete: bool
    signals: list[Signal] = Field(default_factory=list, max_length=64)
    entities: Entities = Field(default_factory=Entities)
    analysis_mode: AnalysisMode
    limitations_vi: list[NonEmptyText] = Field(default_factory=list, max_length=20)
    error_code: ErrorCode | None = None

    @model_validator(mode="after")
    def validate_consistency(self) -> Self:
        if any(signal.module != self.module for signal in self.signals):
            raise ValueError("Signals must belong to their producing module")
        if self.status != "SUCCEEDED" and self.coverage_complete:
            raise ValueError("Incomplete execution cannot claim complete coverage")
        if self.status == "SUCCEEDED" and (not self.coverage_complete or self.error_code):
            raise ValueError("Successful execution requires complete coverage and no error")
        return self
