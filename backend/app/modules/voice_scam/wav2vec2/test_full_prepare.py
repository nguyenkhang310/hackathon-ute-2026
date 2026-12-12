"""Verify that the full report retains rejected and missing rows."""

import hashlib
import json

import pytest

from .full_cohort import load_full_cohort
from .full_prepare import publish
from .full_repair import availability, propose


def test_full_report_keeps_rejected_missing_and_duplicate_rows(tmp_path):
    rows = [
        {
            "sample_id": f"id-{index}",
            "source_file": f"wav-{index}",
            "partition": "train" if index <= 1 else "calibration",
            "binary_label": "bonafide",
            "utt_type": "bonafide",
        }
        for index in range(4)
    ]
    audio = {
        row["sample_id"]: {
            "sha256": "a" * 64,
            "sample_rate_hz": 16000,
            "duration_seconds": 3.0,
        }
        for row in rows[:2]
    }
    source = "c" * 64
    report = publish(
        tmp_path, rows, audio, {"wav-2": "outside_2_to_15_seconds"}, source, 0, 2.0, lambda: None
    )
    assert report["status"] == "BLOCKED_DATA"
    assert report["checked"] == 4
    assert report["verified"] == 1
    assert report["rejected"] == 3
    assert report["duplicate_audio"] == 1
    receipt = (tmp_path / "verified_audio.jsonl").read_bytes()
    assert hashlib.sha256(receipt).hexdigest() == report["audio_receipt_sha256"]
    outcomes = [json.loads(line) for line in receipt.splitlines()]
    assert [row["sample_id"] for row in outcomes] == [row["sample_id"] for row in rows]
    assert [row["reason"] for row in outcomes] == [
        None,
        "duplicate_audio_sha256",
        "outside_2_to_15_seconds",
        "missing_audio",
    ]
    with pytest.raises(ValueError, match="50,000 original WAVs"):
        load_full_cohort(tmp_path, source)


def test_duplicate_rejection_always_preserves_verified_pilot(tmp_path):
    audio = {"sha256": "b" * 64, "sample_rate_hz": 16000, "duration_seconds": 3.0}
    base = {"partition": "train", "binary_label": "bonafide", "utt_type": "bonafide"}
    new = {**base, "sample_id": "new", "source_file": "new.wav"}
    pilot = {
        **base,
        "sample_id": "pilot",
        "source_file": "pilot.wav",
        "pilot_partition": "train",
        "audio_sha256": audio["sha256"],
    }
    result = publish(
        tmp_path,
        [new, pilot],
        {"new": audio, "pilot": audio},
        {},
        "d" * 64,
        0,
        1.0,
        lambda: None,
    )
    outcomes = [
        json.loads(line) for line in (tmp_path / "verified_audio.jsonl").read_text().splitlines()
    ]
    assert result["duplicate_audio"] == 1
    assert outcomes[0]["reason"] == "duplicate_audio_sha256"
    assert outcomes[1]["status"] == "VERIFIED"


def test_reserves_do_not_fill_with_other_attack_types_or_move_speakers():
    from collections import Counter

    replay = ("test", "spoof", "replay")
    vc = ("test", "spoof", "voice_conversion")
    first = {"sample_id": "r1", "speaker_id": "speaker-1", "binary_label": "spoof"}
    other = {"sample_id": "v1", "speaker_id": "speaker-2", "binary_label": "spoof"}
    counts = Counter({("speaker-1", "spoof"): 1})
    assert availability({replay: [first], vc: [other]}, {replay: [0, 1]}) == {
        "test/spoof/replay": {"required": 2, "available_before_audio_check": 1}
    }
    assert (
        propose({replay: [first], vc: [other]}, {replay: [0]}, {replay: []}, set(), counts, 1) == []
    )
