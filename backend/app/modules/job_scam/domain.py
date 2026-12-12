"""Job-specific inputs/reports. The integration output remains shared ModuleResult."""

from typing import Literal, Self

from pydantic import Field, model_validator

from app.schemas.analysis import ContractModel, ModuleResult, NonEmptyText


class JobFacts(ContractModel):
    company_name: str | None = Field(default=None, max_length=160)
    job_title: str | None = Field(default=None, max_length=160)
    email_domains: list[str] = Field(default_factory=list, max_length=20)
    application_urls: list[str] = Field(default_factory=list, max_length=30, repr=False)
    company_website: str | None = Field(default=None, max_length=2048, repr=False)
    salary_min_vnd: int | None = Field(default=None, ge=0)
    salary_max_vnd: int | None = Field(default=None, ge=0)
    # Public business identifier (TK): verified against the tax registry through VietQR.
    tax_code: str | None = Field(default=None, pattern=r"^\d{10}(?:-\d{3})?$")

    @model_validator(mode="after")
    def salary_order(self) -> Self:
        if (
            self.salary_min_vnd is not None
            and self.salary_max_vnd is not None
            and self.salary_min_vnd > self.salary_max_vnd
        ):
            raise ValueError("Salary range is reversed")
        return self


class JobSubmission(ContractModel):
    text: NonEmptyText = Field(max_length=10_000, repr=False)
    company_name: str | None = Field(default=None, max_length=160)
    job_title: str | None = Field(default=None, max_length=160)


class SourceEvidence(ContractModel):
    url: str = Field(max_length=2048)
    checked_at: str = Field(max_length=40)
    note_vi: str = Field(max_length=240)
    mode: Literal["CURATED", "LIVE", "MOCK"]


class VerificationCheck(ContractModel):
    status: Literal["CORROBORATED", "MISMATCH", "UNKNOWN"] = "UNKNOWN"
    summary_vi: str = Field(max_length=320)
    posting_url: str | None = Field(default=None, max_length=2048)
    sources: list[SourceEvidence] = Field(default_factory=list, max_length=12)
    limitations_vi: list[str] = Field(default_factory=list, max_length=12)


class JobReport(ContractModel):
    scope: Literal["job_scam"] = "job_scam"
    module_result: ModuleResult
    facts: JobFacts
    company_check: VerificationCheck
    job_check: VerificationCheck
    risk_level: Literal["DANGEROUS", "SUSPICIOUS", "UNKNOWN", "SAFE"]
    risk_score: None = None
    reasons_vi: list[str] = Field(max_length=3)
    recommendations_vi: list[str] = Field(max_length=3)
    # Verdict belongs to this standalone job report, not to the system's global fusion.
