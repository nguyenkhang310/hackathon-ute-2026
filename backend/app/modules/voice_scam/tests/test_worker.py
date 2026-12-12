import asyncio
import shutil
import sys
import wave
from pathlib import Path

import pytest

from app.modules.voice_scam import worker


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg is required")
@pytest.mark.parametrize(
    "seconds,level,expected",
    [
        (3, 1600, None),
        (1, 1600, "AUDIO_TOO_SHORT"),
        (3, 0, "SILENT_OR_TOO_QUIET"),
        (3, 32767, "AUDIO_CLIPPED"),
        (61, 1600, "AUDIO_TOO_LONG"),
    ],
)
def test_real_quality_gate_does_not_require_model(tmp_path, monkeypatch, seconds, level, expected):
    monkeypatch.setenv("VOICE_MODEL_ID", "unavailable_test_model")
    path = tmp_path / "Bạn ghi âm.wav"
    with wave.open(str(path), "wb") as pcm:
        pcm.setparams((1, 2, 16_000, 0, "NONE", "PCM"))
        pcm.writeframes(level.to_bytes(2, "little", signed=True) * (16_000 * seconds))

    result = asyncio.run(worker.check_file(path))

    assert result.error_code == expected
    if expected is None:
        assert result.duration_seconds == seconds
    assert result.authenticity == "UNKNOWN" and not result.segments
    path.unlink()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg is required")
@pytest.mark.parametrize(
    "body,expected",
    [(b"not wav", "AUDIO_TYPE_MISMATCH"), (b"RIFF\x00\x00\x00\x00WAVE", "AUDIO_CORRUPTED")],
)
def test_real_quality_gate_rejects_invalid_format_or_decode(tmp_path, body, expected):
    path = tmp_path / "invalid.wav"
    path.write_bytes(body)

    result = asyncio.run(worker.check_file(path))

    assert result.error_code == expected
    path.unlink()


def test_worker_reports_missing_optional_model_environment(tmp_path, monkeypatch):
    monkeypatch.delenv("VOICE_MODEL_ID", raising=False)
    monkeypatch.setattr(worker, "ROOT", tmp_path / "backend/app/modules/voice_scam")
    result = asyncio.run(worker.score_file(Path("unused.wav")))
    assert result.error_code == "MODEL_ENV_UNAVAILABLE"


@pytest.mark.parametrize("code", ["raise SystemExit(5)", "print('x' * 32_001)"])
def test_real_worker_crash_or_oversized_output_is_typed(code):
    result = asyncio.run(worker._run_report([sys.executable, "-c", code], 10, stage="MODEL"))
    assert result.error_code == "MODEL_UNAVAILABLE"


def test_real_worker_does_not_inherit_secrets(monkeypatch):
    monkeypatch.setenv("VOICE_TEST_PRIVATE_KEY", "sentinel")
    code = "import os; print('VOICE_TEST_PRIVATE_KEY' in os.environ)"
    result, output = asyncio.run(worker._collect([sys.executable, "-c", code], 10))
    assert result == 0 and output.strip() == b"False"


@pytest.mark.parametrize("cancel", [False, True], ids=["timeout", "cancellation"])
def test_real_worker_terminates_descendant_before_cleanup(tmp_path, cancel):
    started = tmp_path / "started"
    escaped = tmp_path / "escaped"
    descendant_code = (
        "import pathlib, sys, time; "
        "pathlib.Path(sys.argv[1]).touch(); time.sleep(10); pathlib.Path(sys.argv[2]).touch()"
    )
    # The child inherits stdout, so a leaked descendant keeps the pipe open until it
    # writes the failure marker. Successful cleanup must reach EOF before that point.
    worker_code = (
        "import subprocess, sys; sys.exit(subprocess.call([sys.executable, *sys.argv[1:]]))"
    )

    async def exercise_worker():
        command = [
            sys.executable, "-c", worker_code, "-c", descendant_code, str(started), str(escaped),
        ]
        task = asyncio.create_task(worker._run_report(command, 4, stage="MODEL"))
        try:
            async with asyncio.timeout(6):
                # The fixture signals readiness across processes through this file.
                while not started.exists() and not task.done():  # noqa: ASYNC110
                    await asyncio.sleep(0.02)
            assert started.exists()
            if cancel:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                assert (await task).error_code == "MODEL_TIMEOUT"
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(exercise_worker())
    assert not escaped.exists()
