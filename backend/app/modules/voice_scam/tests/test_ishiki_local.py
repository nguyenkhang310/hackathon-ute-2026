"""Pilot deployment boundaries; optional artifact checks run in the model environment."""

import asyncio
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.modules.voice_scam import worker
from app.modules.voice_scam.assets import ISHIKI_MODEL
from app.modules.voice_scam.contracts import PilotDetection, VoiceReport
from app.modules.voice_scam.ishiki_local import MANIFEST_SHA, identity

REPO = Path(__file__).resolve().parents[5]
MODEL_PYTHON = REPO / "backend/app/modules/voice_scam/.venv" / (
    "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
)
RUN = REPO / "docs-nghia/voice-data/ishiki/pilot-h100-v1"


def pilot(**updates):
    return {
        "score": -0.2,
        "threshold": -0.16770941019058228,
        "decision": "BONAFIDE_LIKE",
        "analyzed_seconds": 4.0375,
        "scope": "first_window_64600",
        "calibration_scope": "pilot_development",
        "manifest_sha256": MANIFEST_SHA,
        **updates,
    }


def report(**updates):
    return {
        **identity(),
        "status": "SCORED_PILOT",
        "duration_seconds": 12.0,
        "pilot_detection": pilot(),
        **updates,
    }


@pytest.mark.parametrize(
    "score,decision", [(0.0, "SPOOF_LIKE"), (-0.2, "BONAFIDE_LIKE")]
)
def test_pilot_threshold_direction_is_higher_spoof(score, decision):
    observation = PilotDetection.model_validate(pilot(score=score, decision=decision))
    assert observation.decision == decision


def test_score_equal_to_threshold_is_spoof_like():
    assert PilotDetection.model_validate(
        pilot(score=0.5, threshold=0.5, decision="SPOOF_LIKE")
    ).decision == "SPOOF_LIKE"


@pytest.mark.parametrize(
    "updates",
    [
        {"score": float("nan")},
        {"threshold": float("inf")},
        {"decision": "SPOOF_LIKE"},
        {"analyzed_seconds": 0},
        {"analyzed_seconds": 4.038},
        {"scope": "whole_file"},
        {"calibration_scope": "final_test"},
        {"manifest_sha256": "not-a-digest"},
    ],
)
def test_invalid_pilot_observations_rejected(updates):
    with pytest.raises(ValidationError):
        PilotDetection.model_validate(pilot(**updates))


def test_pilot_cannot_claim_whole_file_authenticity():
    value = VoiceReport.model_validate(report())
    assert value.authenticity == "UNKNOWN" and not value.vietnamese_validated
    assert value.pilot_detection.analyzed_seconds == 4.0375
    assert value.duration_seconds == 12 and not value.segments


@pytest.mark.parametrize(
    "updates",
    [
        {"weights_sha256": "0" * 64},
        {"revision": "0" * 40},
        {"model": "AASIST-L"},
        {"authenticity": "FAKE"},
        {"vietnamese_validated": True},
        {"status": "NEED_REVIEW"},
        {"error_code": "MODEL_UNAVAILABLE"},
        {"pilot_detection": None},
        {"duration_seconds": 3},
    ],
)
def test_report_rejects_identity_or_pilot_coverage_mismatch(updates):
    with pytest.raises(ValidationError):
        VoiceReport.model_validate(report(**updates))


def test_worker_parses_real_subprocess_pilot_report():
    command = [sys.executable, "-c", "print(" + repr(json.dumps(report())) + ")"]
    result = asyncio.run(worker._run_report(command, 10, stage="MODEL"))
    assert result.model == "Ishiki Compact" and result.status == "SCORED_PILOT"
    assert result.pilot_detection.decision == "BONAFIDE_LIKE"


def model_check(code, *args):
    if not MODEL_PYTHON.is_file() or not (RUN / "best_checkpoint/model.safetensors").is_file():
        pytest.skip("Explicit local Ishiki artifact and optional model environment required")
    return subprocess.run(
        [str(MODEL_PYTHON), "-B", "-c", code, *map(str, args)],
        cwd=REPO / "backend", capture_output=True, text=True, timeout=30,
    )


def test_actual_pinned_head_and_reload_probe():
    result = model_check(
        "from pathlib import Path; import sys; "
        "from app.modules.voice_scam.ishiki_local import verified_run; "
        "s,i,c=verified_run(Path(sys.argv[1])); "
        "print(i['checkpoint_sha256'], c['source'], tuple(s['weight'].shape))",
        RUN,
    )
    assert result.returncode == 0, result.stderr
    assert ISHIKI_MODEL.weights_sha256 in result.stdout
    assert "calibration/raw only (1, 14)" in result.stdout


@pytest.mark.parametrize(
    "filename", ["best_checkpoint/model.safetensors", "threshold.json"]
)
def test_actual_artifact_tamper_rejected(tmp_path, filename):
    if not RUN.is_dir():
        pytest.skip("Explicit local Ishiki artifact required")
    for name in ISHIKI_MODEL.manifest["assets"]:
        destination = tmp_path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RUN / name, destination)
    with (tmp_path / filename).open("ab") as stream:
        stream.write(b" ")
    result = model_check(
        "from pathlib import Path; import sys; "
        "from app.modules.voice_scam.ishiki_local import verified_run; "
        "verified_run(Path(sys.argv[1]))",
        tmp_path,
    )
    assert result.returncode != 0
    assert "MODEL_CHECKSUM_MISMATCH" in result.stderr


def test_silent_first_crop_rejected_before_loading_model():
    result = model_check(
        "from pathlib import Path; from unittest.mock import patch; import numpy as np; "
        "from app.modules.voice_scam.ishiki_local import assess; "
        "x=np.concatenate([np.zeros(64600,dtype=np.float32),"
        "np.full(48000,.1,dtype=np.float32)]); "
        "p=patch('app.modules.voice_scam.ishiki_local.decode_audio',return_value=x); "
        "p.start(); assess(Path('unused.wav'),Path('missing'),Path('missing'),Path('missing'))"
    )
    assert result.returncode != 0
    assert "SILENT_OR_TOO_QUIET" in result.stderr
