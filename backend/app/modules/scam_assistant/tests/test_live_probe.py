"""Offline guard tests for the opt-in live diagnostic: no network or SDK required."""

import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from .live_gemini import CaseBudget, ProbeError, SDKTestTransport


def fake_types():
    def config(**values):
        return values

    return SimpleNamespace(
        GenerateContentConfig=config,
        ThinkingConfig=config,
        AutomaticFunctionCallingConfig=config,
    )


class ProbeGuardTests(IsolatedAsyncioTestCase):
    async def test_budget_or_expired_deadline_prevents_network_call(self):
        generate = AsyncMock()
        client = SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate))
        )
        probe = SDKTestTransport(client, "gemini-synthetic", fake_types())
        for budget in [CaseBudget(calls=3), CaseBudget(deadline=time.monotonic() - 1)]:
            with self.assertRaises(ProbeError):
                await probe._call("synthetic", "system", {}, budget)
        generate.assert_not_awaited()

    async def test_sdk_error_diagnostics_never_contain_exception_message(self):
        class SyntheticServerError(Exception):
            code = 503

        fault = SyntheticServerError("private credential must not be logged")
        generate = AsyncMock(side_effect=fault)
        client = SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate))
        )
        probe = SDKTestTransport(client, "gemini-synthetic", fake_types())
        budget = CaseBudget()
        with self.assertRaises(SyntheticServerError):
            await probe._call("synthetic", "system", {}, budget)
        self.assertEqual(budget.diagnostics, [{"type": "SyntheticServerError", "http_code": 503}])
        self.assertNotIn("private credential", str(budget.diagnostics))
        self.assertEqual(budget.calls, 1)


def test_cli_requires_explicit_live_flag_before_loading_credentials():
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.modules.scam_assistant.tests.live_gemini",
            "--quick",
        ],
        capture_output=True,
        text=True,
        check=False,
        cwd=Path(__file__).resolve().parents[4],
    )
    assert result.returncode == 2
    assert "--live is required" in result.stderr
    assert "GEMINI_API_KEY" not in result.stdout
