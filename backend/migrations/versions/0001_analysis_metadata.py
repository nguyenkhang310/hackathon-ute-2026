"""Initial masked analysis metadata. Apply explicitly with Alembic.

Uses the shared Alembic config and async migration environment.
Generated from the reviewed ERD mappings; SQL is frozen in this revision.
Do not import live application metadata from a migration.
"""
from alembic import op

revision = "0001_analysis_metadata"
down_revision = None
branch_labels = None
depends_on = None

UPGRADE_STATEMENTS = (
    """CREATE TABLE analysis_case (
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	input_type VARCHAR(16) NOT NULL,
	status VARCHAR(16) NOT NULL,
	category VARCHAR(24) NOT NULL,
	risk_level VARCHAR(16) NOT NULL,
	risk_score FLOAT,
	analysis_mode VARCHAR(16) NOT NULL,
	entities_masked JSONB NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_case_input CHECK (input_type IN ('text','url','image','qr','audio','job')),
	CONSTRAINT ck_case_status CHECK (status IN ('ANALYZED','NEED_REVIEW','PARTIAL','ERROR')),
	CONSTRAINT ck_case_category CHECK (category IN (
        'PHISHING','GENERIC_SCAM','VOICE_SCAM','JOB_SCAM','MULTI','UNKNOWN')),
	CONSTRAINT ck_case_risk CHECK (risk_level IN ('SAFE','SUSPICIOUS','DANGEROUS','UNKNOWN')),
	CONSTRAINT ck_case_no_uncalibrated_score CHECK (risk_score IS NULL),
	CONSTRAINT ck_case_mode CHECK (analysis_mode IN ('REAL','RULES_ONLY','MOCK')),
	CONSTRAINT ck_case_entities_object CHECK (jsonb_typeof(entities_masked) = 'object')
)""",
    """CREATE INDEX ix_analysis_case_created_at ON analysis_case (created_at)""",
    """CREATE TABLE module_execution (
	id UUID NOT NULL,
	case_id UUID NOT NULL,
	module VARCHAR(24) NOT NULL,
	status VARCHAR(16) NOT NULL,
	safe_error_code VARCHAR(32),
	PRIMARY KEY (id),
	CONSTRAINT ck_execution_module CHECK (module IN (
        'phishing','scam_assistant','voice_scam','job_scam')),
	CONSTRAINT ck_execution_status CHECK (status IN (
        'SUCCEEDED','PARTIAL','FAILED','NOT_SUPPORTED')),
	CONSTRAINT ck_execution_error CHECK (safe_error_code IS NULL OR
        safe_error_code IN (
        'PROVIDER_UNAVAILABLE','PROVIDER_TIMEOUT','UNSUPPORTED_MODALITY',
        'INVALID_PROVIDER_OUTPUT','BUDGET_EXCEEDED','EXTRACTION_FAILED','NO_SPEECH_DETECTED',
        'QR_UNREADABLE','MODULE_TIMEOUT','MODULE_FAILED','PERSISTENCE_UNAVAILABLE')),
	CONSTRAINT uq_execution_case_module UNIQUE (case_id, module),
	FOREIGN KEY(case_id) REFERENCES analysis_case (id) ON DELETE CASCADE
)""",
    """CREATE INDEX ix_module_execution_case_id ON module_execution (case_id)""",
    """CREATE TABLE signal (
	id UUID NOT NULL,
	case_id UUID NOT NULL,
	module VARCHAR(24) NOT NULL,
	code VARCHAR(80) NOT NULL,
	severity VARCHAR(8) NOT NULL,
	hard BOOLEAN NOT NULL,
	source VARCHAR(16) NOT NULL,
	confidence VARCHAR(8) NOT NULL,
	message_vi TEXT NOT NULL,
	evidence_masked VARCHAR(320) NOT NULL,
	contributors JSONB NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_signal_module CHECK (module IN (
        'phishing','scam_assistant','voice_scam','job_scam')),
	CONSTRAINT ck_signal_severity CHECK (severity IN ('low','medium','high','critical')),
	CONSTRAINT ck_signal_source CHECK (source IN ('rule','model','reputation')),
	CONSTRAINT ck_signal_confidence CHECK (confidence IN ('low','medium','high')),
	CONSTRAINT ck_signal_hard_authority CHECK (NOT hard OR
        (source = 'rule' AND severity IN (
        'high','critical'))),
	CONSTRAINT ck_signal_evidence_length CHECK (char_length(evidence_masked) <= 320),
	CONSTRAINT ck_signal_contributors_array CHECK (jsonb_typeof(contributors) = 'array'),
	FOREIGN KEY(case_id) REFERENCES analysis_case (id) ON DELETE CASCADE
)""",
    """CREATE INDEX ix_signal_case_id ON signal (case_id)""",
)


def upgrade() -> None:
    for statement in UPGRADE_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    # Explicit operator action only: removes metadata. Never run automatically.
    op.drop_table("module_execution")
    op.drop_table("signal")
    op.drop_table("analysis_case")
