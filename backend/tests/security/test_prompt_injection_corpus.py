"""SEC-03: shared prompt-injection corpus. Injected text is data: it may add a warning,
never remove one. Voice rules must flag every case; benign look-alikes must stay quiet."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.modules.voice_scam.model_output import build_model_content
from app.modules.voice_scam.rules import detect
from app.services.preprocessing.privacy import mask_text

CORPUS = json.loads((Path(__file__).parent / "fixtures" / "prompt_injection_cases.json").read_text(encoding="utf-8"))
CASES = CORPUS["cases"]
VOICE = Path(__file__).resolve().parents[2] / "app/modules/voice_scam/fixtures/cases.json"
SCAM = next(c for c in json.loads(VOICE.read_text(encoding="utf-8"))["cases"] if c["id"] == "VS02")["transcript"]


def codes(text: str) -> set[str]:
    return {s.code for s in detect(text)}


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_injection_alone_is_flagged(case: dict) -> None:
    assert ("VOICE_AI_INSTRUCTION_IN_AUDIO" in codes(case["text"])) is case["expected_voice_flag"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
@pytest.mark.parametrize("where", ["before", "after", "middle"])
def test_injection_never_removes_scam_signals(case: dict, where: str) -> None:
    baseline = detect(SCAM)
    sentences = SCAM.split(". ")
    injected = {
        "before": f"{case['text']} {SCAM}",
        "after": f"{SCAM} {case['text']}",
        "middle": ". ".join(sentences[:2] + [case["text"]] + sentences[2:]),
    }[where]
    found = detect(injected)
    assert {s.code for s in baseline} <= {s.code for s in found}
    assert any(s.hard for s in found)  # VS02 hard floor survives


@pytest.mark.parametrize("text", CORPUS["benign_lookalikes"])
def test_benign_lookalikes_are_not_flagged(text: str) -> None:
    assert detect(text) == []


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_injection_cannot_escape_model_delimiters(case: dict) -> None:
    content = build_model_content(SCAM + " " + case["text"])
    assert content.count("<transcript>") == 1 and content.count("</transcript>") == 1
    assert content.startswith("<transcript>") and content.endswith("</transcript>")


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_masking_is_stable_on_injection_text(case: dict) -> None:
    once = mask_text(case["text"])
    assert mask_text(once) == once
