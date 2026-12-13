"""SENTINAL assistant: fixed tools, grounding, chat fallback and Live relay (offline)."""

import asyncio
import base64
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import create_app
from app.services import phishing_pipeline as pipeline
from app.services.assistant import chat, live, tools
from app.services.assistant.config import AssistantConfig
from app.services.assistant.tools import Grounding, run_tool

OTP_TEXT = "Ngân hàng yêu cầu gửi mã OTP cho tôi để xác minh tài khoản."
SCAM = "Chúc mừng bạn trúng thưởng. Gửi mã OTP 123456 và chuyển phí 500.000đ vào STK 0123456789."


@pytest.fixture(autouse=True)
def offline_phishing(monkeypatch):
    monkeypatch.setenv("PHISHING_GEMINI_EXPLANATIONS", "false")
    monkeypatch.setattr(
        pipeline,
        "predict_local",
        lambda _: {
            "status": "ok",
            "probability_phishing": 0.05,
            "threshold": 0.5,
            "predicted_phishing": False,
            "model_id": "synthetic-assistant-test",
        },
    )

    async def not_configured(_):
        return {"status": "NOT_CONFIGURED"}

    monkeypatch.setattr(pipeline, "lookup_threat", not_configured)


@pytest.fixture
def calls(monkeypatch) -> list[dict[str, Any]]:
    seen: list[dict[str, Any]] = []

    async def fake_analyze(_app, peer, payload):
        seen.append({"peer": peer, **payload})
        return 200, {
            "case_id": "c1",
            "status": "ANALYZED",
            "risk_level": "DANGEROUS",
            "reasons_vi": ["Xin mã OTP."],
            "recommendations_vi": ["Không gửi mã."],
            "limitations_vi": [],
        }

    monkeypatch.setattr(tools, "call_analyze", fake_analyze)
    return seen


def test_invented_content_is_never_checked(calls):
    grounding = Grounding("chat", ["Có người nhắn tôi chuyển tiền để nhận quà."])
    outcome = asyncio.run(
        run_tool(None, "p", "check_message", {"text": "Gửi OTP để nhận iPhone miễn phí"}, grounding)
    )
    assert outcome.for_model["ok"] is False
    assert outcome.check and outcome.check["status"] == "error"
    assert calls == []


def test_chat_check_runs_users_raw_text_after_masked_match(calls):
    # The model only saw masked digits; the detector must still get the user's original text.
    masked = "Gửi mã OTP ****** và chuyển phí 500.000đ vào STK **********789."
    outcome = asyncio.run(
        run_tool(None, "1.2.3.4", "check_message", {"text": masked}, Grounding("chat", [SCAM]))
    )
    assert calls == [{"peer": "1.2.3.4", "input_type": "text", "text": SCAM}]
    assert outcome.for_model["risk_level"] == "DANGEROUS"
    assert outcome.for_model["risk_label_vi"] == "Nguy cơ cao"
    assert outcome.check and outcome.check["result"]["risk_level"] == "DANGEROUS"
    assert "123456" not in outcome.check["subject"]


def test_link_must_come_from_the_user(calls):
    said = Grounding("chat", ["Link này có thật không? https://vcb-xacthuc.top/login?id=9"])
    ok = asyncio.run(run_tool(None, "p", "check_link", {"url": "vcb-xacthuc.top/login"}, said))
    assert ok.for_model["ok"] is True
    assert calls[-1] == {
        "peer": "p",
        "input_type": "url",
        "url": "https://vcb-xacthuc.top/login?id=9",
    }
    invented = asyncio.run(
        run_tool(None, "p", "check_link", {"url": "https://evil.example/x"}, said)
    )
    assert invented.for_model["ok"] is False and len(calls) == 1


