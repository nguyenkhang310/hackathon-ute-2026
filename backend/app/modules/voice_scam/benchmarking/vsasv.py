"""Authenticated, bounded VSASV snapshot access; never accepts terms or bypasses gates."""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from dotenv import dotenv_values

from ..assets import ROOT

REPO = "hustep-lab/VSASV-Dataset"
API = f"https://huggingface.co/api/datasets/{REPO}"


def credential() -> str | None:
    values = {**dotenv_values(ROOT.parents[3] / ".env", interpolate=False), **os.environ}
    for key in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HUGGINGFACE_HUB_TOKEN"):
        if values.get(key):
            return str(values[key]).strip()
    for path in (Path.home() / ".cache/huggingface/token", Path.home() / ".huggingface/token"):
        if path.is_file():
            return path.read_text().strip() or None
    return None


def snapshot(
    client: httpx.Client, *, revision: str | None = None
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if revision is not None and not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Invalid requested dataset revision")
    endpoint = API if revision is None else f"{API}/revision/{revision}"
    response = client.get(endpoint, params={"blobs": "true"})
    codes = {401: "AUTH_REQUIRED", 403: "ACCESS_NOT_GRANTED", 429: "RATE_LIMITED"}
    if response.status_code != 200:
        return {
            "status": codes.get(response.status_code, "SOURCE_UNAVAILABLE"),
            "http_status": response.status_code,
            "dataset": REPO,
        }, None
    payload = response.json()
    actual_revision = payload.get("sha", "")
    if not isinstance(actual_revision, str) or not re.fullmatch(r"[0-9a-f]{40}", actual_revision):
        raise ValueError("Invalid dataset revision")
    if revision is not None and actual_revision != revision:
        raise ValueError("Dataset metadata differs from requested revision")
    files = []
    for item in payload.get("siblings", []):
        name = item.get("rfilename", "")
        if name and not name.startswith("."):
            files.append({"path": name, "size": item.get("size"), "lfs": item.get("lfs")})
    return {
        "status": "METADATA_ONLY",
        "dataset": REPO,
        "revision": actual_revision,
        "gated": payload.get("gated"),
        "files": files,
        "note": "Metadata does not prove protected audio access or benchmark completion",
    }, payload


def download_file(
    client: httpx.Client, metadata: dict[str, Any], name: str, output: Path, max_bytes: int
) -> dict[str, Any]:
    if max_bytes <= 0 or max_bytes > 1024 * 1024 * 1024:
        raise ValueError("Download cap must be between 1 byte and 1 GiB")
    members = {item["path"]: item for item in metadata["files"]}
    relative = Path(name)
    if (
        name not in members
        or relative.is_absolute()
        or ".." in relative.parts
        or relative.suffix.lower()
        not in {".parquet", ".json", ".csv", ".zip", ".tar", ".gz", ".txt", ".wav", ".mp3", ".flac"}
    ):
        raise ValueError("Select a listed dataset shard; arbitrary downloads are forbidden")
    size = members[name].get("size")
    if isinstance(size, int) and size > max_bytes:
        raise ValueError("Shard exceeds download cap; select a smaller shard")
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    destination = output / relative.name
    if destination.exists():
        raise ValueError("Refusing to overwrite an existing download")
    descriptor, temporary_name = tempfile.mkstemp(prefix="vsasv-", suffix=".part", dir=output)
    temporary = Path(temporary_name)
    digest, total = hashlib.sha256(), 0
    revision = metadata["revision"]
    url = f"https://huggingface.co/datasets/{REPO}/resolve/{revision}/{quote(name, safe='/')}"
    try:
        with os.fdopen(descriptor, "wb") as stream:
            # httpx strips Authorization on cross-origin redirects; signed CDN URLs stay private.
            with client.stream("GET", url) as response:
                if response.status_code != 200:
                    return {
                        "status": {
                            401: "AUTH_REQUIRED",
                            403: "ACCESS_NOT_GRANTED",
                            429: "RATE_LIMITED",
                        }.get(response.status_code, "DOWNLOAD_FAILED"),
                        "http_status": response.status_code,
                        "dataset": REPO,
                    }
                declared = response.headers.get("content-length")
                if declared and int(declared) > max_bytes:
                    raise ValueError("Shard exceeds download cap")
                for chunk in response.iter_bytes(chunk_size=65536):
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("Download exceeded byte cap")
                    digest.update(chunk)
                    stream.write(chunk)
        sha256 = digest.hexdigest()
        lfs = members[name].get("lfs") or {}
        expected = lfs.get("sha256") or lfs.get("oid")
        if expected and sha256 != expected.removeprefix("sha256:"):
            raise ValueError("Source checksum mismatch")
        temporary.replace(destination)
        receipt = {
            "status": "DOWNLOADED_NOT_EVALUATED",
            "dataset": REPO,
            "revision": revision,
            "source_file": name,
            "bytes": total,
            "sha256": sha256,
            "source_hash_verified": bool(expected),
            "note": "Archive not extracted or executed; schema/labels need inspection",
        }
        destination.with_suffix(destination.suffix + ".receipt.json").write_text(
            json.dumps(receipt, indent=2) + "\n"
        )
        return receipt
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="VSASV access probe/bounded shard download")
    parser.add_argument("--download-file")
    parser.add_argument("--output", type=Path, default=ROOT / "benchmark-data")
    parser.add_argument("--max-mib", type=int, default=256)
    args = parser.parse_args()
    token = credential()
    if not token:
        print(
            json.dumps(
                {
                    "status": "AUTH_REQUIRED",
                    "dataset": REPO,
                    "next": "Accept dataset conditions yourself and set HF_TOKEN locally",
                }
            )
        )
        return 2
    try:
        with httpx.Client(
            headers={"Authorization": f"Bearer {token}"},
            timeout=30,
            follow_redirects=True,
            max_redirects=5,
        ) as client:
            report, _ = snapshot(client)
            if args.download_file and report["status"] == "METADATA_ONLY":
                report = download_file(
                    client, report, args.download_file, args.output, args.max_mib * 1024 * 1024
                )
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report["status"] in {"METADATA_ONLY", "DOWNLOADED_NOT_EVALUATED"} else 2
    except (httpx.HTTPError, ValueError, OSError):
        # No exception strings: signed redirect URLs or credentials must not reach terminal/logs.
        print(json.dumps({"status": "SOURCE_UNAVAILABLE", "dataset": REPO}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
