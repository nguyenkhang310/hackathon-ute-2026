"""Detached, bounded pilot-to-full controller; no retries or implicit resubmission.

Run from repository root with PYTHONPATH=backend and Modal's --detach flag.
Only the two compute workers reserve an H100; dataset waits stay on CPU.
"""

import datetime as dt
import json
import math
import os
import subprocess
import sys
import time

import modal

from app.modules.voice_scam.benchmarking import prepare_shared
from app.modules.voice_scam.benchmarking.ishiki.modal_app import (
    VOLUMES,
    _extract_features,
    _prepare_audio,
    app,
    fit_h100,
    image,
    locks,
    paths,
    progress,
    volume,
)
from app.modules.voice_scam.benchmarking.ishiki.pipeline import (
    MANIFEST_SHA,
    atomic_json,
    full_training_manifest,
)

DEADLINE = "2026-12-13T05:30:00+07:00"
RESERVATIONS = {"controller": 1.0, "pilot": 1.0, "dataset": 1.0,
                "full_audio": 2.0, "full_h100": 3.0}
TIMEOUTS = {"pilot": 600, "dataset": 7200, "full_audio": 7200, "full_h100": 1800}


def poll_call(child):
    """SDK 1.7 poll expiry raises built-in TimeoutError; worker expiry is fatal."""
    try:
        return True, child.get(timeout=0)
    except modal.exception.FunctionTimeoutError:
        raise
    except (TimeoutError, modal.exception.TimeoutError):
        return False, None


def billing_compute_usd() -> float:
    """Use gross metered compute, not credits or billed-zero totals."""
    try:
        workspace = modal.Workspace.from_context()
        # Modal resolves the workspace lazily. The billing call hydrates its name;
        # checking name before this call incorrectly rejects the correct profile.
        summary = workspace.billing.summary(cycle="2026-12")
        if workspace.name != "trungnghia1862":
            raise ValueError("Unexpected workspace")
        amount = float(summary.metered_cost_breakdown["Ephemeral Apps"])
        if not math.isfinite(amount) or amount < 0:
            raise ValueError("Invalid billing summary")
        return amount
    except Exception:
        # Do not print exception strings; they can contain transport credentials.
        raise RuntimeError("BILLING_UNAVAILABLE") from None


def stage_billing(snapshot_usd: float, snapshot_unix: float) -> tuple[float, str]:
    """Container credentials may lack Billing; use a fresh verified submit snapshot.

    No account token is copied into the container. Cumulative worst-case resource
    reservations remain charged even after completion, bounding this run separately
    from eventually consistent usage figures.
    """
    try:
        return billing_compute_usd(), "LIVE_WORKSPACE_API"
    except RuntimeError:
        if (
            not math.isfinite(snapshot_usd) or not 0 <= snapshot_usd <= 1
            or not math.isfinite(snapshot_unix)
            or not 0 <= time.time() - snapshot_unix <= 21600
        ):
            raise RuntimeError("BILLING_UNAVAILABLE") from None
        return snapshot_usd, "VERIFIED_SUBMISSION_SNAPSHOT_AND_RESOURCE_RESERVATIONS"


def pilot_promising(report: dict) -> bool:
    training = report.get("training", {})
    baseline = training.get("baseline_validation", {}).get("roc_auc")
    head = training.get("head_validation", {}).get("roc_auc")
    return bool(
        report.get("status") == "COMPLETED_PILOT_H100"
        and report.get("fresh_process_reload", {}).get("status") == "PASS"
        and training.get("coverage_complete") is True
        and isinstance(baseline, (float, int)) and not isinstance(baseline, bool)
        and isinstance(head, (float, int)) and not isinstance(head, bool)
        and math.isfinite(baseline) and math.isfinite(head)
        and 0 <= baseline <= 1 and 0.5 < head <= 1 and head > baseline
    )


