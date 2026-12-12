"""Trusted model selection and explicit, checksum-verified asset installation."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / "model_manifest.json").read_text(encoding="utf-8"))
WEIGHT_KEY = MANIFEST["checkpoint"]["asset"]
SOURCE_MAX_BYTES = 2_000_000


@dataclass(frozen=True)
class ModelSpec:
    """An adapter and manifest reviewed with the server deployment."""

    worker_module: str
    manifest: dict[str, Any]

    @property
    def model_id(self) -> str:
        return cast(str, self.manifest["model_id"])

    @property
    def display_name(self) -> str:
        return cast(str, self.manifest["display_name"])

    @property
    def revision(self) -> str:
        return cast(str, self.manifest["revision"])

    @property
    def weights_sha256(self) -> str:
        key = self.manifest["checkpoint"]["asset"]
        return cast(str, self.manifest["assets"][key]["sha256"])


BASELINE_MODEL = ModelSpec(worker_module="app.modules.voice_scam.local", manifest=MANIFEST)
ISHIKI_MODEL = ModelSpec(
    worker_module="app.modules.voice_scam.ishiki_local",
    manifest={
        "model_id": "ishiki-deepfake-0.5-compact",
        "display_name": "Ishiki Compact",
        "revision": "e318dc00cb9f4595dc688e54b1d276eee927bc79",
        "checkpoint": {"asset": "best_checkpoint/model.safetensors"},
        "assets": {
            "best_checkpoint/model.safetensors": {
                "sha256": "c586ee5e261fafee67ab15713e5e652939137462c2b7ed10457e810ce33558d4",
            },
            "best_checkpoint/artifact.json": {
                "sha256": "f4ecd04d5dc5bea61b4d8297ce213136b8e522ab41da615d1a736cfa2cc6b64c",
            },
            "threshold.json": {
                "sha256": "dd927b47713ec4f9cbaf3dfd689841057dc1a1e80d6cd480487a5f1398a77040",
            },
        },
    },
)
MODELS = {model.model_id: model for model in (BASELINE_MODEL, ISHIKI_MODEL)}
PENDING_MODELS = frozenset(
    {"tamarillo-voice-deepfake-guard", "w2v2-aasist"}
)


def select_model() -> ModelSpec:
    """Read only a server-set ID. A manifest cannot specify executable code."""
    model_id = os.environ.get("VOICE_MODEL_ID", BASELINE_MODEL.model_id)
    if model_id in PENDING_MODELS:
        raise ValueError("MODEL_ADAPTER_UNAVAILABLE")
    if model_id not in MODELS:
        raise ValueError("MODEL_SELECTION_INVALID")
    return MODELS[model_id]


def _is_reparse_point(info: os.stat_result) -> bool:
    return bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _check_directory(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or _is_reparse_point(info):
        raise ValueError("MODEL_ASSET_MISSING")


def _read_asset(path: Path, max_bytes: int) -> bytes:
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or _is_reparse_point(before):
            raise ValueError("MODEL_ASSET_MISSING")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(opened.st_mode)
                or not os.path.samestat(before, opened)
                or not 0 < opened.st_size <= max_bytes
            ):
                raise ValueError("MODEL_ASSET_MISSING")
            data = stream.read(max_bytes + 1)
    except OSError:
        raise ValueError("MODEL_ASSET_MISSING") from None
    if len(data) != opened.st_size or len(data) > max_bytes:
        raise ValueError("MODEL_ASSET_MISSING")
    return data


def verified_asset_bytes(key: str, *, model: ModelSpec = BASELINE_MODEL) -> bytes:
    meta = model.manifest["assets"][key]
    relative = Path(key)
    if relative.anchor or ".." in relative.parts:
        raise ValueError("MODEL_ASSET_MISSING")
    path = ROOT
    try:
        for part in relative.parts[:-1]:
            path = path / part
            _check_directory(path)
    except OSError:
        raise ValueError("MODEL_ASSET_MISSING") from None
    checkpoint = model.manifest["checkpoint"]
    max_bytes = checkpoint["max_bytes"] if key == checkpoint["asset"] else SOURCE_MAX_BYTES
    data = _read_asset(path / relative.name, max_bytes)
    if hashlib.sha256(data).hexdigest() != meta["sha256"]:
        raise ValueError("MODEL_CHECKSUM_MISMATCH")
    return data


def verified_asset(key: str) -> Path:
    verified_asset_bytes(key)
    return ROOT / key


def install_weights() -> Path:
    path = ROOT / WEIGHT_KEY
    path.parent.mkdir(mode=0o700, exist_ok=True)
    _check_directory(path.parent)
    revision = BASELINE_MODEL.revision
    source = MANIFEST["assets"][WEIGHT_KEY]["source"]
    url = f"https://raw.githubusercontent.com/clovaai/aasist/{revision}/{source}"
    max_bytes = MANIFEST["checkpoint"]["max_bytes"]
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
                str(max_bytes),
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
        digest = hashlib.sha256(_read_asset(temporary, max_bytes)).hexdigest()
        if digest != BASELINE_MODEL.weights_sha256:
            raise ValueError("MODEL_CHECKSUM_MISMATCH")
        temporary.replace(path)
        return verified_asset(WEIGHT_KEY)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    install_weights()
    print("AASIST-L: installed and SHA-256 verified")
