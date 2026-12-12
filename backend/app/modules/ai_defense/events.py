"""Security events: closed schema, redacted before the sink, scoped per principal.

The schema has no free-text field from users or providers: only opaque IDs, UTC
timestamps, enumerated codes and small integers. ``summary_vi`` is rendered by the
server from fixed templates and is for display only; permissions never read it.
Storage is an in-memory ring buffer for one process (labelled IN_MEMORY_PROCESS).
"""

from __future__ import annotations

import builtins
import secrets
import threading
from collections import deque
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.ai_defense.policy import MEDIA_TASKS, POLICY_VERSION, REASONS, TASKS

STORAGE = "IN_MEMORY_PROCESS"
MAX_EVENTS = 2_000

EventSource = Literal["LLM_GATEWAY", "AI_AGENT"]
EventCode = Literal[
    "GATEWAY_INPUT_DECISION",
    "GATEWAY_OUTPUT_DECISION",
    "GATEWAY_PROVIDER_ERROR",
    "GATEWAY_MEDIA_FORWARDED",
    "RESPONSE_GUARD_DECISION",
    "AGENT_PROPOSAL_CREATED",
    "AGENT_PROPOSAL_APPROVED",
    "AGENT_PROPOSAL_REJECTED",
    "AGENT_PROPOSAL_EXPIRED",
    "AGENT_ACTION_EXECUTED",
    "AGENT_DECISION_DENIED",
]
EventStatus = Literal[
    "ALLOWED",
    "REDACTED",
    "FLAGGED",
    "BLOCKED",
    "ERROR",
    "PROPOSED",
    "APPROVED",
    "REJECTED",
    "EXPIRED",
    "EXECUTED",
    "DENIED",
]
Severity = Literal["high", "medium", "low"]
DataOrigin = Literal["LIVE", "DEMO", "FIXTURE"]
ErrorCodeLiteral = Literal[
    "PROVIDER_UNAVAILABLE",
    "PROVIDER_TIMEOUT",
    "INVALID_PROVIDER_OUTPUT",
    "BUDGET_EXCEEDED",
    "UNSUPPORTED_MODALITY",
    "EXTRACTION_FAILED",
    "CANCELLED",
    "POLICY_BLOCKED",
]
DenyReason = Literal[
    "PROPOSAL_NOT_FOUND",
    "PROPOSAL_EXPIRED",
    "PROPOSAL_ALREADY_DECIDED",
    "TOOL_NOT_ALLOWED",
    "CASE_CHANGED",
]
ToolName = Literal["SHOW_SAFETY_CHECKLIST", "PREPARE_TRUSTED_CONTACT_DRAFT"]

