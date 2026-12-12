"""Agent proposals: allowlist, server-side ownership, TTL, idempotency, single winner."""

import asyncio
import threading
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.ai_defense.agents import (
    AgentError,
    ProposalService,
    SnapshotStore,
    parse_tool_request,
)
from app.modules.ai_defense.events import EventStore

CASE = "3f1c2a4e-5b6d-4e7f-8a9b-0c1d2e3f4a5b"


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)

    def __call__(self):
        return self.now


def result(risk="DANGEROUS", category="GENERIC_SCAM", case_id=CASE):
    return {
        "case_id": case_id,
        "risk_level": risk,
        "category": category,
        "status": "ANALYZED",
        "analysis_mode": "RULES_ONLY",
        "signals": [{"code": "SA_OTP_REQUEST"}, {"code": "SA_AUTHORITY_PRESSURE"}],
        "reasons_vi": ["Tin nhắn yêu cầu mã OTP, gọi 0901234567."],
    }


def service(clock=None):
    clock = clock or Clock()
    events = EventStore()
    snapshots = SnapshotStore(clock=clock)
    return ProposalService(events, snapshots, clock=clock), snapshots, events, clock


def codes(events, owner="alice"):
    items, _ = events.list(owner, limit=200)
    return [e.event_code for e in reversed(items)]


def test_dangerous_case_creates_two_allowlisted_proposals_with_preview():
    svc, snaps, events, _ = service()
    snaps.observe("alice", result())
    snapshot, proposals = svc.create("alice", case_id=CASE)
    assert {p.tool for p in proposals} == {"SHOW_SAFETY_CHECKLIST", "PREPARE_TRUSTED_CONTACT_DRAFT"}
    assert all(p.status == "PROPOSED" and p.correlation_id == CASE for p in proposals)
    assert all(p.external_effect == "NONE" and p.consequences_vi for p in proposals)
    draft = next(p for p in proposals if p.tool == "PREPARE_TRUSTED_CONTACT_DRAFT")
    assert draft.preview.body_vi and "0901234567" not in draft.preview.body_vi
    assert codes(events) == ["AGENT_PROPOSAL_CREATED"] * 2
    assert snapshot.signal_codes == ("SA_OTP_REQUEST", "SA_AUTHORITY_PRESSURE")


@pytest.mark.parametrize(
    "risk, expected",
    [
        ("SUSPICIOUS", {"SHOW_SAFETY_CHECKLIST", "PREPARE_TRUSTED_CONTACT_DRAFT"}),
        ("UNKNOWN", {"SHOW_SAFETY_CHECKLIST"}),
        ("SAFE", set()),
    ],
)
def test_rule_mapping_by_risk(risk, expected):
    svc, snaps, _, _ = service()
    snaps.observe("alice", result(risk=risk))
    _, proposals = svc.create("alice", case_id=CASE)
    assert {p.tool for p in proposals} == expected


def test_create_is_idempotent_per_case_and_tool():
    svc, snaps, events, _ = service()
    snaps.observe("alice", result())
    _, first = svc.create("alice", case_id=CASE)
    _, second = svc.create("alice", case_id=CASE)
    assert [p.id for p in first] == [p.id for p in second]
    assert codes(events).count("AGENT_PROPOSAL_CREATED") == 2


def test_approve_runs_internal_action_and_audits():
    svc, snaps, events, _ = service()
    snaps.observe("alice", result())
    _, proposals = svc.create("alice", case_id=CASE)
    draft = next(p for p in proposals if p.tool == "PREPARE_TRUSTED_CONTACT_DRAFT")
    approved, replayed = svc.decide("alice", draft.id, "APPROVE")
    assert not replayed and approved.status == "APPROVED" and approved.decided_at
    assert approved.result.kind == "DRAFT" and approved.result.delivery == "USER_COPY_ONLY"
    assert approved.result.sent is False and approved.result.external_effect == "NONE"
    assert codes(events)[-2:] == ["AGENT_PROPOSAL_APPROVED", "AGENT_ACTION_EXECUTED"]
    again, replayed = svc.decide("alice", draft.id, "APPROVE")
    assert replayed and again.result == approved.result
    assert codes(events).count("AGENT_ACTION_EXECUTED") == 1  # replay does not re-execute