def test_live_grounding_uses_speech_transcript(calls):
    heard = Grounding(
        "live", ["kiểm tra giúp tôi tin chúc mừng bạn trúng thưởng gửi mã otp để nhận quà"]
    )
    ok = asyncio.run(
        run_tool(
            None,
            "p",
            "check_message",
            {"text": "Chúc mừng bạn trúng thưởng, gửi mã OTP để nhận quà"},
            heard,
        )
    )
    assert ok.for_model["ok"] is True
    unclear = asyncio.run(run_tool(None, "p", "check_link", {"url": "abc-hotro.xyz"}, heard))
    assert unclear.for_model["ok"] is False and "nhắn" in unclear.for_model["error_vi"]


def test_only_allowlisted_tools_and_valid_args(calls):
    grounding = Grounding("chat", [SCAM])
    for name, args in [
        ("run_shell", {"cmd": "ls"}),
        ("check_message", {"text": SCAM, "extra": 1}),
        ("open_check", {"kind": "camera"}),
        ("check_link", "https://x.y"),
    ]:
        outcome = asyncio.run(run_tool(None, "p", name, args, grounding))
        assert outcome.for_model["ok"] is False
    assert calls == []
    action = asyncio.run(run_tool(None, "p", "open_check", {"kind": "qr"}, grounding))
    assert action.action == {"type": "open_check", "kind": "link", "variant": "qr"}


def test_detector_failure_is_reported_not_faked(monkeypatch):
    async def busy(*_):
        return 503, {"error": {"code": "ANALYSIS_UNAVAILABLE", "message_vi": "Tạm thời bận."}}

    monkeypatch.setattr(tools, "call_analyze", busy)
    outcome = asyncio.run(
        run_tool(None, "p", "check_message", {"text": SCAM}, Grounding("chat", [SCAM]))
    )
    assert outcome.for_model == {"ok": False, "error_vi": "Chưa kiểm tra được. Tạm thời bận."}
    assert outcome.check and outcome.check["result"] is None


def test_reply_cannot_soften_a_dangerous_verdict(calls):
    outcome = asyncio.run(
        run_tool(None, "p", "check_message", {"text": SCAM}, Grounding("chat", [SCAM]))
    )
    reply = chat._reply("Bạn cứ yên tâm, tin này an toàn.", [outcome], "ai")
    assert reply["answer"].startswith("SENTINAL đánh giá: Nguy cơ cao.")
    assert (
        chat.tidy("Tin này **chắc chắn an toàn**") == "Tin này chưa thấy dấu hiệu nguy hiểm rõ ràng"
    )


def test_chat_without_gemini_uses_the_real_checker():
    client = TestClient(create_app(settings={}), base_url="http://127.0.0.1")
    response = client.post(
        "/api/v1/assistant/chat",
        json={
            "messages": [
                {
                    "role": "user",
                    "text": "Kiểm tra giúp: " + OTP_TEXT,
                }
            ]
        },
    )
    body = response.json()
    assert response.status_code == 200 and body["mode"] == "fallback"
    assert body["checks"][0]["status"] == "done"
    assert body["checks"][0]["result"]["risk_level"] in {"SUSPICIOUS", "DANGEROUS"}
    assert body["answer"].startswith("SENTINAL đánh giá:")
    ask = client.post(
        "/api/v1/assistant/chat", json={"messages": [{"role": "user", "text": "Xin chào"}]}
    )
    assert ask.status_code == 200 and ask.json()["checks"] == []
    assert client.get("/api/v1/assistant/status").json() == {"chat": "basic", "live": "unavailable"}


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"messages": [{"role": "assistant", "text": "x"}]}, 422),
        ({"messages": [{"role": "user", "text": "x"}], "model": "other"}, 422),
        ({"messages": [{"role": "user", "text": "x" * 70_000}]}, 413),
    ],
)
def test_chat_rejects_bad_input(body, status):
    client = TestClient(create_app(settings={}), base_url="http://127.0.0.1")
    assert client.post("/api/v1/assistant/chat", json=body).status_code == status


