"""One bounded optional model subprocess; shared backend never imports torch."""

import asyncio
import os
import signal
from pathlib import Path

from pydantic import ValidationError

from .assets import ROOT
from .contracts import VoiceReport


async def score_file(path: Path, max_seconds: float = 25) -> VoiceReport:
    python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        return VoiceReport(error_code="MODEL_ENV_UNAVAILABLE")
    process = None
    try:
        process = await asyncio.create_subprocess_exec(
            str(python),
            "-m",
            "app.modules.voice_scam.local",
            str(path),
            cwd=ROOT.parents[2],
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env={
                **{
                    key: value
                    for key, value in os.environ.items()
                    if key in {"PATH", "SYSTEMROOT", "TMPDIR", "LANG", "LC_ALL"}
                },
                "OMP_NUM_THREADS": "2",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            start_new_session=os.name == "posix",
        )
        async with asyncio.timeout(max(0.01, max_seconds)):
            output, _ = await process.communicate()
        if process.returncode not in {0, 2} or len(output) > 32_000:
            return VoiceReport(error_code="MODEL_UNAVAILABLE")
        return VoiceReport.model_validate_json(output)
    except TimeoutError:
        return VoiceReport(error_code="MODEL_TIMEOUT")
    except (OSError, ValidationError):
        return VoiceReport(error_code="MODEL_UNAVAILABLE")
    finally:
        if process is not None and process.returncode is None:
            try:
                if os.name == "posix":
                    # Also terminate a decoder child if cancellation occurs during decoding.
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
            except ProcessLookupError:
                pass
            await process.wait()
