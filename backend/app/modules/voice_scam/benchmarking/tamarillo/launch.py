"""Spawn the controller of the *deployed* tk-tamarillo app; the call runs without this client.

    $env:VSASV_PROTOCOL_DIR = '...'; modal deploy backend/app/modules/voice_scam/benchmarking/tamarillo/modal_app.py
    python backend/app/modules/voice_scam/benchmarking/tamarillo/launch.py <manifest-sha> <run-id> [spent-usd]

Prints the FunctionCall ID. Status: ``python launch.py --status <call-id>``; cancel with
``python launch.py --cancel <call-id>`` (stops the controller; running stage calls end at
their own timeout or can be stopped with ``modal app stop tk-tamarillo``).
"""

import sys
from datetime import datetime

import modal  # type: ignore[import-not-found]

DEADLINE = "2026-12-13T05:30:00+07:00"


def main() -> int:
    if sys.argv[1:2] == ["--status"]:
        call = modal.FunctionCall.from_id(sys.argv[2])
        try:
            print(call.get(timeout=0))
        except TimeoutError:
            print("RUNNING")
        return 0
    if sys.argv[1:2] == ["--cancel"]:
        modal.FunctionCall.from_id(sys.argv[2]).cancel()
        print("cancelled")
        return 0
    manifest_sha, run_id = sys.argv[1], sys.argv[2]
    spent = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    controller = modal.Function.from_name("tk-tamarillo", "controller")
    call = controller.spawn(
        run_id, manifest_sha, spent, datetime.fromisoformat(DEADLINE).timestamp()
    )
    print(call.object_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
