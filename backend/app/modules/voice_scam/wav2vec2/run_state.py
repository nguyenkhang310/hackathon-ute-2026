"""Atomic progress and fixed financial/deadline limits for the private run."""

import json
import math
import os
import re
import time
from datetime import UTC, datetime

from .spec import MODEL_ID

TRAINING_DEADLINE = int(datetime.fromisoformat("2026-12-13T05:30:00+07:00").timestamp())
GPU_RATE = 0.001192
CPU_RATE = 0.0000131
RAM_RATE = 0.00000222
GPU_COMPUTE_RATE = GPU_RATE + 4 * CPU_RATE + 12 * RAM_RATE
RETRYABLE_NAMES = {
    "ConnectionError",
    "ConnectError",
    "RemoteProtocolError",
    "ReadTimeout",
    "ServiceError",
    "InternalFailure",
    "SandboxTerminatedError",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def limits(metered, deadline, requested=10.0, now=None):
    if not all(math.isfinite(number) and number >= 0 for number in (metered, requested)):
        raise ValueError("A verified billing summary and a finite run cap are required")
    remaining = min(requested, 30 - 5 - metered)
    # One dollar inside the hard cap covers bounded CPU, storage, and egress costs.
    gpu = max(0, math.floor((remaining - 1) / GPU_COMPUTE_RATE))
    available_seconds = int(deadline - (time.time() if now is None else now)) - 300
    return min(7200, gpu, max(0, available_seconds)), round(max(0, remaining), 6)


def safe_id(value):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
        raise ValueError("Invalid private run ID")
    return value


class Progress:
    def __init__(self, path, commit, details=None):
        self.path = path
        self.commit = commit
        self.details = details or {}
        self.last = 0

    def emit(self, stage, status="RUNNING", *, force=True, **details):
        now = time.time()
        if not force and now - self.last < 60:
            return
        event = {
            "model": MODEL_ID,
            "stage": stage,
            "status": status,
            "epoch": None,
            "global_step": 0,
            "samples_processed": 0,
            "total_samples": 0,
            "loss": None,
            "samples_per_second": None,
            "gpu_memory_gb": None,
            "eta_minutes": None,
            "estimated_cost_usd": None,
            "timestamp_utc": datetime.fromtimestamp(now, tz=UTC).isoformat(),
            "app_id": os.getenv("MODAL_APP_ID"),
            **self.details,
            **details,
        }
        atomic_json(self.path, event)
        print(json.dumps(event, allow_nan=False), flush=True)
        self.last = now
        self.commit()
        return event
