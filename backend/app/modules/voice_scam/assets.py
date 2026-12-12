"""Explicit, checksum-verified model installation. Never downloads during inference."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / "model_manifest.json").read_text())
WEIGHT_KEY = ".models/AASIST-L.pth"


def verified_asset(key: str) -> Path:
    path = ROOT / key
    expected = MANIFEST["assets"][key]["sha256"]
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
        raise ValueError("MODEL_ASSET_MISSING")
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("MODEL_CHECKSUM_MISMATCH")
    return path


def install_weights() -> Path:
    path = ROOT / WEIGHT_KEY
    path.parent.mkdir(mode=0o700, exist_ok=True)
    revision = MANIFEST["revision"]
    source = MANIFEST["assets"][WEIGHT_KEY]["source"]
    url = f"https://raw.githubusercontent.com/clovaai/aasist/{revision}/{source}"
    descriptor, name = tempfile.mkstemp(dir=path.parent, suffix=".part")
    os.close(descriptor)
    temporary = Path(name)
    try:
        subprocess.run(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--location",
                "--max-time",
                "30",
                "--max-filesize",
                "2000000",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                url,
                "--output",
                str(temporary),
            ],
            check=True,
            capture_output=True,
            timeout=35,
        )
        expected = MANIFEST["assets"][WEIGHT_KEY]["sha256"]
        if hashlib.sha256(temporary.read_bytes()).hexdigest() != expected:
            raise ValueError("MODEL_CHECKSUM_MISMATCH")
        temporary.replace(path)
        return verified_asset(WEIGHT_KEY)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    install_weights()
    print("AASIST-L: installed and SHA-256 verified")