def budget_gate(state: dict, stage: str, now: float, deadline_unix: float,
                billing_usd: float) -> None:
    """Reserve worst-case cost before spawn; never refund uncertain usage."""
    values = (now, deadline_unix, billing_usd, state["billing_start_usd"],
              state["billing_highwater_usd"])
    if not all(math.isfinite(value) and value >= 0 for value in values):
        raise ValueError("Invalid budget/deadline inputs")
    highwater = max(state["billing_highwater_usd"], billing_usd)
    reservations = {**state["reservations"], stage: RESERVATIONS[stage]}
    reserved = sum(reservations.values())
    observed = max(0.0, highwater - state["billing_start_usd"])
    # $29 remaining confirmed by owner; $5 untouched reserve. $1 historical
    # spend is conservative. Cumulative reservations also bound delayed billing.
    if reserved >= 10 or observed + reserved > 24 or 1 + observed + reserved + 5 > 30:
        raise RuntimeError("STOPPED_BUDGET")
    if now + TIMEOUTS.get(stage, 0) + 120 >= deadline_unix:
        raise RuntimeError("STOPPED_DEADLINE")
    state["billing_highwater_usd"] = highwater
    state["reservations"] = reservations


@app.function(
    image=prepare_shared.image, volumes=VOLUMES,
    secrets=[modal.Secret.from_name(os.environ.get("VSASV_HF_SECRET", "huggingface-secret"))],
    cpu=2, memory=8192, timeout=7200, max_containers=1, retries=0,
)
def materialize_full() -> dict:
    # .local executes the existing implementation in this CPU container. App.include
    # would overwrite the pilot's equally named `prepare` registration.
    return prepare_shared.prepare_full.local(MANIFEST_SHA)


@app.function(image=image, volumes=VOLUMES, cpu=4, memory=16384,
              timeout=7200, max_containers=1, retries=0, nonpreemptible=True)
def prepare_full_audio(run_id: str) -> dict:
    return _prepare_audio(run_id, full=True)


@app.function(image=image, volumes=VOLUMES, gpu="H100", cpu=4, memory=16384,
              timeout=1800, max_containers=1, retries=0)
def train_full_h100(run_id: str) -> dict:
    import torch

    from app.modules.voice_scam.benchmarking.ishiki.train import train_head

    if not torch.cuda.is_available() or "H100" not in torch.cuda.get_device_name(0):
        raise RuntimeError("Requested H100 CUDA device is not available")
    volume.reload()
    root, run_dir = paths(run_id)
    entries, digest = full_training_manifest(root, run_dir)
    gpu_report = _extract_features(run_id, require_h100=True)
    result = train_head(
        run_dir, entries, digest, volume.commit, epochs=3, device="cuda",
        early_stopping_patience=1, manifest_path=run_dir / "full_manifest.csv",
    )
    command = (
        "import json; from pathlib import Path; "
        "from app.modules.voice_scam.benchmarking.ishiki.train import verify_head; "
        "print(json.dumps(verify_head(Path(__import__('sys').argv[1]))))"
    )
    checked = subprocess.run(
        [sys.executable, "-B", "-c", command, str(run_dir)], check=True,
        capture_output=True, text=True, timeout=120,
    )
    reloaded = json.loads(checked.stdout)
    if reloaded.get("status") != "PASS" or (
        reloaded.get("checkpoint_sha256") != result["checkpoint_sha256"]
    ):
        raise ValueError("Fresh full checkpoint reload differs")
    report = {"status": "COMPLETED_FULL", "run_id": run_id,
              "manifest_sha256": digest, "training": result,
              "gpu_report": gpu_report, "fresh_process_reload": reloaded}
    atomic_json(run_dir / "full_report.json", report)
    progress(run_dir, "FINISHED", status="COMPLETED_FULL")
    volume.commit()
    return report


@app.function(image=image, volumes=VOLUMES, cpu=0.25, memory=1024,
              timeout=21600, max_containers=1, retries=0, nonpreemptible=True)
def orchestrate_full(run_id: str, pilot_run_id: str = "pilot-h100-v1",
                     source_run_id: str = "pilot-v1", deadline: str = DEADLINE,
                     pilot_call_id: str = "", dataset_call_id: str = "",
                     dataset_app_id: str = "", billing_snapshot_usd: float = -1,
                     billing_snapshot_unix: float = 0) -> dict:
    for identifier in (run_id, pilot_run_id, source_run_id):
        paths(identifier)
    if len({run_id, pilot_run_id, source_run_id}) != 3:
        raise ValueError("Full, pilot H100 and source runs must be distinct")
    lock_key = f"full-controller:{run_id}"
    call_id = modal.current_function_call_id()
    if not locks.put(lock_key, call_id, skip_if_exists=True):
        raise ValueError("Controller exists; inspect its call before recovery")
    try:
        return _run_controller(run_id, pilot_run_id, source_run_id, deadline,
                               pilot_call_id, dataset_call_id, call_id, dataset_app_id,
                               billing_snapshot_usd, billing_snapshot_unix)
    finally:
        locks.pop(lock_key)


