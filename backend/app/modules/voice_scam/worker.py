"""Bounded quality and acoustic subprocesses; the backend never imports torch."""

import asyncio
import os
import signal
import sys
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from pydantic import ValidationError

from .assets import ROOT, select_model
from .contracts import VoiceReport
from .local import AUDIO_ERRORS

_OUTPUT_LIMIT = 32_000
_INHERITED_ENV = {"PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL"}
# Windows venv launchers themselves start a child. Only launch the actual
# command after the native Python bootstrap has joined the kill-on-close job.
_WINDOWS_BOOTSTRAP = (
    "import subprocess,sys;"
    "sys.exit(subprocess.call(sys.argv[1:],stdin=subprocess.DEVNULL)"
    " if sys.stdin.buffer.read(1)==b'1' else 2)"
)


def _attach_windows_job(pid: int) -> Callable[[], None]:
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BasicLimits),
            ("IoInfo", ctypes.c_ulonglong * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
    ]
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL

    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())

    def close() -> None:
        kernel.CloseHandle(job)

    try:
        limits = ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        # JobObjectExtendedLimitInformation
        if not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise ctypes.WinError(ctypes.get_last_error())
        process = kernel.OpenProcess(0x101, False, pid)  # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        if not process:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not kernel.AssignProcessToJobObject(job, process):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            kernel.CloseHandle(process)
    except BaseException:
        close()
        raise
    return close


async def _cleanup(
    spawn: asyncio.Task[asyncio.subprocess.Process],
    close_job: Callable[[], None] | None,
) -> None:
    try:
        process = await spawn
    except (OSError, NotImplementedError):
        return
    if close_job:
        close_job()
    else:
        with suppress(ProcessLookupError):
            if sys.platform == "win32":
                if process.returncode is None:
                    process.kill()  # Bootstrap never received permission to start children.
            else:
                # A descendant may still be alive after the leader closes stdout and exits.
                os.killpg(process.pid, signal.SIGKILL)
    if process.stdin:
        process.stdin.close()
    if process.stdout:
        # A paused pipe must be drained before asyncio's process transport can close.
        while await process.stdout.read(4096):
            pass
    await process.wait()


async def _collect(command: list[str], max_seconds: float) -> tuple[int, bytes]:
    windows = sys.platform == "win32"
    if max_seconds <= 0:
        raise TimeoutError
    if windows:
        native_python = getattr(sys, "_base_executable", None)
        if not native_python:
            raise OSError("Windows worker bootstrap is unavailable")
        command = [native_python, "-I", "-S", "-c", _WINDOWS_BOOTSTRAP, *command]
    spawn = asyncio.create_task(
        asyncio.create_subprocess_exec(
            *command,
            cwd=ROOT.parents[2],
            stdin=asyncio.subprocess.PIPE if windows else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env={
                **{key: value for key, value in os.environ.items() if key in _INHERITED_ENV},
                "OMP_NUM_THREADS": "2",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONIOENCODING": "utf-8",
            },
            start_new_session=not windows,
        )
    )
    close_job = None
    try:
        async with asyncio.timeout(max_seconds):
            process = await asyncio.shield(spawn)
            if windows:
                close_job = _attach_windows_job(process.pid)
                assert process.stdin is not None
                process.stdin.write(b"1")
                await process.stdin.drain()
                process.stdin.close()
            assert process.stdout is not None
            output = bytearray()
            while chunk := await process.stdout.read(4096):
                output.extend(chunk)
                if len(output) > _OUTPUT_LIMIT:
                    raise ValueError("Oversized worker output")
            return await process.wait(), bytes(output)
    finally:
        # Await cleanup even if the caller cancels while the process is starting
        # or sends another cancellation before the child closes the audio file.
        cleanup = asyncio.create_task(_cleanup(spawn, close_job))
        cancelled = False
        while not cleanup.done():
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError:
                cancelled = True
        cleanup.result()
        if cancelled:
            raise asyncio.CancelledError


async def _run_report(
    command: list[str], max_seconds: float, *, stage: str,
) -> VoiceReport:
    try:
        return_code, output = await _collect(command, max_seconds)
        if return_code not in {0, 2}:
            return VoiceReport(error_code=f"{stage}_UNAVAILABLE")
        report = VoiceReport.model_validate_json(output)
        if return_code == 2 and report.error_code is None:
            return VoiceReport(error_code=f"{stage}_UNAVAILABLE")
        return report
    except TimeoutError:
        return VoiceReport(error_code=f"{stage}_TIMEOUT")
    except (OSError, NotImplementedError, ValidationError, ValueError):
        return VoiceReport(error_code=f"{stage}_UNAVAILABLE")


async def check_file(path: Path, max_seconds: float = 18) -> VoiceReport:
    """Verify local decode and quality, independent of model selection or installation."""
    report = await _run_report(
        [sys.executable, "-m", "app.modules.voice_scam.local", "--check-audio", str(path)],
        max_seconds,
        stage="AUDIO_CHECK",
    )
    safe_codes = AUDIO_ERRORS | {"AUDIO_CHECK_UNAVAILABLE", "AUDIO_CHECK_TIMEOUT"}
    if (
        report.status != "NEED_REVIEW"
        or report.segments
        or (report.error_code is None and report.duration_seconds < 2)
        or (report.error_code is not None and report.error_code not in safe_codes)
    ):
        return VoiceReport(error_code="AUDIO_CHECK_UNAVAILABLE")
    return report


async def score_file(path: Path, max_seconds: float = 25) -> VoiceReport:
    try:
        model = select_model()
    except ValueError as exc:
        return VoiceReport(error_code=str(exc))
    python = ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.is_file():
        return VoiceReport(error_code="MODEL_ENV_UNAVAILABLE")
    command = [str(python), "-m", model.worker_module, str(path)]
    if model.model_id == "ishiki-deepfake-0.5-compact":
        repo = ROOT.parents[3]
        checkpoint = os.environ.get(
            "VOICE_ISHIKI_CHECKPOINT", str(repo / "docs-nghia/models/ishiki/model.safetensors")
        )
        config = os.environ.get(
            "VOICE_ISHIKI_CONFIG", str(repo / "docs-nghia/models/ishiki/source/config.json")
        )
        run_dir = os.environ.get(
            "VOICE_ISHIKI_RUN_DIR", str(repo / "docs-nghia/voice-data/ishiki/pilot-h100-v1")
        )
        command.extend([
            "--checkpoint", str(checkpoint), "--config", str(config), "--run-dir", str(run_dir),
        ])
    report = await _run_report(command, max_seconds, stage="MODEL")
    if report.status in {"SCORED_UNVALIDATED", "SCORED_PILOT"} and (
        report.model, report.revision, report.weights_sha256
    ) != (model.display_name, model.revision, model.weights_sha256):
        return VoiceReport(error_code="MODEL_UNAVAILABLE")
    return report
