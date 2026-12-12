"""PostgreSQL metadata mappings from docs/architecture.md; no engine or sessions.

These mappings do not authorize persistence of raw input. The orchestrator must
apply the shared privacy helper before handing metadata to a repository.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


MODULES = "'phishing','scam_assistant','voice_scam','job_scam'"
ERRORS = (
    "'PROVIDER_UNAVAILABLE','PROVIDER_TIMEOUT','UNSUPPORTED_MODALITY',"
    "'INVALID_PROVIDER_OUTPUT','BUDGET_EXCEEDED','EXTRACTION_FAILED','NO_SPEECH_DETECTED',"
    "'QR_UNREADABLE','MODULE_TIMEOUT','MODULE_FAILED','PERSISTENCE_UNAVAILABLE'"
)


class AnalysisCase(Base):
    __tablename__ = "analysis_case"
    __table_args__ = (
        CheckConstraint(
            "input_type IN ('text','url','image','qr','audio','job')", name="ck_case_input"
        ),
        CheckConstraint(
            "status IN ('ANALYZED','NEED_REVIEW','PARTIAL','ERROR')", name="ck_case_status"
        ),
        CheckConstraint(
            "category IN ('PHISHING','GENERIC_SCAM','VOICE_SCAM','JOB_SCAM','MULTI','UNKNOWN')",
            name="ck_case_category",
        ),
        CheckConstraint(
            "risk_level IN ('SAFE','SUSPICIOUS','DANGEROUS','UNKNOWN')", name="ck_case_risk"
        ),
        CheckConstraint("risk_score IS NULL", name="ck_case_no_uncalibrated_score"),
        CheckConstraint("analysis_mode IN ('REAL','RULES_ONLY','MOCK')", name="ck_case_mode"),
        CheckConstraint("jsonb_typeof(entities_masked) = 'object'", name="ck_case_entities_object"),
        Index("ix_analysis_case_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    input_type: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    category: Mapped[str] = mapped_column(String(24))
    risk_level: Mapped[str] = mapped_column(String(16))
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    analysis_mode: Mapped[str] = mapped_column(String(16))
    entities_masked: Mapped[dict[str, object]] = mapped_column(JSONB)


class Signal(Base):
    __tablename__ = "signal"
    __table_args__ = (
        CheckConstraint(f"module IN ({MODULES})", name="ck_signal_module"),
        CheckConstraint(
            "severity IN ('low','medium','high','critical')", name="ck_signal_severity"
        ),
        CheckConstraint("source IN ('rule','model','reputation')", name="ck_signal_source"),
        CheckConstraint("confidence IN ('low','medium','high')", name="ck_signal_confidence"),
        CheckConstraint(
            "NOT hard OR (source = 'rule' AND severity IN ('high','critical'))",
            name="ck_signal_hard_authority",
        ),
        CheckConstraint("char_length(evidence_masked) <= 320", name="ck_signal_evidence_length"),
        CheckConstraint(
            "jsonb_typeof(contributors) = 'array'", name="ck_signal_contributors_array"
        ),
        Index("ix_signal_case_id", "case_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    case_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("analysis_case.id", ondelete="CASCADE"))
    module: Mapped[str] = mapped_column(String(24))
    code: Mapped[str] = mapped_column(String(80))
    severity: Mapped[str] = mapped_column(String(8))
    hard: Mapped[bool] = mapped_column(Boolean)
    source: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[str] = mapped_column(String(8))
    message_vi: Mapped[str] = mapped_column(Text)
    evidence_masked: Mapped[str] = mapped_column(String(320))
    contributors: Mapped[list[dict[str, object]]] = mapped_column(JSONB)


class ModuleExecution(Base):
    __tablename__ = "module_execution"
    __table_args__ = (
        CheckConstraint(f"module IN ({MODULES})", name="ck_execution_module"),
        CheckConstraint(
            "status IN ('SUCCEEDED','PARTIAL','FAILED','NOT_SUPPORTED')", name="ck_execution_status"
        ),
        CheckConstraint(
            f"safe_error_code IS NULL OR safe_error_code IN ({ERRORS})", name="ck_execution_error"
        ),
        UniqueConstraint("case_id", "module", name="uq_execution_case_module"),
        Index("ix_module_execution_case_id", "case_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    case_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("analysis_case.id", ondelete="CASCADE"))
    module: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16))
    safe_error_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