def _run_controller(run_id: str, pilot_run_id: str, source_run_id: str, deadline: str,
                    pilot_call_id: str, dataset_call_id: str,
                    controller_call_id: str, dataset_app_id: str = "",
                    billing_snapshot_usd: float = -1, billing_snapshot_unix: float = 0) -> dict:
    def observed_billing():
        return stage_billing(billing_snapshot_usd, billing_snapshot_unix)[0]
    if dataset_app_id and dataset_call_id:
        raise ValueError("Supply either dataset app ID or dataset call ID")
    parsed = dt.datetime.fromisoformat(deadline)
    latest = dt.datetime.fromisoformat(DEADLINE).timestamp()
    if parsed.tzinfo is None or parsed.timestamp() > latest:
        raise ValueError("Deadline needs timezone and cannot exceed approved deadline")
    deadline_unix = parsed.timestamp()
    volume.reload()
    root, run_dir = paths(run_id)
    state_path = run_dir / "full_controller.json"
    identity = {"run_id": run_id, "pilot_run_id": pilot_run_id,
                "source_run_id": source_run_id, "manifest_sha256": MANIFEST_SHA,
                "deadline": deadline, "dataset_app_id": dataset_app_id}
    state = json.loads(state_path.read_text()) if state_path.exists() else {
        **identity, "calls": {}, "results": {}, "reservations": {},
        "billing_start_usd": observed_billing(), "billing_highwater_usd": 0.0,
    }
    if any(state.get(key) != value for key, value in identity.items()):
        raise ValueError("Existing controller configuration differs")
    if state.get("status") in {"FAILED", "STOPPED_BUDGET", "STOPPED_DEADLINE"}:
        raise ValueError("Stopped controller needs manual reconciliation; no automatic retry")
    state["controller_call_id"] = controller_call_id
    state["billing_submission_snapshot_usd"] = billing_snapshot_usd
    state["billing_submission_snapshot_unix"] = billing_snapshot_unix
    state["billing_mode"] = stage_billing(billing_snapshot_usd, billing_snapshot_unix)[1]

    def persist():
        atomic_json(state_path, state)
        volume.commit()

    def submit(name, function, args, existing_id=""):
        if name in state["results"]:
            return
        previous = state["calls"].get(name)
        if existing_id and previous and previous != existing_id:
            raise ValueError("Supplied child ID differs from durable controller record")
        if previous == "SUBMITTING":
            raise ValueError("Ambiguous previous spawn; reconcile call ID manually")
        if previous:
            return
        budget_gate(state, name, time.time(), deadline_unix, observed_billing())
        state["calls"][name] = existing_id or "SUBMITTING"
        persist()
        if not existing_id:
            child = function.spawn(*args)
            state["calls"][name] = child.object_id
            persist()

    def poll(name):
        if name in state["results"]:
            return True
        if name == "dataset" and dataset_app_id:
            volume.reload()
            info = root / "full-v3" / "dataset_info.json"
            if info.exists() and json.loads(info.read_text()).get("status") == "VERIFIED_FULL":
                state["results"][name] = {"status": "VERIFIED_FULL",
                                          "external_app_id": dataset_app_id}
                persist()
                return True
            return False
        child = modal.FunctionCall.from_id(state["calls"][name])
        try:
            completed, result = poll_call(child)
        except modal.exception.FunctionTimeoutError:
            raise RuntimeError("CHILD_TIMEOUT") from None
        if not completed:
            return False
        if not isinstance(result, dict) or result.get("status") in {
            "FAILED", "AUTH_REQUIRED", "PARTIAL", "PROVISIONAL", "RATE_LIMITED",
            "SOURCE_UNAVAILABLE", "ACCESS_NOT_GRANTED",
        }:
            raise RuntimeError("CHILD_INCOMPLETE")
        state["results"][name] = result
        volume.reload()
        persist()
        return True

    def wait(names):
        while True:
            if time.time() + 120 >= deadline_unix:
                raise RuntimeError("STOPPED_DEADLINE")
            if all([poll(name) for name in names]):
                return
            time.sleep(60)

    try:
        budget_gate(state, "controller", time.time(), deadline_unix, observed_billing())
        persist()
        if state.get("status") == "COMPLETED_FULL":
            return state
        pilot_report = paths(pilot_run_id)[1] / "h100_report.json"
        if pilot_report.exists() and not pilot_call_id and "pilot" not in state["calls"]:
            state["results"]["pilot"] = json.loads(pilot_report.read_text())
        submit("pilot", fit_h100, (pilot_run_id, source_run_id), pilot_call_id)
        info_path = root / "full-v3" / "dataset_info.json"
        if info_path.exists() and not dataset_call_id and "dataset" not in state["calls"]:
            if json.loads(info_path.read_text()).get("status") == "VERIFIED_FULL":
                state["results"]["dataset"] = {"status": "VERIFIED_FULL", "reused": True}
        if dataset_app_id:
            # An App ID is not a FunctionCall ID. Observe its committed protocol;
            # never start a second download or guess an unrecorded call identifier.
            state["external_dataset_app_id"] = dataset_app_id
            persist()
        else:
            submit("dataset", materialize_full, (), dataset_call_id)
        state["status"] = "WAITING_PILOT_AND_FULL_DATA"
        persist()
        wait(("pilot", "dataset"))
        if not pilot_promising(state["results"]["pilot"]):
            state["status"] = "STOPPED_VALIDATION_NOT_PROMISING"
            persist()
            return state
        # The source manifest, every row and all provenance are checked before
        # scheduling any full GPU; no final-test score participates in this gate.
        volume.reload()
        full_training_manifest(root, run_dir)
        volume.commit()
        submit("full_audio", prepare_full_audio, (run_id,))
        wait(("full_audio",))
        submit("full_h100", train_full_h100, (run_id,))
        wait(("full_h100",))
        if state["results"]["full_h100"].get("status") != "COMPLETED_FULL":
            raise RuntimeError("FULL_RESULT_INCOMPLETE")
        state["status"] = "COMPLETED_FULL"
        persist()
        return state
    except Exception as exc:
        code = str(exc) if str(exc) in {"STOPPED_BUDGET", "STOPPED_DEADLINE"} else "FAILED"
        state.update(status=code, error_type=type(exc).__name__)
        persist()
        if code in {"STOPPED_BUDGET", "STOPPED_DEADLINE"}:
            for name, child_id in state["calls"].items():
                if name not in state["results"] and child_id != "SUBMITTING":
                    modal.FunctionCall.from_id(child_id).cancel(terminate_containers=True)
        raise RuntimeError(code) from None


