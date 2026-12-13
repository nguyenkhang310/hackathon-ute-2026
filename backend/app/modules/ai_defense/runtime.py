"""Per-app AI Defense state: principal resolution, stores, gateway scope, overview stats.

AUTH BLOCKER: the repo has no authentication yet. The backend only serves
localhost (TrustedHostMiddleware), so the default resolver maps every request to one
local demo subject. Ownership is still enforced on every read/transition in the
services; a real deployment must replace ``principal_resolver`` with the shared auth
(Long) before exposing these routes or real user data.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.modules.ai_defense.agents import ProposalService, SnapshotStore
from app.modules.ai_defense.events import STORAGE, EventStore, SecurityEvent, iso, utc_now
from app.modules.ai_defense.gateway import GatewayScope, guard_provider
from app.modules.ai_defense.policy import (
    DECISION_ORDER,
    INJECTION_REASONS,
    POLICY_VERSION,
    REDACTION_REASONS,
    redact_response,
)

LOCAL_SUBJECT = "local-demo"


@dataclass(frozen=True)
class Principal:
    subject: str
    role: str = "user"
    authenticated: bool = False  # True only once real shared auth provides it.


def local_principal(_: object) -> Principal | None:
    return Principal(LOCAL_SUBJECT)


POLICIES: list[dict[str, Any]] = [
    {
        "id": "task_allowlist",
        "label_vi": "Chỉ nhận tác vụ đã đăng ký",
        "enforcement": "BLOCK",
        "enabled": True,
        "editable": False,
    },
    {
        "id": "prompt_injection",
        "label_vi": "Chống Prompt Injection",
        "enforcement": "BLOCK_INSTRUCTION_FLAG_DATA",
        "enabled": True,
        "editable": False,
    },
    {
        "id": "pii_secret_redaction",
        "label_vi": "Che dữ liệu cá nhân và khóa bí mật",
        "enforcement": "REDACT",
        "enabled": True,
        "editable": False,
    },
    {
        "id": "output_validation",
        "label_vi": "Kiểm tra đầu ra theo schema",
        "enforcement": "BLOCK",
        "enabled": True,
        "editable": False,
    },
    {
        "id": "media_text_inspection",
        "label_vi": "Soát chữ đọc từ ảnh, ghi âm và trang web",
        "enforcement": "REDACT_FLAG",
        "enabled": True,
        "editable": False,
    },
    {
        "id": "response_guard",
        "label_vi": "Lọc kết quả trước khi trả về web, app, extension, Telegram",
        "enforcement": "REDACT",
        "enabled": True,
        "editable": False,
    },
    {
        "id": "rate_limit",
        "label_vi": "Giới hạn tần suất (20 yêu cầu/phút/máy, mỗi tiến trình)",
        "enforcement": "BLOCK",
        "enabled": True,
        "editable": False,
    },
]

UNITS = {
    "gateway_calls": "Số lượt gọi qua Gateway (đếm gateway_call_id duy nhất)",
    "blocked_calls": "Lượt gọi có ít nhất một quyết định BLOCK (input hoặc output)",
    "injection_blocked_calls": "Lượt gọi bị chặn vì prompt injection",
    "injection_flagged_calls": "Lượt gọi gắn cờ prompt injection trong dữ liệu không đáng tin",
    "redacted_calls": "Lượt gọi có dữ liệu cá nhân/khóa bí mật bị che",
    "flagged_output_calls": "Lượt gọi có đầu ra bị gắn cờ hoặc chặn",
    "provider_error_calls": "Lượt gọi provider lỗi/hết thời gian/hết ngân sách",
    "decisions": "Số quyết định policy (mỗi lượt gọi có tối đa 2: input và output)",
    "events": "Số sự kiện Gateway đã ghi trong cửa sổ",
}


@dataclass
class AIDefenseRuntime:
    events: EventStore = field(default_factory=EventStore)
    snapshots: SnapshotStore = field(default_factory=SnapshotStore)
    principal_resolver: Callable[[Any], Principal | None] = local_principal
    clock: Callable[[], datetime] = utc_now
    proposals: ProposalService = field(init=False)

    def __post_init__(self) -> None:
        self.proposals = ProposalService(self.events, self.snapshots, clock=self.clock)

    def principal(self, request: Any) -> Principal | None:
        try:
            return self.principal_resolver(request)
        except Exception:
            return None

    def guard(self, provider: Any, request: Any) -> Any:
        """Wrap the shared provider for one analysis request (LIVE events)."""
        principal = self.principal(request)
        if principal is None:
            return provider
        return guard_provider(provider, GatewayScope(principal.subject, self.events, "LIVE"))

    def egress(self, request: Any, result: dict[str, Any]) -> dict[str, Any]:
        """Last policy check on a response before web, app, extension or Telegram get it.

        Every string is scanned for credentials and canaries, whatever produced it
        (rules, OCR, speech-to-text, model). Only a redaction is logged, so normal
        traffic does not flood the security log.
        """
        clean, redactions = redact_response(result)
        if not redactions:
            return result
        principal = self.principal(request)
        case_id = result.get("case_id")
        if principal is not None:
            self.events.record(
                principal.subject,
                source="LLM_GATEWAY",
                event_code="RESPONSE_GUARD_DECISION",
                status="REDACTED",
                severity="medium",
                decision="REDACT",
                stage="output",
                reasons=["RESPONSE_SECRET_REDACTED"],
                task="analysis_response",
                correlation_id=case_id if isinstance(case_id, str) else None,
                data_origin="LIVE",
            )
        return clean  # type: ignore[no-any-return]

    def observe(self, request: Any, result: dict[str, Any]) -> None:
        principal = self.principal(request)
        if principal is not None:
            self.snapshots.observe(principal.subject, result)

    def overview(self, owner: str, hours: int = 24) -> dict[str, Any]:
        now = self.clock()
        # One window for stats AND buckets: the last `hours` clock hours, hour-aligned,
        # so the bars always add up to the totals shown above them.
        start_hour = (now - timedelta(hours=hours - 1)).replace(minute=0, second=0, microsecond=0)
        items = [
            (m, e)
            for m, e in self.events.window(owner, hours)
            if e.source == "LLM_GATEWAY" and m >= start_hour
        ]
        calls: dict[str, dict[str, Any]] = {}
        decisions = {"ALLOW": 0, "REDACT": 0, "FLAG": 0, "BLOCK": 0}
        for moment, event in items:
            if event.decision is not None:
                decisions[event.decision] += 1
            if event.gateway_call_id is None:
                continue
            call = calls.setdefault(
                event.gateway_call_id,
                {
                    "gateway_call_id": event.gateway_call_id,
                    "correlation_id": event.correlation_id,
                    "occurred_at": event.occurred_at,
                    "moment": moment,
                    "task": event.task,
                    "decision": "ALLOW",
                    "stage": event.stage,
                    "reasons": [],
                    "latency_ms": event.latency_ms,
                    "provider_called": False,
                    "error_code": None,
                    "data_origin": event.data_origin,
                    "_events": [],
                },
            )
            call["_events"].append(event)
            if (
                event.decision
                and DECISION_ORDER[event.decision] >= DECISION_ORDER[call["decision"]]
            ):
                if DECISION_ORDER[event.decision] > DECISION_ORDER[call["decision"]]:
                    call["stage"] = event.stage
                call["decision"] = event.decision
            call["reasons"] = list(dict.fromkeys([*call["reasons"], *event.reasons]))
            call["provider_called"] = bool(call["provider_called"] or event.provider_called)
            if event.latency_ms is not None:
                call["latency_ms"] = max(call["latency_ms"] or 0, event.latency_ms)
            if event.error_code is not None:
                call["error_code"] = event.error_code

        def count(predicate: Callable[[dict[str, Any], list[SecurityEvent]], bool]) -> int:
            return sum(1 for c in calls.values() if predicate(c, c["_events"]))

        stats = {
            "gateway_calls": len(calls),
            "blocked_calls": count(lambda c, _: c["decision"] == "BLOCK"),
            "injection_blocked_calls": count(
                lambda _, es: any(
                    e.decision == "BLOCK" and INJECTION_REASONS & set(e.reasons) for e in es
                )
            ),
            "injection_flagged_calls": count(
                lambda _, es: any(
                    e.decision == "FLAG" and INJECTION_REASONS & set(e.reasons) for e in es
                )
            ),
            "redacted_calls": count(lambda c, _: bool(REDACTION_REASONS & set(c["reasons"]))),
            "flagged_output_calls": count(
                lambda _, es: any(
                    e.stage == "output" and e.decision in {"FLAG", "BLOCK"} for e in es
                )
            ),
            "provider_error_calls": count(lambda c, _: c["error_code"] is not None),
            "decisions": decisions,
            "events": len(items),
        }
        hourly = []
        for i in range(hours):
            begin = start_hour + timedelta(hours=i)
            end = begin + timedelta(hours=1)
            bucket = [c for c in calls.values() if begin <= c["moment"] < end]
            hourly.append(
                {
                    "hour_start": iso(begin),
                    "calls": len(bucket),
                    "blocked_calls": sum(1 for c in bucket if c["decision"] == "BLOCK"),
                }
            )
        recent = sorted(calls.values(), key=lambda c: c["moment"], reverse=True)[:20]
        return {
            "window_hours": hours,
            "generated_at": iso(now),
            "policy_version": POLICY_VERSION,
            "storage": STORAGE,
            "empty": not calls,
            "stats": stats,
            "units": UNITS,
            "hourly": hourly,
            "recent": [
                {k: v for k, v in c.items() if not k.startswith("_") and k != "moment"}
                for c in recent
            ],
            "policies": POLICIES,
        }
