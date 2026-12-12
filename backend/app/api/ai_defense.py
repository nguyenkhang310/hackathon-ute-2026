"""HTTP boundary for AI Defense (Nhánh 1): Gateway overview/inspect, agent proposals, logs.

Owner: Trung Khang (new file; mounted by the shared entrypoint). Error envelope and
prefix follow ``/api/v1`` conventions: ``{"error": {"code", "message_vi"}}``.
"""

from __future__ import annotations

import asyncio
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.modules.ai_defense.agents import AgentError
from app.modules.ai_defense.events import STORAGE, decision_severity, decision_status, new_id
from app.modules.ai_defense.gateway import GatewayBlocked, GatewayProvider, GatewayScope
from app.modules.ai_defense.policy import POLICY_VERSION, TASKS, inspect_input
from app.modules.ai_defense.runtime import AIDefenseRuntime, Principal
from app.services.context import AnalysisBudget, AnalysisContext, AnalysisFailure
from app.services.preprocessing.privacy import mask_text
from app.services.preprocessing.text import extract_entities

router = APIRouter(prefix="/api/v1/ai-defense")

_STRICT = ConfigDict(extra="forbid", strict=True)
ProposalId = Annotated[str, Path(pattern=r"^prp_[0-9a-f]{24}$")]


def _fail(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message_vi": message})


def _runtime(request: Request) -> AIDefenseRuntime:
    runtime = getattr(request.app.state, "ai_defense", None)
    if not isinstance(runtime, AIDefenseRuntime):
        raise _fail(503, "AI_DEFENSE_UNAVAILABLE", "Chức năng AI Defense chưa được bật.")
    return runtime


def _principal(request: Request, runtime: AIDefenseRuntime) -> Principal:
    principal = runtime.principal(request)
    if principal is None:
        raise _fail(401, "AUTH_REQUIRED", "Cần đăng nhập để dùng chức năng này.")
    return principal


def _agent_error(exc: AgentError) -> HTTPException:
    return _fail(exc.status, exc.code, exc.message_vi)


# ------------------------------------------------------------------ gateway


@router.get("/gateway/overview")
async def gateway_overview(
    request: Request, window_hours: Annotated[int, Query(ge=1, le=24)] = 24
) -> dict[str, Any]:
    runtime = _runtime(request)
    principal = _principal(request, runtime)
    return runtime.overview(principal.subject, window_hours)


class InspectRequest(BaseModel):
    model_config = _STRICT
    task: str = Field(min_length=1, max_length=64, pattern=r"^[a-z_]+$")
    text: str = Field(min_length=1, max_length=4_000, repr=False)
    call_provider: bool = False


class DemoExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reasons_vi: list[Annotated[str, Field(max_length=240)]] = Field(max_length=3)
    recommendations_vi: list[Annotated[str, Field(max_length=240)]] = Field(max_length=3)


@router.post("/gateway/inspect")
async def gateway_inspect(request: Request, body: InspectRequest) -> dict[str, Any]:
    """Internal demo of the same policy. Default is inspect-only (provider not called)."""
    runtime = _runtime(request)
    principal = _principal(request, runtime)
    if body.call_provider and body.task != "explain_evidence":
        raise _fail(422, "INVALID_INPUT", "Chỉ tác vụ explain_evidence được gọi AI thật.")
    correlation = f"demo-{secrets.token_hex(12)}"
    verdict = inspect_input(body.task, body.text, require_forwardable=False)
    provider_info: dict[str, Any] = {
        "requested": body.call_provider,
        "called": False,
        "status": "NOT_REQUESTED",
        "error_code": None,
        "output_preview": None,
    }
    state = request.app.state
    provider = getattr(state, "provider", None)
    use_provider = (
        body.call_provider
        and provider is not None
        and bool(getattr(state, "external_ai_allowed", False))
    )
    if use_provider:
        scope = GatewayScope(principal.subject, runtime.events, "DEMO")
        context = AnalysisContext(
            mask_text=mask_text,
            extract_entities=extract_entities,
            provider=GatewayProvider(provider, scope),
            analysis_mode=getattr(provider, "analysis_mode", "REAL"),
            external_ai_allowed=True,
            budget=AnalysisBudget(max_calls=1),
            request_id=correlation,
        )
        try:
            async with asyncio.timeout(20):
                output = await context.provider.analyze_structured(  # type: ignore[union-attr]
                    "explain_evidence", body.text, DemoExplanation, context
                )
            preview = DemoExplanation.model_validate(
                output.model_dump() if isinstance(output, BaseModel) else output
            )
            provider_info.update(
                called=True, status="SUCCEEDED", output_preview=preview.model_dump()
            )
        except GatewayBlocked as blocked:
            stage_output = blocked.code == "INVALID_PROVIDER_OUTPUT"
            provider_info.update(
                called=stage_output,
                status="BLOCKED_OUTPUT" if stage_output else "BLOCKED_BEFORE_PROVIDER",
                error_code=blocked.code if stage_output else None,
            )
        except AnalysisFailure as failure:
            provider_info.update(called=True, status="ERROR", error_code=failure.code)
        except TimeoutError:
            provider_info.update(called=True, status="ERROR", error_code="PROVIDER_TIMEOUT")
    else:
        if body.call_provider:
            provider_info["status"] = "NOT_CONFIGURED"
        runtime.events.record(
            principal.subject,
            source="LLM_GATEWAY",
            event_code="GATEWAY_INPUT_DECISION",
            status=decision_status(verdict.decision),
            severity=decision_severity(verdict.decision),
            decision=verdict.decision,
            stage="input",
            reasons=list(verdict.reasons),
            task=verdict.task,
            correlation_id=correlation,
            gateway_call_id=new_id("gwc"),
            provider_called=False,
            latency_ms=0,
            data_origin="DEMO",
        )
    events, _ = runtime.events.list(principal.subject, correlation_id=correlation, limit=10)
    call_id = next((e.gateway_call_id for e in events if e.gateway_call_id), None)
    return {
        "gateway_call_id": call_id,
        "correlation_id": correlation,
        "task": verdict.task,
        "task_label_vi": TASKS[verdict.task].label_vi if verdict.task in TASKS else None,
        "decision": verdict.decision,
        "stage": "input",
        "reasons": list(verdict.reasons),
        "redacted_preview": None if verdict.blocked else verdict.forwarded[:500],
        "provider": provider_info,
        "data_origin": "DEMO",
        "policy_version": POLICY_VERSION,
    }


# ------------------------------------------------------------------ security events


@router.get("/events")
async def list_events(
    request: Request,
    source: Literal["LLM_GATEWAY", "AI_AGENT"] | None = None,
    status: Annotated[str | None, Query(pattern=r"^[A-Z_]{3,16}$")] = None,
    correlation_id: Annotated[str | None, Query(max_length=64)] = None,
    proposal_id: Annotated[str | None, Query(pattern=r"^prp_[0-9a-f]{24}$")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict[str, Any]:
    runtime = _runtime(request)
    principal = _principal(request, runtime)
    items, total = runtime.events.list(
        principal.subject,
        source=source,
        status=status,
        correlation_id=correlation_id,
        proposal_id=proposal_id,
        limit=limit,
    )
    return {
        "items": [e.model_dump() for e in items],
        "total_matched": total,
        "limit": limit,
        "storage": STORAGE,
    }


# ------------------------------------------------------------------ agent proposals


class CreateProposals(BaseModel):
    model_config = _STRICT
    case_id: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    )
    fixture_id: (
        Literal["fixture-otp-bank", "fixture-job-deposit", "fixture-unclear-notice"] | None
    ) = None


class DecisionRequest(BaseModel):
    model_config = _STRICT
    decision: Literal["APPROVE", "REJECT"]


@router.post("/proposals")
async def create_proposals(request: Request, body: CreateProposals) -> dict[str, Any]:
    runtime = _runtime(request)
    principal = _principal(request, runtime)
    try:
        snapshot, proposals = runtime.proposals.create(
            principal.subject, case_id=body.case_id, fixture_id=body.fixture_id
        )
    except AgentError as exc:
        raise _agent_error(exc) from None
    return {
        "case": {
            "case_id": snapshot.case_id,
            "risk_level": snapshot.risk_level,
            "category": snapshot.category,
            "data_origin": snapshot.data_origin,
        },
        "items": [p.model_dump() for p in proposals],
        "reason_code": None if proposals else "NO_ELIGIBLE_ACTION",
    }


@router.get("/proposals")
async def list_proposals(
    request: Request,
    status: Literal["PROPOSED", "APPROVED", "REJECTED", "EXPIRED"] | None = None,
) -> dict[str, Any]:
    runtime = _runtime(request)
    principal = _principal(request, runtime)
    items = runtime.proposals.list(principal.subject, status)
    return {"items": [p.model_dump() for p in items], "storage": STORAGE}


@router.get("/proposals/{proposal_id}")
async def get_proposal(request: Request, proposal_id: ProposalId) -> dict[str, Any]:
    runtime = _runtime(request)
    principal = _principal(request, runtime)
    try:
        return runtime.proposals.get(principal.subject, proposal_id).model_dump()
    except AgentError as exc:
        raise _agent_error(exc) from None


@router.post("/proposals/{proposal_id}/decision")
async def decide_proposal(
    request: Request, proposal_id: ProposalId, body: DecisionRequest
) -> dict[str, Any]:
    runtime = _runtime(request)
    principal = _principal(request, runtime)
    try:
        proposal, replayed = runtime.proposals.decide(principal.subject, proposal_id, body.decision)
    except AgentError as exc:
        raise _agent_error(exc) from None
    return {"proposal": proposal.model_dump(), "replayed": replayed}