def test_reject_then_approve_conflicts():
    svc, snaps, events, _ = service()
    snaps.observe("alice", result())
    _, proposals = svc.create("alice", case_id=CASE)
    rejected, _ = svc.decide("alice", proposals[0].id, "REJECT")
    assert rejected.status == "REJECTED" and rejected.result is None
    with pytest.raises(AgentError) as raised:
        svc.decide("alice", proposals[0].id, "APPROVE")
    assert (raised.value.code, raised.value.status) == ("PROPOSAL_ALREADY_DECIDED", 409)
    denied = events.list("alice", status="DENIED")[0][0]
    assert denied.deny_reason == "PROPOSAL_ALREADY_DECIDED"


def test_expired_proposal_cannot_be_approved_and_can_be_recreated():
    svc, snaps, events, clock = service()
    snaps.observe("alice", result())
    _, proposals = svc.create("alice", case_id=CASE)
    clock.now += timedelta(minutes=16)
    with pytest.raises(AgentError) as raised:
        svc.decide("alice", proposals[0].id, "APPROVE")
    assert (raised.value.code, raised.value.status) == ("PROPOSAL_EXPIRED", 409)
    assert svc.get("alice", proposals[0].id).status == "EXPIRED"
    assert "AGENT_PROPOSAL_EXPIRED" in codes(events)
    _, fresh = svc.create("alice", case_id=CASE)
    assert all(p.status == "PROPOSED" for p in fresh)
    assert {p.id for p in fresh}.isdisjoint({p.id for p in proposals})


def test_wrong_owner_sees_nothing_and_cannot_decide():
    svc, snaps, events, _ = service()
    snaps.observe("alice", result())
    _, proposals = svc.create("alice", case_id=CASE)
    with pytest.raises(AgentError) as raised:
        svc.create("mallory", case_id=CASE)  # case belongs to alice
    assert raised.value.code == "CASE_NOT_FOUND"
    for call in (
        lambda: svc.get("mallory", proposals[0].id),
        lambda: svc.decide("mallory", proposals[0].id, "APPROVE"),
    ):
        with pytest.raises(AgentError) as raised:
            call()
        assert (raised.value.code, raised.value.status) == ("PROPOSAL_NOT_FOUND", 404)
    assert svc.list("mallory") == []
    assert svc.get("alice", proposals[0].id).status == "PROPOSED"  # untouched
    assert events.list("mallory")[0][0].deny_reason == "PROPOSAL_NOT_FOUND"
    assert all(e.event_code != "AGENT_DECISION_DENIED" for e in events.list("alice")[0])


def test_unknown_case_and_input_errors():
    svc, *_ = service()
    for kwargs, code in (
        ({"case_id": CASE}, "CASE_NOT_FOUND"),
        ({"fixture_id": "fixture-nope"}, "CASE_NOT_FOUND"),
        ({}, "INVALID_INPUT"),
        ({"case_id": CASE, "fixture_id": "fixture-otp-bank"}, "INVALID_INPUT"),
    ):
        with pytest.raises(AgentError) as raised:
            svc.create("alice", **kwargs)
        assert raised.value.code == code
    with pytest.raises(AgentError):
        svc.decide("alice", "prp_" + "0" * 24, "DELETE")


def test_fixture_cases_are_labelled():
    svc, *_ = service()
    snapshot, proposals = svc.create("alice", fixture_id="fixture-otp-bank")
    assert snapshot.data_origin == "FIXTURE" and all(p.data_origin == "FIXTURE" for p in proposals)
    approved, _ = svc.decide("alice", proposals[0].id, "APPROVE")
    assert approved.status == "APPROVED"