@app.local_entrypoint()
def full(run_id: str = "full-v1", pilot_run_id: str = "pilot-h100-v1",
         source_run_id: str = "pilot-v1", pilot_call_id: str = "",
         dataset_call_id: str = "", dataset_app_id: str = ""):
    """With modal run --detach, the CPU controller survives terminal closure."""
    child = orchestrate_full.spawn(run_id, pilot_run_id, source_run_id, DEADLINE,
                                   pilot_call_id, dataset_call_id, dataset_app_id,
                                   billing_compute_usd(), time.time())
    print(json.dumps({"controller_call_id": child.object_id, "run_id": run_id,
                      "app_id": app.app_id, "status": "SUBMITTED"}))


@app.function(image=image, volumes=VOLUMES, cpu=4, memory=16384,
              timeout=3600, max_containers=3, retries=0)
def prepare_full_part(run_id: str, index: int, parts: int) -> dict:
    return _prepare_audio(run_id, full=True, part_index=index, parts=parts)


@app.function(image=image, volumes=VOLUMES, cpu=4, memory=16384,
              timeout=2400, max_containers=3, retries=0)
def prepare_recovery_part(run_id: str, index: int) -> dict:
    """Split only the timed-out third partition; keep the two verified GPU caches."""
    return _prepare_audio(run_id, full=True, part_index=2, parts=3,
                          sub_index=index, sub_parts=3)


@app.function(image=image, volumes=VOLUMES, gpu="H100", cpu=4, memory=16384,
              timeout=1800, max_containers=3, retries=0)
def extract_full_part(run_id: str) -> dict:
    return _extract_features(run_id, require_h100=True)


