"""Submit to the deployed CPU controller and exit once Modal returns a call ID."""

import argparse
import json
import subprocess
import time
from datetime import datetime

import modal

APP = "shipcode-nk-wav2vec2-autonomous"
DEADLINE = int(datetime.fromisoformat("2026-12-13T05:30:00+07:00").timestamp())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--manifest-sha", required=True)
    parser.add_argument("--resume-stopped", default="")
    parser.add_argument("--epochs", type=int, default=2, choices=(1, 2))
    parser.add_argument("--budget", type=float, default=10)
    parser.add_argument("--wait-replica", action="store_true")
    args = parser.parse_args()
    if time.time() >= DEADLINE:
        parser.error("Training deadline has passed")
    apps = json.loads(subprocess.check_output(["modal", "app", "list", "--json", "--limit", "100"]))
    found = [row for row in apps if row["description"] == APP and row["state"] == "deployed"]
    if len(found) != 1:
        parser.error("Deploy the unique private training App before submitting")
    if args.resume_stopped and not any(
        row["app_id"] == args.resume_stopped and row["state"] == "stopped" for row in apps
    ):
        parser.error("Check that the previous controller App has stopped")
    billing = json.loads(subprocess.check_output(["modal", "billing", "summary", "--json"]))
    owner = found[0]["app_id"]
    call = modal.Function.from_name(APP, "controller").spawn(
        args.run_id,
        args.manifest_sha,
        float(billing["metered_cost"]),
        args.wait_replica,
        args.epochs,
        args.budget,
        DEADLINE,
        owner,
        args.resume_stopped,
    )
    print(json.dumps({"app_id": owner, "function_call_id": call.object_id, "run_id": args.run_id}))


if __name__ == "__main__":
    main()