_ID = r"^[a-z]{3}_[0-9a-f]{24}$"
_CASE = (
    r"^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"|fixture-[a-z0-9-]{3,48}|demo-[0-9a-f]{24})$"
)
KNOWN_TASKS = frozenset({*TASKS, *MEDIA_TASKS, "analysis_response", "UNREGISTERED"})


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(12)}"


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class SecurityEvent(BaseModel):
    """Public event shape (also the sink schema). ``extra`` fields are rejected."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=_ID)
    occurred_at: str
    source: EventSource
    event_code: EventCode
    status: EventStatus
    severity: Severity
    decision: Literal["ALLOW", "REDACT", "FLAG", "BLOCK"] | None = None
    stage: Literal["input", "output"] | None = None
    reasons: list[str] = Field(default_factory=list, max_length=12)
    task: str | None = None
    tool: ToolName | None = None
    error_code: ErrorCodeLiteral | None = None
    deny_reason: DenyReason | None = None
    policy_version: str = POLICY_VERSION
    correlation_id: str | None = Field(default=None, pattern=_CASE)
    gateway_call_id: str | None = Field(default=None, pattern=_ID)
    proposal_id: str | None = Field(default=None, pattern=_ID)
    latency_ms: int | None = Field(default=None, ge=0, le=600_000)
    provider_called: bool | None = None
    data_origin: DataOrigin
    summary_vi: str = Field(max_length=160)

    @field_validator("reasons")
    @classmethod
    def known_reasons(cls, value: list[str]) -> list[str]:
        if any(reason not in REASONS for reason in value):
            raise ValueError("unknown reason code")
        return value

    @field_validator("task")
    @classmethod
    def known_task(cls, value: str | None) -> str | None:
        if value is not None and value not in KNOWN_TASKS:
            raise ValueError("unknown task")
        return value


_DECISION_STATUS = {"ALLOW": "ALLOWED", "REDACT": "REDACTED", "FLAG": "FLAGGED", "BLOCK": "BLOCKED"}
_DECISION_SEVERITY = {"ALLOW": "low", "REDACT": "medium", "FLAG": "medium", "BLOCK": "high"}
_SUMMARY = {
    "GATEWAY_INPUT_DECISION": "Gateway kiểm tra đầu vào: {status}",
    "GATEWAY_OUTPUT_DECISION": "Gateway kiểm tra đầu ra: {status}",
    "GATEWAY_PROVIDER_ERROR": "Dịch vụ AI lỗi ({error}); dùng kết quả rule đã xác minh",
    "GATEWAY_MEDIA_FORWARDED": "Gửi ảnh/âm thanh/URL tới AI theo quyền máy chủ",
    "RESPONSE_GUARD_DECISION": "Lọc kết quả trước khi trả về web/app: {status}",
    "AGENT_PROPOSAL_CREATED": "Agent đề xuất thao tác an toàn, chờ người dùng duyệt",
    "AGENT_PROPOSAL_APPROVED": "Người dùng đã duyệt đề xuất",
    "AGENT_PROPOSAL_REJECTED": "Người dùng đã từ chối đề xuất",
    "AGENT_PROPOSAL_EXPIRED": "Đề xuất hết hạn, không thể thực hiện",
    "AGENT_ACTION_EXECUTED": "Đã thực hiện thao tác nội bộ (không gửi ra ngoài)",
    "AGENT_DECISION_DENIED": "Từ chối quyết định không hợp lệ ({deny})",
}
_STATUS_VI = {
    "ALLOWED": "cho phép",
    "REDACTED": "đã che dữ liệu",
    "FLAGGED": "gắn cờ",
    "BLOCKED": "đã chặn",
}


def decision_status(decision: str) -> EventStatus:
    return _DECISION_STATUS[decision]  # type: ignore[return-value]


def decision_severity(decision: str) -> Severity:
    return _DECISION_SEVERITY[decision]  # type: ignore[return-value]


def summary_for(code: str, status: str, error: str | None, deny: str | None) -> str:
    return _SUMMARY[code].format(
        status=_STATUS_VI.get(status, status.lower()), error=error or "", deny=deny or ""
    )[:160]


class EventStore:
    """Bounded per-process sink. Every read is filtered by the owner subject."""

    def __init__(self, max_events: int = MAX_EVENTS) -> None:
        self._items: deque[tuple[str, datetime, SecurityEvent]] = deque(maxlen=max_events)
        self._lock = threading.Lock()

    def record(self, owner: str, **fields: object) -> SecurityEvent | None:
        """Validate and append; a logging failure never breaks the protected flow."""
        try:
            moment = utc_now()
            code = str(fields["event_code"])
            status = str(fields["status"])
            fields.setdefault(
                "summary_vi",
                summary_for(
                    code,
                    status,
                    str(fields["error_code"]) if fields.get("error_code") else None,
                    str(fields["deny_reason"]) if fields.get("deny_reason") else None,
                ),
            )
            event = SecurityEvent(id=new_id("evt"), occurred_at=iso(moment), **fields)  # type: ignore[arg-type,unused-ignore]
        except Exception:
            return None
        with self._lock:
            self._items.append((owner, moment, event))
        return event

    def _owned(self, owner: str) -> list[tuple[datetime, SecurityEvent]]:
        with self._lock:
            return [(moment, event) for o, moment, event in self._items if o == owner]

    def list(
        self,
        owner: str,
        *,
        source: str | None = None,
        status: str | None = None,
        correlation_id: str | None = None,
        proposal_id: str | None = None,
        limit: int = 50,
    ) -> tuple[list[SecurityEvent], int]:
        matched = [
            event
            for _, event in reversed(self._owned(owner))
            if (source is None or event.source == source)
            and (status is None or event.status == status)
            and (correlation_id is None or event.correlation_id == correlation_id)
            and (proposal_id is None or event.proposal_id == proposal_id)
        ]
        return matched[:limit], len(matched)

    def window(self, owner: str, hours: int = 24) -> builtins.list[tuple[datetime, SecurityEvent]]:
        since = utc_now() - timedelta(hours=hours)
        return [(m, e) for m, e in self._owned(owner) if m >= since]

    def all_for_tests(self) -> Iterable[SecurityEvent]:
        with self._lock:
            return [event for _, _, event in self._items]