def merge_feature_parts(run_dir, part_dirs, entries, digest):
    """Verify disjoint shards and restore canonical row order before fitting."""
    import numpy as np

    from app.modules.voice_scam.benchmarking.ishiki.pipeline import (
        MODEL_SHA,
        fingerprint,
        sha256,
    )
    from app.modules.voice_scam.benchmarking.ishiki.train import _read_cache

    arrays = {name: [] for name in ("features", "baseline", "latency_ms", "ids", "conditions")}
    reports, identities, seen = [], [], set()
    preprocessing = None
    for directory in part_dirs:
        identity = json.loads((directory / "prepared.json").read_text())
        report = json.loads((directory / "gpu_report.json").read_text())
        if (report["cache_key"] != identity["cache_key"]
                or report["features_sha256"] != sha256(directory / "features.npz")
                or not report.get("encoder_unchanged")
                or "H100" not in report.get("device", "")):
            raise ValueError("Unverified parallel feature shard")
        if preprocessing is not None and preprocessing != identity["preprocessing"]:
            raise ValueError("Parallel preprocessing identities differ")
        preprocessing = identity["preprocessing"]
        with np.load(directory / "features.npz", allow_pickle=False) as saved:
            actual = list(zip(saved["ids"].tolist(), saved["conditions"].tolist(), strict=True))
            expected = [(row["id"], row["condition"]) for row in identity["rows"]]
            if actual != expected or seen.intersection(actual) or len(set(actual)) != len(actual):
                raise ValueError("Overlapping or reordered parallel feature shard")
            seen.update(actual)
            for name in arrays:
                arrays[name].append(saved[name])
        identities.extend(identity["rows"])
        reports.append(report)
    expected = [
        (entry.id, condition) for entry in entries
        for condition in (("raw", "telephone", "mp3_64k") if entry.split == "test" else ("raw",))
    ]
    lookup = {(row["id"], row["condition"]): i for i, row in enumerate(identities)}
    if seen != set(expected) or len(identities) != len(expected):
        raise ValueError("Parallel cache has missing or foreign cohort rows")
    source_hashes = {entry.id: entry.sha256 for entry in entries}
    if any(row["sha256"] != source_hashes[row["id"]] for row in identities):
        raise ValueError("Parallel audio provenance differs from the locked cohort")
    order = [lookup[pair] for pair in expected]
    rows = [identities[i] for i in order]
    key = fingerprint(digest, MODEL_SHA, preprocessing,
                      [(row["id"], row["sha256"], row["condition"]) for row in rows])
    staged = run_dir / "features.parallel.tmp.npz"
    np.savez(staged, **{name: np.concatenate(values)[order] for name, values in arrays.items()})
    _read_cache(staged, entries)  # Same complete-cohort validator used by training.
    os.replace(staged, run_dir / "features.npz")
    atomic_json(run_dir / "prepared.json", {
        "cache_key": key, "rows": rows, "preprocessing": preprocessing,
        "storage": "verified parallel shard waveforms; no duplicate merged waveform file",
    })
    report = {
        **reports[0], "cache_key": key, "samples": len(rows),
        "features_sha256": sha256(run_dir / "features.npz"),
        "parallel_workers": len(reports), "shards": reports,
        "seconds": max(report["seconds"] for report in reports),
        "gpu_seconds_sum": sum(report["seconds"] for report in reports),
    }
    atomic_json(run_dir / "gpu_report.json", report)
    return report


@app.function(image=image, volumes=VOLUMES, cpu=0.5, memory=2048,
              timeout=10800, max_containers=1, retries=0)