def test_concurrent_threads_single_transition_wins():
    svc, snaps, events, _ = service()
    snaps.observe("alice", result())
    _, proposals = svc.create("alice", case_id=CASE)
    target = proposals[0].id
    outcomes: list[str] = []
    barrier = threading.Barrier(16)

    def worker(i):
        barrier.wait()
        try:
            _, replayed = svc.decide("alice", target, "APPROVE" if i % 2 else "REJECT")
            outcomes.append("replay" if replayed else "won")
        except AgentError as exc:
            outcomes.append(exc.code)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert outcomes.count("won") == 1
    transitions = [
        c for c in codes(events) if c in {"AGENT_PROPOSAL_APPROVED", "AGENT_PROPOSAL_REJECTED"}
    ]
    assert len(transitions) == 1
    final = svc.get("alice", target).status
    loser = "PROPOSAL_ALREADY_DECIDED"
    assert outcomes.count(loser) == 8  # every opposite decision conflicts
    assert final in {"APPROVED", "REJECTED"}


def test_concurrent_async_same_decision_replays():
    svc, snaps, _, _ = service()
    snaps.observe("alice", result())
    _, proposals = svc.create("alice", case_id=CASE)

    async def both():
        async def one():
            return svc.decide("alice", proposals[0].id, "APPROVE")

        return await asyncio.gather(one(), one())

    results = asyncio.run(both())
    assert sorted(replayed for _, replayed in results) == [False, True]


def test_snapshot_is_immutable_and_owner_bound():
    _, snaps, _, clock = service()
    first = snaps.observe("alice", result(risk="DANGEROUS"))
    second = snaps.observe("mallory", result(risk="SAFE"))  # same case id cannot overwrite
    assert second == first and snaps.get("alice", CASE).risk_level == "DANGEROUS"
    assert snaps.get("mallory", CASE) is None
    clock.now += timedelta(hours=3)
    assert snaps.get("alice", CASE) is None  # TTL


@pytest.mark.parametrize(
    "payload",
    [
        {"tool": "SEND_ZALO", "params": {}},
        {"tool": "SHOW_SAFETY_CHECKLIST", "params": {"checklist_id": "GENERIC_SCAM", "url": "x"}},
        {"tool": "SHOW_SAFETY_CHECKLIST", "params": {"checklist_id": "rm -rf"}},
        {
            "tool": "PREPARE_TRUSTED_CONTACT_DRAFT",
            "params": {"template_id": "TRUSTED_CONTACT_V1"},
            "to": "x",
        },
        {"tool": "PREPARE_TRUSTED_CONTACT_DRAFT", "params": {"template_id": "FREE_TEXT"}},
        '{"tool": "HTTP_GET", "params": {"url": "http://x"}}',
        "not json",
        None,
    ],
)
def test_model_style_tool_payloads_outside_allowlist_are_rejected(payload):
    with pytest.raises(AgentError) as raised:
        parse_tool_request(payload)
    assert raised.value.code == "TOOL_NOT_ALLOWED"


def test_allowlisted_payload_parses():
    parsed = parse_tool_request(
        '{"tool": "SHOW_SAFETY_CHECKLIST", "params": {"checklist_id": "PHISHING"}}'
    )
    assert parsed.tool == "SHOW_SAFETY_CHECKLIST"


def test_draft_drops_quoted_message_text():
    svc, snaps, _, _ = service()
    data = result()
    data["reasons_vi"] = ["“Gửi ngay mã OTP cho chị Lan” — Nội dung đề nghị giao mã OTP."]
    snaps.observe("alice", data)
    _, proposals = svc.create("alice", case_id=CASE)
    draft = next(p for p in proposals if p.tool == "PREPARE_TRUSTED_CONTACT_DRAFT")
    assert "chị Lan" not in draft.preview.body_vi
    assert "Nội dung đề nghị giao mã OTP" in draft.preview.body_vi