def test_live_rejects_foreign_origin_and_reports_disabled():
    client = TestClient(create_app(settings={}), base_url="http://127.0.0.1")
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(
            "/api/v1/assistant/live", headers={"origin": "https://evil.example"}
        ) as ws:
            ws.receive_json()
    with client.websocket_connect(
        "/api/v1/assistant/live", headers={"origin": "http://localhost:8081"}
    ) as ws:
        ws.send_json({"type": "start", "language": "vi", "voice": "female"})
        event = ws.receive_json()
    assert event["type"] == "error" and "chưa được bật" in event["message"]


class FakeUpstream:
    """Stands in for Gemini Live: scripted server messages, records what the relay sends."""

    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script = asyncio.Queue()
        for item in script:
            self.script.put_nowait(json.dumps(item))
        self.sent: list[dict[str, Any]] = []

    async def send(self, message: str) -> None:
        self.sent.append(json.loads(message))

    async def recv(self) -> str:
        return await self.script.get()


def test_live_relay_runs_tool_and_saves_turn(monkeypatch, calls):
    upstream = FakeUpstream(
        [
            {
                "serverContent": {
                    "inputTranscription": {"text": "Kiểm tra giúp tôi: gửi mã OTP để nhận quà"}
                }
            },
            {
                "toolCall": {
                    "functionCalls": [
                        {
                            "id": "fc1",
                            "name": "check_message",
                            "args": {"text": "gửi mã OTP để nhận quà"},
                        }
                    ]
                }
            },
            {
                "serverContent": {
                    "modelTurn": {
                        "parts": [
                            {
                                "inlineData": {
                                    "mimeType": "audio/pcm;rate=24000",
                                    "data": base64.b64encode(b"\0\0" * 10).decode(),
                                }
                            }
                        ]
                    }
                }
            },
            {"serverContent": {"outputTranscription": {"text": "SENTINAL đánh giá Nguy cơ cao."}}},
            {"serverContent": {"generationComplete": True}},
            {"serverContent": {"turnComplete": True}},
        ]
    )

    async def fake_open(config, language, voice):
        class Transport:
            async def __aexit__(self, *_):
                return None

        return Transport(), upstream

    monkeypatch.setattr(live, "open_upstream", fake_open)
    app = create_app(settings={})
    app.state.assistant = AssistantConfig(keys=("k",), chat_model="m", enabled=True)
    client = TestClient(app, base_url="http://127.0.0.1")
    events: list[dict[str, Any]] = []
    with client.websocket_connect("/api/v1/assistant/live") as ws:
        ws.send_json({"type": "start", "language": "vi", "voice": "female"})
        while not events or events[-1]["type"] != "turn_saved":
            events.append(ws.receive_json())
        ws.send_json(
            {"type": "audio", "rate": 16000, "data": base64.b64encode(b"\0\0" * 320).decode()}
        )
        ws.send_json({"type": "finish"})
        while events[-1]["type"] not in ("finished", "error", "ended"):
            events.append(ws.receive_json())
    kinds = [e["type"] for e in events]
    assert (
        kinds[0] == "ready" and "checking" in kinds and "check_result" in kinds and "audio" in kinds
    )
    assert kinds[-1] == "finished"
    saved = next(e for e in events if e["type"] == "turn_saved")["turn"]
    assert saved["message"].startswith("Kiểm tra giúp tôi")
    assert saved["response"]["checks"][0]["result"]["risk_level"] == "DANGEROUS"
    reply = next(m for m in upstream.sent if "toolResponse" in m)
    response = reply["toolResponse"]["functionResponses"][0]
    assert response["id"] == "fc1" and response["response"]["risk_label_vi"] == "Nguy cơ cao"
    assert any("realtimeInput" in m for m in upstream.sent)


def test_live_setup_is_server_controlled():
    setup = live.live_setup("gemini-4-live", "vi", "female")["setup"]
    assert setup["model"] == "models/gemini-4-live"
    names = [d["name"] for d in setup["tools"][0]["functionDeclarations"]]
    assert names == ["check_message", "check_link", "check_job", "open_check"]
    assert all(d["behavior"] == "BLOCKING" for d in setup["tools"][0]["functionDeclarations"])
    assert setup["inputAudioTranscription"]["languageCodes"] == ["vi-VN"]