def orchestrate_parallel(run_id: str, workers: int, total_spend_snapshot: float,
                         recovery_source: str = "") -> dict:
    """Bounded independent CPU->H100 chains, followed by one shared head fit."""
    if workers not in (2, 3):
        raise ValueError("Choose two or three independent H100 workers")
    # Includes gross already-recorded compute, Volume and egress; $16 reserves
    # three half-hour H100s, bounded CPU preparation and export, below $25 target.
    if not math.isfinite(total_spend_snapshot) or not 0 <= total_spend_snapshot <= 9:
        raise RuntimeError("STOPPED_BUDGET")
    root, run_dir = paths(run_id)
    volume.reload()
    if run_dir.exists():
        raise ValueError("Parallel run already exists; reconcile before resubmitting")
    run_dir.mkdir(parents=True)
    state = {
        "run_id": run_id, "status": "WAITING_VERIFIED_FULL", "workers": workers,
        "controller_call_id": modal.current_function_call_id(), "calls": {}, "results": {},
        "spend_snapshot_usd": total_spend_snapshot, "additional_reservation_usd": 16,
        "deadline": DEADLINE,
    }
    deadline = dt.datetime.fromisoformat(DEADLINE).timestamp()
    children = {}
    completed_dirs = []
    if recovery_source:
        if workers != 3:
            raise ValueError("Recovery requires three subpartitions")
        source_dir = paths(recovery_source)[1]
        source = json.loads((source_dir / "parallel_controller.json").read_text())
        if source.get("status") != "FAILED" or source.get("workers") != 3:
            raise ValueError("Recovery requires a stopped three-part run")
        for i in (0, 1):
            report = source["results"][f"extract_{i}"]
            if report.get("status") != "GPU_SMOKE_AND_EXTRACTION_VERIFIED":
                raise ValueError("Recovery source lacks completed feature caches")
            completed_dirs.append(paths(f"{recovery_source}-p{i}")[1])
        state["recovery_source"] = recovery_source

    def persist():
        atomic_json(run_dir / "parallel_controller.json", state)
        volume.commit()

    def submit(name, function, *args):
        state["calls"][name] = "SUBMITTING"
        persist()
        child = function.spawn(*args)
        children[name] = child
        state["calls"][name] = child.object_id
        persist()

    def ready(name):
        if name in state["results"]:
            return True
        try:
            completed, result = poll_call(children[name])
        except modal.exception.FunctionTimeoutError:
            raise RuntimeError(f"Worker timed out: {name}") from None
        if not completed:
            return False
        state["results"][name] = result
        volume.reload()
        persist()
        return True

    try:
        persist()
        while True:
            volume.reload()
            if time.time() + 5520 >= deadline:
                raise RuntimeError("STOPPED_DEADLINE")
            info = root / "full-v3" / "dataset_info.json"
            if info.exists() and json.loads(info.read_text()).get("status") == "VERIFIED_FULL":
                break
            time.sleep(20)
        pilot = json.loads((paths("pilot-h100-v1")[1] / "h100_report.json").read_text())
        if not pilot_promising(pilot):
            raise ValueError("Pilot validation gate did not pass")
        entries, digest = full_training_manifest(root, run_dir)
        if recovery_source and source["manifest_sha256"] != digest:
            raise ValueError("Recovery source manifest differs")
        state.update(status="PARALLEL_CPU_AND_H100", manifest_sha256=digest)
        persist()
        part_ids = [f"{run_id}-p{i}" for i in range(workers)]
        for i, part_id in enumerate(part_ids):
            if recovery_source:
                submit(f"prepare_{i}", prepare_recovery_part, part_id, i)
            else:
                submit(f"prepare_{i}", prepare_full_part, part_id, i, workers)
        while len([name for name in state["results"] if name.startswith("extract_")]) < workers:
            if time.time() + 120 >= deadline:
                raise RuntimeError("STOPPED_DEADLINE")
            for i, part_id in enumerate(part_ids):
                if ready(f"prepare_{i}"):
                    if f"extract_{i}" not in children:
                        if time.time() + 1920 >= deadline:
                            raise RuntimeError("STOPPED_DEADLINE")
                        submit(f"extract_{i}", extract_full_part, part_id)
                    ready(f"extract_{i}")
            time.sleep(10)
        volume.reload()
        merge_feature_parts(run_dir, completed_dirs + [paths(p)[1] for p in part_ids],
                            entries, digest)
        state["status"] = "H100_HEAD_TRAINING_AND_BENCHMARK"
        persist()
        submit("train", train_full_h100, run_id)
        while not ready("train"):
            if time.time() + 120 >= deadline:
                raise RuntimeError("STOPPED_DEADLINE")
            time.sleep(10)
        state["status"] = "COMPLETED_FULL"
        persist()
        return state
    except BaseException as exc:
        state.update(status="FAILED", error_type=type(exc).__name__)
        persist()
        for name, child in children.items():
            if name not in state["results"]:
                child.cancel(terminate_containers=True)
        raise


@app.local_entrypoint()
def parallel(run_id: str = "full-parallel-v1", workers: int = 3, recovery_source: str = ""):
    workspace = modal.Workspace.from_context()
    summary = workspace.billing.summary(cycle="2026-12")
    if workspace.name != "trungnghia1862":
        raise ValueError("Unexpected workspace")
    total = float(sum(summary.metered_cost_breakdown.values()))
    child = orchestrate_parallel.spawn(run_id, workers, total, recovery_source)
    print(json.dumps({"app_id": app.app_id, "controller_call_id": child.object_id,
                      "run_id": run_id, "workers": workers, "spend_snapshot_usd": total}))
