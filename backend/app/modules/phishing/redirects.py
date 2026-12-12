"""Explicit opt-in, root-only redirect inspection outside the offline URL core."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
from uuid import uuid4

from app.modules.phishing.rules import URLValidationError
from app.modules.phishing.threats import _external_root

# Official Python image, resolved/pinned 12/12/2026. Never pull from HTTP requests.
WORKER_IMAGE = "python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
_WORKER = Path(__file__).with_name("redirect_worker.py")
_ERRORS = {"BLOCKED_INPUT", "BLOCKED_ADDRESS", "INVALID_RESPONSE", "TIMEOUT", "UNAVAILABLE"}


async def docker_probe(url: str) -> dict[str, Any]:
    name = "sentinal-redirect-" + uuid4().hex
    process = None
    try:
        process = await asyncio.create_subprocess_exec(
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "-i",
            "--name",
            name,
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--memory=64m",
            "--memory-swap=64m",
            "--cpus=0.25",
            "--pids-limit=16",
            "--network=bridge",
            "--log-driver=none",
            WORKER_IMAGE,
            "python",
            "-I",
            "-B",
            "-c",
            _WORKER.read_text(encoding="utf-8"),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        async with asyncio.timeout(9):
            output, _ = await process.communicate(url.encode("ascii"))
        if process.returncode != 0 or len(output) > 8192:
            return {"error": "UNAVAILABLE"}
        value = json.loads(output)
        if not isinstance(value, dict):
            return {"error": "INVALID_RESPONSE"}
        return value
    except TimeoutError:
        return {"error": "TIMEOUT"}
    except (OSError, ValueError):
        return {"error": "UNAVAILABLE"}
    finally:
        # Also runs on cancellation: kill the named worker, not other containers.
        if process is not None:
            cleanup = None
            try:
                cleanup = await asyncio.create_subprocess_exec(
                    "docker",
                    "rm",
                    "-f",
                    name,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                async with asyncio.timeout(3):
                    await cleanup.wait()
            except (OSError, TimeoutError):
                pass
            finally:
                if cleanup is not None and cleanup.returncode is None:
                    cleanup.kill()
                    await cleanup.wait()
            if process.returncode is None:
                process.kill()
                await process.wait()


async def inspect_redirects(
    url: str,
    *,
    enabled: bool = False,
    probe: Callable[[str], Awaitable[dict[str, Any]]] = docker_probe,
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "status": "DISABLED",
        "hops": [],
        "cross_domain": False,
        "limitations_vi": [
            "Chỉ HEAD URL gốc công khai; không gửi path/query, không JS/cookie/nội dung trang.",
            "HEAD có thể khác trình duyệt. Chuyển miền chưa chứng minh lừa đảo.",
        ],
    }
    if not enabled:
        return report
    current, visited = url, set()
    try:
        async with asyncio.timeout(30):
            for _ in range(4):
                root = _external_root(current)
                if root is None:
                    report["status"] = "SKIPPED_SENSITIVE"
                    break
                if root in visited:
                    report["status"] = "LOOP"
                    break
                visited.add(root)
                result = await probe(root)
                if "error" in result:
                    report["status"] = (
                        result["error"] if result["error"] in _ERRORS else "UNAVAILABLE"
                    )
                    break
                code, location = result.get("status_code"), result.get("location")
                if (
                    type(code) is not int
                    or not 100 <= code <= 599
                    or (
                        location is not None
                        and (not isinstance(location, str) or len(location) > 2048)
                    )
                ):
                    report["status"] = "INVALID_RESPONSE"
                    break
                report["hops"].append({"origin": root.rstrip("/"), "status_code": code})
                if code not in {301, 302, 303, 307, 308}:
                    report["status"] = "COMPLETE" if code < 400 else "HTTP_ERROR"
                    break
                if not location:
                    report["status"] = "INVALID_RESPONSE"
                    break
                current = urljoin(root, location)
            else:
                report["status"] = "HOP_LIMIT"
    except URLValidationError:
        report["status"] = "BLOCKED_INPUT"
    except TimeoutError:
        report["status"] = "TIMEOUT"
    except Exception:
        report["status"] = "UNAVAILABLE"
    from app.modules.phishing.rules import _PSL, validate_url

    domains = {
        _PSL(validate_url(h["origin"]).hostname).top_domain_under_public_suffix
        for h in report["hops"]
    }
    report["cross_domain"] = len(domains) > 1
    return report
