import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.modules.job_scam.config import DEFAULT_ENV_FILE, DEFAULT_MODEL, load_config


def test_config_env_precedence_no_mutation_or_interpolation(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text(
        '\ufeffGEMINI_API_KEY="file-secret"\nGEMINI_MODEL=model-from-file\n'
        "BRAVE_SEARCH_API_KEY=${GEMINI_API_KEY}\n",
        encoding="utf-8",
    )
    before = dict(os.environ)
    config = load_config(path, environ={"GEMINI_API_KEY": "shell-secret"})
    assert config.api_key.get_secret_value() == "shell-secret"
    assert config.model == "model-from-file"
    assert config.search_key.get_secret_value() == "${GEMINI_API_KEY}"
    assert dict(os.environ) == before
    assert "secret" not in repr(config) + json.dumps(config.summary())


def test_root_path_is_independent_of_cwd_and_missing_default_is_optional(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert DEFAULT_ENV_FILE == Path(__file__).resolve().parents[5] / ".env"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("app.modules.job_scam.config.DEFAULT_ENV_FILE", tmp_path / "missing")
    config = load_config(environ={})
    assert config.model == DEFAULT_MODEL
    assert config.summary()["gemini_api_key_configured"] is False
    with pytest.raises(ValueError, match="INPUT_OR_CONFIG_INVALID"):
        load_config(tmp_path / "missing", environ={})


@pytest.mark.parametrize(
    "content",
    [
        "GEMINI_API_KEY=" + "x" * 2049,
        'GEMINI_API_KEY="private key"',
        'GEMINI_MODEL="https://unexpected.example/model"',
        "#" + "x" * 65_536,
    ],
)
def test_invalid_config_has_safe_error(tmp_path: Path, content: str) -> None:
    path = tmp_path / ".env"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="^INPUT_OR_CONFIG_INVALID$"):
        load_config(path, environ={})


@pytest.mark.parametrize("key,exit_code", [("synthetic-private-key", 0), ("", 2)])
def test_cli_config_check_needs_no_input_or_network(
    tmp_path: Path, key: str, exit_code: int
) -> None:
    path = tmp_path / ".env"
    path.write_text(f"GEMINI_API_KEY={key}\nGEMINI_MODEL=offline-model\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in {"GEMINI_API_KEY", "GEMINI_MODEL"}}
    code = """
import socket
def blocked(*args, **kwargs):
    raise AssertionError('NETWORK_FORBIDDEN')
socket.socket.connect = blocked
socket.socket.connect_ex = blocked
from app.modules.job_scam.__main__ import main
raise SystemExit(main())
"""
    result = subprocess.run(
        [sys.executable, "-c", code, "--check-config", "--env-file", str(path)],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == exit_code, result.stderr
    assert json.loads(result.stdout) == {
        "gemini_api_key_configured": bool(key),
        "gemini_model": "offline-model",
        "brave_search_key_configured": False,
    }
    assert "synthetic-private-key" not in result.stdout + result.stderr
