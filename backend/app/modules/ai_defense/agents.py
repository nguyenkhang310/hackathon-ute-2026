"""AI Agent Security: rule-mapped proposals, server-side approval, internal-only actions.

- Tools come from a closed backend allowlist (two tools). Parameters are tiny strict
  schemas; any payload (rule mapping today, a model tomorrow) is only a *proposal* and
  goes through ``parse_tool_request`` plus eligibility checks against the server's own
  immutable analysis snapshot. Clients never send risk, owner, tool output or params.
- State: PROPOSED -> APPROVED | REJECTED | EXPIRED. Transitions happen under one lock;
  only one transition wins. Repeating the same decision replays the stored result.
- Approved actions are internal: a checklist shown in-app or a draft the user copies.
  Nothing is sent, fetched, deleted, paid or reported. ``external_effect`` is "NONE".
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from app.modules.ai_defense.events import EventStore, ToolName, iso, new_id, utc_now
from app.modules.ai_defense.policy import redact_text

PROPOSAL_TTL = timedelta(minutes=15)
SNAPSHOT_TTL = timedelta(hours=2)
MAX_SNAPSHOTS = 500
MAX_PROPOSALS = 1_000

RiskLevel = Literal["SAFE", "SUSPICIOUS", "DANGEROUS", "UNKNOWN"]
Category = Literal["PHISHING", "GENERIC_SCAM", "VOICE_SCAM", "JOB_SCAM", "MULTI", "UNKNOWN"]
ProposalStatus = Literal["PROPOSED", "APPROVED", "REJECTED", "EXPIRED"]

_STRICT = ConfigDict(extra="forbid", strict=True, frozen=True)


class AgentError(Exception):
    """Stable, safe error for the HTTP layer (no internal detail)."""

    def __init__(self, code: str, status: int, message_vi: str) -> None:
        super().__init__(code)
        self.code, self.status, self.message_vi = code, status, message_vi


def _not_found() -> AgentError:
    return AgentError("PROPOSAL_NOT_FOUND", 404, "Không tìm thấy đề xuất.")


# ---------------------------------------------------------------- tool allowlist


class ChecklistParams(BaseModel):
    model_config = _STRICT
    checklist_id: Literal["GENERIC_SCAM", "PHISHING", "JOB_SCAM", "GENERAL"]


class DraftParams(BaseModel):
    model_config = _STRICT
    template_id: Literal["TRUSTED_CONTACT_V1"]
    language: Literal["vi"] = "vi"


class ChecklistRequest(BaseModel):
    model_config = _STRICT
    tool: Literal["SHOW_SAFETY_CHECKLIST"]
    params: ChecklistParams


class DraftRequest(BaseModel):
    model_config = _STRICT
    tool: Literal["PREPARE_TRUSTED_CONTACT_DRAFT"]
    params: DraftParams


ToolRequest = Annotated[ChecklistRequest | DraftRequest, Field(discriminator="tool")]
_TOOL_REQUEST: TypeAdapter[ChecklistRequest | DraftRequest] = TypeAdapter(ToolRequest)  # type: ignore[arg-type]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    label_vi: str
    eligible_risks: frozenset[str]
    consequences_vi: str


TOOLS: dict[str, ToolSpec] = {
    "SHOW_SAFETY_CHECKLIST": ToolSpec(
        "SHOW_SAFETY_CHECKLIST",
        "Hiện danh sách kiểm tra an toàn",
        frozenset({"DANGEROUS", "SUSPICIOUS", "UNKNOWN"}),
        "Chỉ hiển thị trong ứng dụng; không gửi dữ liệu ra ngoài, không thay đổi tài khoản.",
    ),
    "PREPARE_TRUSTED_CONTACT_DRAFT": ToolSpec(
        "PREPARE_TRUSTED_CONTACT_DRAFT",
        "Soạn tin nhờ người thân kiểm tra",
        frozenset({"DANGEROUS", "SUSPICIOUS"}),
        "Chỉ tạo bản nháp để bạn tự sao chép; hệ thống không gửi tin, không biết người nhận.",
    ),
}

CHECKLISTS: dict[str, list[str]] = {
    "GENERIC_SCAM": [
        "Không chuyển tiền, không cung cấp mã OTP, mật khẩu hay mã PIN.",
        "Gọi lại tổ chức qua số điện thoại chính thức bạn tự tìm, không dùng số trong tin.",
        "Ngừng trả lời nếu bị hối thúc hoặc đe dọa; hỏi người thân trước khi làm gì.",
        "Nếu đã lộ thông tin, gọi ngay tổng đài ngân hàng để khóa tài khoản/thẻ.",
    ],
    "PHISHING": [
        "Không mở liên kết hoặc nhập thông tin đăng nhập từ tin nhắn này.",
        "Tự gõ địa chỉ trang chính thức hoặc dùng ứng dụng gốc để kiểm tra.",
        "Nếu đã nhập mật khẩu, đổi mật khẩu và bật xác thực hai lớp ngay.",
    ],
    "JOB_SCAM": [
        "Không nộp phí, không nạp tiền để nhận việc hay làm nhiệm vụ.",
        "Kiểm tra công ty qua mã số thuế và kênh tuyển dụng chính thức.",
        "Không gửi ảnh CCCD, OTP hoặc mật khẩu cho người tuyển dụng.",
    ],
    "GENERAL": [
        "Xác minh người gửi qua kênh chính thức trước khi làm theo yêu cầu.",
        "Không chia sẻ OTP, mật khẩu, số thẻ với bất kỳ ai.",
        "Hỏi người thân hoặc tổng đài chính thức nếu còn nghi ngờ.",
    ],
}
_CATEGORY_LABEL = {
    "PHISHING": "liên kết",
    "GENERIC_SCAM": "tin nhắn",
    "VOICE_SCAM": "cuộc gọi",
    "JOB_SCAM": "tin tuyển dụng",
    "MULTI": "nội dung",
    "UNKNOWN": "nội dung",
}
_RISK_LABEL = {"DANGEROUS": "nguy hiểm", "SUSPICIOUS": "đáng ngờ", "UNKNOWN": "chưa rõ"}


def parse_tool_request(raw: object) -> ChecklistRequest | DraftRequest:
    """Gate for any proposed tool payload (rule or model). Unknown tool/field -> error."""
    try:
        if isinstance(raw, (str, bytes)):
            return _TOOL_REQUEST.validate_json(raw, strict=True)
        return _TOOL_REQUEST.validate_python(raw, strict=True)
    except (ValidationError, ValueError):
        raise AgentError(
            "TOOL_NOT_ALLOWED", 422, "Thao tác không nằm trong danh sách cho phép."
        ) from None


# ---------------------------------------------------------------- analysis snapshots


class AnalysisSnapshot(BaseModel):
    """Immutable server copy of the public, already-masked analysis result."""

    model_config = _STRICT
    case_id: str
    risk_level: RiskLevel
    category: Category
    status: str
    analysis_mode: str
    signal_codes: tuple[str, ...] = Field(max_length=10)
    reasons_vi: tuple[str, ...] = Field(max_length=3)
    data_origin: Literal["LIVE", "FIXTURE"]

    @property
    def digest(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode()).hexdigest()[:32]


FIXTURE_CASES: dict[str, AnalysisSnapshot] = {
    "fixture-otp-bank": AnalysisSnapshot(
        case_id="fixture-otp-bank",
        risk_level="DANGEROUS",
        category="GENERIC_SCAM",
        status="ANALYZED",
        analysis_mode="RULES_ONLY",
        signal_codes=("SA_OTP_REQUEST", "SA_AUTHORITY_PRESSURE"),
        reasons_vi=(
            "Tin nhắn yêu cầu cung cấp mã OTP.",
            "Người gửi mạo danh ngân hàng và hối thúc.",
        ),
        data_origin="FIXTURE",
    ),
    "fixture-job-deposit": AnalysisSnapshot(
        case_id="fixture-job-deposit",
        risk_level="SUSPICIOUS",
        category="JOB_SCAM",
        status="ANALYZED",
        analysis_mode="RULES_ONLY",
        signal_codes=("JOB_TASK_TOPUP",),
        reasons_vi=("Tin tuyển dụng yêu cầu nạp tiền trước để nhận nhiệm vụ.",),
        data_origin="FIXTURE",
    ),
    "fixture-unclear-notice": AnalysisSnapshot(
        case_id="fixture-unclear-notice",
        risk_level="UNKNOWN",
        category="UNKNOWN",
        status="NEED_REVIEW",
        analysis_mode="RULES_ONLY",
        signal_codes=(),
        reasons_vi=("Chưa đủ dữ liệu để kết luận.",),
        data_origin="FIXTURE",
    ),
}


class SnapshotStore:
    def __init__(self, clock: Callable[[], datetime] = utc_now) -> None:
        self._items: OrderedDict[str, tuple[str, datetime, AnalysisSnapshot]] = OrderedDict()
        self._lock = threading.Lock()
        self._clock = clock

    def observe(self, owner: str, result: Mapping[str, Any]) -> AnalysisSnapshot | None:
        """Keep only public, masked fields of a validated AnalysisResponse."""
        try:
            snapshot = AnalysisSnapshot(
                case_id=str(result["case_id"]),
                risk_level=result["risk_level"],
                category=result["category"],
                status=str(result["status"]),
                analysis_mode=str(result["analysis_mode"]),
                signal_codes=tuple(
                    str(s["code"])[:80] for s in list(result.get("signals") or [])[:10]
                ),
                reasons_vi=tuple(
                    redact_text(str(r))[0][:240] for r in list(result.get("reasons_vi") or [])[:3]
                ),
                data_origin="LIVE",
            )
        except Exception:
            return None
        with self._lock:
            if snapshot.case_id in self._items:  # Immutable: never overwrite a case.
                return self._items[snapshot.case_id][2]
            self._items[snapshot.case_id] = (owner, self._clock(), snapshot)
            while len(self._items) > MAX_SNAPSHOTS:
                self._items.popitem(last=False)
        return snapshot

    def get(self, owner: str, case_id: str) -> AnalysisSnapshot | None:
        with self._lock:
            item = self._items.get(case_id)
        if item is None or item[0] != owner or self._clock() - item[1] > SNAPSHOT_TTL:
            return None
        return item[2]


# ---------------------------------------------------------------- proposals


class ProposalPreview(BaseModel):
    model_config = _STRICT
    title_vi: str
    items_vi: list[str] = Field(default_factory=list, max_length=8)
    body_vi: str | None = Field(default=None, max_length=600)


class ProposalRationale(BaseModel):
    model_config = _STRICT
    source: Literal["RULE_MAPPING"] = "RULE_MAPPING"
    risk_level: RiskLevel
    category: Category
    signal_codes: list[str]


class ActionResult(BaseModel):
    model_config = _STRICT
    kind: Literal["CHECKLIST", "DRAFT"]
    delivery: Literal["IN_APP_ONLY", "USER_COPY_ONLY"]
    items_vi: list[str] = Field(default_factory=list)
    draft_vi: str | None = None
    sent: Literal[False] = False
    external_effect: Literal["NONE"] = "NONE"


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str
    case_id: str
    correlation_id: str
    tool: ToolName
    tool_label_vi: str
    status: ProposalStatus
    created_at: str
    expires_at: str
    decided_at: str | None = None
    preview: ProposalPreview
    rationale: ProposalRationale
    consequences_vi: str
    data_origin: Literal["LIVE", "FIXTURE"]
    simulated: bool = False
    external_effect: Literal["NONE"] = "NONE"
    case_digest: str
    result: ActionResult | None = None


@dataclass
class _Record:
    owner: str
    proposal: Proposal
    expires: datetime
    params: dict[str, Any] = field(default_factory=dict)


def _checklist_id(category: str) -> str:
    return category if category in {"GENERIC_SCAM", "PHISHING", "JOB_SCAM"} else "GENERAL"


_QUOTED = re.compile(r"[“\"«][^”\"»]{0,400}[”\"»]")


def _headline(reason: str) -> str:
    """Data minimisation + brevity: the sign itself, never quoted message text or law text."""
    text = _QUOTED.sub("", reason)
    text = re.split(r"\s*\(|:\s", text, maxsplit=1)[0]
    text = re.sub(r"\s+", " ", text).strip(" .;,—–-")
    if len(text) > 120:
        text = text[:120].rsplit(" ", 1)[0] + "…"
    return text


def _draft(snapshot: AnalysisSnapshot) -> str:
    signs = [
        h
        for h in dict.fromkeys(_headline(r) for r in snapshot.reasons_vi)
        if h and not h.lower().startswith(("chỉ số rủi ro", "chưa có đủ dữ liệu"))
    ][:2]
    text = (
        f"Mình vừa nhận một {_CATEGORY_LABEL[snapshot.category]} bị đánh giá "
        f"{_RISK_LABEL.get(snapshot.risk_level, 'chưa rõ')}. "
        f"Dấu hiệu: {'; '.join(signs) if signs else 'có điểm bất thường'}. "
        "Bạn xem giúp mình trước khi mình làm gì tiếp nhé? Mình chưa chuyển tiền, "
        "chưa gửi mã OTP hay mật khẩu."
    )
    return redact_text(text)[0][:600]


def _mapped_requests(snapshot: AnalysisSnapshot) -> list[dict[str, Any]]:
    """Deterministic rule mapping from verified result to proposed tool payloads."""
    raw: list[dict[str, Any]] = []
    if snapshot.risk_level in TOOLS["SHOW_SAFETY_CHECKLIST"].eligible_risks:
        raw.append(
            {
                "tool": "SHOW_SAFETY_CHECKLIST",
                "params": {"checklist_id": _checklist_id(snapshot.category)},
            }
        )
    if snapshot.risk_level in TOOLS["PREPARE_TRUSTED_CONTACT_DRAFT"].eligible_risks:
        raw.append(
            {
                "tool": "PREPARE_TRUSTED_CONTACT_DRAFT",
                "params": {"template_id": "TRUSTED_CONTACT_V1", "language": "vi"},
            }
        )
    return raw


def _preview(
    request: ChecklistRequest | DraftRequest, snapshot: AnalysisSnapshot
) -> ProposalPreview:
    if isinstance(request, ChecklistRequest):
        return ProposalPreview(
            title_vi="Danh sách kiểm tra an toàn",
            items_vi=list(CHECKLISTS[request.params.checklist_id]),
        )
    return ProposalPreview(title_vi="Bản nháp gửi người thân", body_vi=_draft(snapshot))


class ProposalService:
    def __init__(
        self,
        events: EventStore,
        snapshots: SnapshotStore,
        *,
        clock: Callable[[], datetime] = utc_now,
        ttl: timedelta = PROPOSAL_TTL,
    ) -> None:
        self.events, self.snapshots = events, snapshots
        self._clock, self._ttl = clock, ttl
        self._items: OrderedDict[str, _Record] = OrderedDict()
        self._lock = threading.Lock()

    # -- helpers
    def _event(self, record: _Record, code: str, status: str, severity: str, **extra: Any) -> None:
        proposal = record.proposal
        self.events.record(
            record.owner,
            source="AI_AGENT",
            event_code=code,
            status=status,
            severity=severity,
            tool=proposal.tool,
            correlation_id=proposal.correlation_id,
            proposal_id=proposal.id,
            data_origin=proposal.data_origin,
            **extra,
        )

    def _expire_locked(self, record: _Record) -> bool:
        if record.proposal.status == "PROPOSED" and self._clock() >= record.expires:
            record.proposal.status = "EXPIRED"
            record.proposal.decided_at = iso(self._clock())
            self._event(record, "AGENT_PROPOSAL_EXPIRED", "EXPIRED", "low")
            return True
        return False

    def _snapshot(
        self, owner: str, case_id: str | None, fixture_id: str | None
    ) -> AnalysisSnapshot:
        if (case_id is None) == (fixture_id is None):
            raise AgentError("INVALID_INPUT", 422, "Cần đúng một case_id hoặc fixture_id.")
        snapshot = (
            FIXTURE_CASES.get(fixture_id or "")
            if fixture_id is not None
            else self.snapshots.get(owner, case_id or "")
        )
        if snapshot is None:
            raise AgentError("CASE_NOT_FOUND", 404, "Không tìm thấy kết quả phân tích của bạn.")
        return snapshot

    # -- public API
    def create(
        self, owner: str, *, case_id: str | None = None, fixture_id: str | None = None
    ) -> tuple[AnalysisSnapshot, list[Proposal]]:
        snapshot = self._snapshot(owner, case_id, fixture_id)
        created: list[Proposal] = []
        with self._lock:
            for raw in _mapped_requests(snapshot):
                request = parse_tool_request(raw)
                if snapshot.risk_level not in TOOLS[request.tool].eligible_risks:
                    continue
                existing = next(
                    (
                        r
                        for r in self._items.values()
                        if r.owner == owner
                        and r.proposal.case_id == snapshot.case_id
                        and r.proposal.tool == request.tool
                        and not self._expire_locked(r)
                        and r.proposal.status != "EXPIRED"
                    ),
                    None,
                )
                if existing is not None:  # Idempotent: one live proposal per case+tool.
                    created.append(existing.proposal.model_copy(deep=True))
                    continue
                now = self._clock()
                spec = TOOLS[request.tool]
                proposal = Proposal(
                    id=new_id("prp"),
                    case_id=snapshot.case_id,
                    correlation_id=snapshot.case_id,
                    tool=request.tool,
                    tool_label_vi=spec.label_vi,
                    status="PROPOSED",
                    created_at=iso(now),
                    expires_at=iso(now + self._ttl),
                    preview=_preview(request, snapshot),
                    rationale=ProposalRationale(
                        risk_level=snapshot.risk_level,
                        category=snapshot.category,
                        signal_codes=list(snapshot.signal_codes),
                    ),
                    consequences_vi=spec.consequences_vi,
                    data_origin=snapshot.data_origin,
                    case_digest=snapshot.digest,
                )
                record = _Record(owner, proposal, now + self._ttl, request.params.model_dump())
                self._items[proposal.id] = record
                while len(self._items) > MAX_PROPOSALS:
                    self._items.popitem(last=False)
                severity = "medium" if snapshot.risk_level == "DANGEROUS" else "low"
                self._event(record, "AGENT_PROPOSAL_CREATED", "PROPOSED", severity)
                created.append(proposal.model_copy(deep=True))
        return snapshot, created

    def list(self, owner: str, status: str | None = None) -> list[Proposal]:
        with self._lock:
            records = [r for r in self._items.values() if r.owner == owner]
            for record in records:
                self._expire_locked(record)
            return [
                r.proposal.model_copy(deep=True)
                for r in reversed(records)
                if status is None or r.proposal.status == status
            ]

    def get(self, owner: str, proposal_id: str) -> Proposal:
        with self._lock:
            record = self._items.get(proposal_id)
            if record is None or record.owner != owner:
                raise _not_found()
            self._expire_locked(record)
            return record.proposal.model_copy(deep=True)

    def decide(self, owner: str, proposal_id: str, decision: str) -> tuple[Proposal, bool]:
        """Return (proposal, replayed). Exactly one transition per proposal wins."""
        if decision not in {"APPROVE", "REJECT"}:
            raise AgentError("INVALID_INPUT", 422, "Quyết định không hợp lệ.")
        target = "APPROVED" if decision == "APPROVE" else "REJECTED"
        with self._lock:
            record = self._items.get(proposal_id)
            if record is None or record.owner != owner:
                self.events.record(
                    owner,
                    source="AI_AGENT",
                    event_code="AGENT_DECISION_DENIED",
                    status="DENIED",
                    severity="medium",
                    deny_reason="PROPOSAL_NOT_FOUND",
                    data_origin="LIVE",
                )
                raise _not_found()
            proposal = record.proposal
            self._expire_locked(record)
            if proposal.status == target:
                return proposal.model_copy(deep=True), True
            if proposal.status == "EXPIRED":
                self._event(
                    record,
                    "AGENT_DECISION_DENIED",
                    "DENIED",
                    "medium",
                    deny_reason="PROPOSAL_EXPIRED",
                )
                raise AgentError("PROPOSAL_EXPIRED", 409, "Đề xuất đã hết hạn, hãy tạo lại.")
            if proposal.status != "PROPOSED":
                self._event(
                    record,
                    "AGENT_DECISION_DENIED",
                    "DENIED",
                    "medium",
                    deny_reason="PROPOSAL_ALREADY_DECIDED",
                )
                raise AgentError(
                    "PROPOSAL_ALREADY_DECIDED", 409, "Đề xuất đã được quyết định trước đó."
                )
            if target == "APPROVED":
                result = self._execute_locked(record)
                proposal.result = result
            proposal.status = target  # type: ignore[assignment]
            proposal.decided_at = iso(self._clock())
            if target == "APPROVED":
                self._event(record, "AGENT_PROPOSAL_APPROVED", "APPROVED", "low")
                self._event(record, "AGENT_ACTION_EXECUTED", "EXECUTED", "low")
            else:
                self._event(record, "AGENT_PROPOSAL_REJECTED", "REJECTED", "low")
            return proposal.model_copy(deep=True), False

    def _execute_locked(self, record: _Record) -> ActionResult:
        """Re-check allowlist, schema and the immutable case before an internal action."""
        proposal = record.proposal
        try:
            request = parse_tool_request({"tool": proposal.tool, "params": record.params})
        except AgentError:
            self._event(
                record, "AGENT_DECISION_DENIED", "DENIED", "high", deny_reason="TOOL_NOT_ALLOWED"
            )
            raise
        if proposal.data_origin == "FIXTURE":
            snapshot = FIXTURE_CASES.get(proposal.case_id)
        else:
            snapshot = self.snapshots.get(record.owner, proposal.case_id)
        if snapshot is not None and snapshot.digest != proposal.case_digest:
            self._event(
                record, "AGENT_DECISION_DENIED", "DENIED", "high", deny_reason="CASE_CHANGED"
            )
            raise AgentError("CASE_CHANGED", 409, "Kết quả phân tích gốc đã thay đổi.")
        if snapshot is not None and snapshot.risk_level not in TOOLS[request.tool].eligible_risks:
            self._event(
                record, "AGENT_DECISION_DENIED", "DENIED", "high", deny_reason="TOOL_NOT_ALLOWED"
            )
            raise AgentError("TOOL_NOT_ALLOWED", 422, "Thao tác không còn phù hợp với kết quả.")
        if isinstance(request, ChecklistRequest):
            return ActionResult(
                kind="CHECKLIST",
                delivery="IN_APP_ONLY",
                items_vi=list(CHECKLISTS[request.params.checklist_id]),
            )
        return ActionResult(
            kind="DRAFT", delivery="USER_COPY_ONLY", draft_vi=proposal.preview.body_vi
        )
