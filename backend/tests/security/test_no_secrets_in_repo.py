"""SEC-10: no secret in files git would publish, and no backend key exposed to the browser.

Scans tracked files plus untracked files that are not ignored (what ``git add -A`` would
take). Binary files are skipped. Run before every push.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]

SECRET_PATTERNS = {
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "google_aq_token": re.compile(r"\bAQ\.[0-9A-Za-z_\-]{30,}"),
    "openai_key": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{20,}"),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "slack_token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
}
# A browser-exposed (Vite) variable whose name says it is a secret.
VITE_EXPOSED_RE = re.compile(r"\bVITE_[A-Z0-9_]*(?:KEY|SECRET|TOKEN|PASSWORD)\b\s*[=:]")
SECRET_NAME = re.compile(r"^\s*([A-Z0-9_]*(?:KEY|SECRET|TOKEN|PASSWORD)[A-Z0-9_]*)\s*=\s*(.*)$")
PLACEHOLDER = re.compile(r"^(?:|<.*>|your[-_].*|changeme|xxx+|\.\.\.|\"\"|'')$", re.IGNORECASE)


def find_secrets(text: str) -> list[str]:
    hits = [name for name, pattern in SECRET_PATTERNS.items() if pattern.search(text)]
    if VITE_EXPOSED_RE.search(text):
        hits.append("vite_exposed_secret")
    return hits


def publishable_files() -> list[Path]:
    if shutil.which("git") is None:
        pytest.skip("git not available")
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=REPO,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        pytest.skip("not a git checkout")
    names = [n for n in result.stdout.decode("utf-8", "replace").split("\0") if n]
    return [REPO / n for n in names if (REPO / n).is_file()]


def read_text(path: Path) -> str | None:
    data = path.read_bytes()
    if b"\0" in data[:8000]:
        return None  # binary (audio, images)
    return data.decode("utf-8", "replace")


# ------------------------------------------------------------------ the scanner works


def test_scanner_catches_known_shapes() -> None:
    samples = {
        "google_api_key": "GEMINI_API_KEY=AIza" + "Sy" + "A" * 33,
        "google_aq_token": "token AQ." + "Ab3_" * 10,
        "openai_key": "key = 'sk-" + "x1" * 15 + "'",
        "github_token": "ghp_" + "a1" * 18,
        "aws_access_key": "AKIA" + "ABCDEFGHIJKLMNOP",
        "private_key": "-----BEGIN " + "PRIVATE KEY-----",
        "vite_exposed_secret": "VITE_GEMINI_API" + "_KEY=abc",
    }
    for name, text in samples.items():
        assert name in find_secrets(text), name


def test_scanner_ignores_placeholders_and_docs() -> None:
    assert (
        find_secrets("GEMINI_API_KEY=\nVITE_API_BASE_URL=/api\nkhông lộ key qua VITE_* hoặc bundle")
        == []
    )


# ------------------------------------------------------------------ the repo is clean


def test_no_secret_in_publishable_files() -> None:
    leaks = []
    for path in publishable_files():
        text = read_text(path)
        if text is None:
            continue
        for hit in find_secrets(text):
            leaks.append(f"{path.relative_to(REPO)}: {hit}")
    assert leaks == [], "Secret-like content would be published:\n" + "\n".join(leaks)


def test_no_real_env_file_is_published() -> None:
    env_files = [
        p for p in publishable_files() if p.name.startswith(".env") and p.name != ".env.example"
    ]
    assert env_files == [], [str(p.relative_to(REPO)) for p in env_files]


def test_env_examples_keep_secret_values_empty() -> None:
    bad = []
    for path in publishable_files():
        if path.name != ".env.example":
            continue
        for line in (read_text(path) or "").splitlines():
            match = SECRET_NAME.match(line)
            if match and not PLACEHOLDER.match(match.group(2).strip()):
                bad.append(f"{path.relative_to(REPO)}: {match.group(1)}")
    assert bad == [], bad


def test_local_secret_files_stay_ignored() -> None:
    if shutil.which("git") is None:
        pytest.skip("git not available")
    for name in [".env", "notes/gemini_api_key.md", "backend/.env", "frontend/web/.env.local"]:
        result = subprocess.run(["git", "check-ignore", "-q", name], cwd=REPO, check=False)
        assert result.returncode == 0, f"{name} would not be ignored"
