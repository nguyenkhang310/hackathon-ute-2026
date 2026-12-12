"""Local checks for Ishiki cache identity, resume and the automatic training gate."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from app.modules.voice_scam.benchmarking.ishiki import pipeline

MANIFEST_SHA = "a" * 64
MODEL_SHA = "b" * 64
PREPROCESSING = "mono/16k/padded/fp32:v1"


def test_modal_poll_timeout_is_pending_but_worker_timeout_is_fatal():
    import modal

    from app.modules.voice_scam.benchmarking.ishiki.full_run import poll_call

    class Call:
        def __init__(self, error=None):
            self.error = error

        def get(self, timeout):
            assert timeout == 0
            if self.error:
                raise self.error
            return {"status": "DONE"}

    for error in (TimeoutError(), modal.exception.TimeoutError()):
        assert poll_call(Call(error)) == (False, None)
    assert poll_call(Call()) == (True, {"status": "DONE"})
    with pytest.raises(modal.exception.FunctionTimeoutError):
        poll_call(Call(modal.exception.FunctionTimeoutError()))


@pytest.mark.parametrize("parts", [1, 2, 3])
def test_parallel_entry_ownership_is_exhaustive_disjoint_and_balanced(parts):
    from app.modules.voice_scam.benchmarking.ishiki.modal_app import partition_entries

    entries = list(range(101))
    shards = [partition_entries(entries, index, parts) for index in range(parts)]
    assert sorted(value for shard in shards for value in shard) == entries
    assert sum(len(shard) for shard in shards) == len(set(entries))
    assert max(map(len, shards)) - min(map(len, shards)) <= 1
    assert shards == [partition_entries(entries, index, parts) for index in range(parts)]
    for index in (-1, parts):
        with pytest.raises(ValueError, match="Invalid extraction partition"):
            partition_entries(entries, index, parts)


def test_recovery_subparts_preserve_original_cohort_without_repeating_completed_parts():
    from app.modules.voice_scam.benchmarking.ishiki.modal_app import partition_entries

    entries = list(range(50000))
    completed = [partition_entries(entries, i, 3) for i in (0, 1)]
    missing = partition_entries(entries, 2, 3)
    recovered = [partition_entries(missing, i, 3) for i in range(3)]
    merged = [row for part in completed + recovered for row in part]
    assert sorted(merged) == entries
    assert len(merged) == len(set(merged))
    assert max(map(len, recovered)) - min(map(len, recovered)) <= 1


def test_audio_prefetch_preserves_order_and_propagates_invalid_audio():
    from app.modules.voice_scam.benchmarking.ishiki.modal_app import prefetch_audio

    assert list(prefetch_audio(range(31), lambda i: i * 2)) == list(range(0, 62, 2))
    assert list(prefetch_audio([], lambda i: i)) == []

    def invalid(i):
        if i == 2:
            raise ValueError("Audio checksum differs")
        return i

    with pytest.raises(ValueError, match="checksum"):
        list(prefetch_audio(range(5), invalid))
    with pytest.raises(ValueError, match="concurrency"):
        list(prefetch_audio(range(5), invalid, workers=9))


def test_parallel_merge_restores_order_and_rejects_missing_overlap_and_corruption(tmp_path):
    import numpy as np

    from app.modules.voice_scam.benchmarking.ishiki.full_run import merge_feature_parts
    from app.modules.voice_scam.benchmarking.ishiki.modal_app import partition_entries
    from app.modules.voice_scam.benchmarking.manifest import Entry

    entries = [
        Entry(str(i), "audio.wav", "bonafide", "test" if i >= 6 else "train",
              str(i), str(i), str(i) * 64, "fixture", "r") for i in range(9)
    ]
    directories = []
    for index in range(3):
        directory = tmp_path / f"part-{index}"
        directory.mkdir()
        rows = [
            {"id": entry.id, "sha256": entry.sha256, "condition": condition}
            for entry in partition_entries(entries, index, 3)
            for condition in (("raw", "telephone", "mp3_64k")
                              if entry.split == "test" else ("raw",))
        ]
        features = np.array([[int(row["id"])] * 14 for row in rows], dtype=np.float32)
        np.savez(directory / "features.npz", features=features,
                 baseline=np.zeros(len(rows), dtype=np.float32),
                 latency_ms=np.ones(len(rows)), ids=np.array([row["id"] for row in rows]),
                 conditions=np.array([row["condition"] for row in rows]))
        pipeline.atomic_json(directory / "prepared.json", {
            "rows": rows, "cache_key": f"key-{index}", "preprocessing": PREPROCESSING,
        })
        pipeline.atomic_json(directory / "gpu_report.json", {
            "cache_key": f"key-{index}", "features_sha256": pipeline.sha256(
                directory / "features.npz"), "encoder_unchanged": True,
            "device": "NVIDIA H100", "seconds": 1,
        })
        directories.append(directory)
    run = tmp_path / "merged"
    run.mkdir()
    result = merge_feature_parts(run, directories, entries, MANIFEST_SHA)
    assert result["parallel_workers"] == 3 and result["samples"] == 15
    with np.load(run / "features.npz", allow_pickle=False) as saved:
        assert saved["ids"].tolist() == [str(i) for i in range(6)] + [
            str(i) for i in range(6, 9) for _ in range(3)
        ]
        assert saved["features"][:, 0].tolist() == list(range(6)) + [
            i for i in range(6, 9) for _ in range(3)
        ]
    for bad in (directories[:2], [directories[0], directories[0], directories[2]]):
        with pytest.raises(ValueError, match="missing|Overlapping"):
            merge_feature_parts(run, bad, entries, MANIFEST_SHA)
    with (directories[0] / "features.npz").open("ab") as stream:
        stream.write(b"corruption")
    with pytest.raises(ValueError, match="Unverified"):
        merge_feature_parts(run, directories, entries, MANIFEST_SHA)


def test_billing_snapshot_requires_recent_verified_low_spend(monkeypatch):
    from app.modules.voice_scam.benchmarking.ishiki import full_run

    def unavailable():
        raise RuntimeError("BILLING_UNAVAILABLE")

    monkeypatch.setattr(full_run, "billing_compute_usd", unavailable)
    monkeypatch.setattr(full_run.time, "time", lambda: 30000)
    amount, mode = full_run.stage_billing(0.8, 29900)
    assert amount == 0.8 and mode.startswith("VERIFIED_SUBMISSION")
    for amount, timestamp in ((-1, 29900), (2, 29900), (float("nan"), 29900),
                              (0.8, 1), (0.8, 30001)):
        with pytest.raises(RuntimeError, match="BILLING_UNAVAILABLE"):
            full_run.stage_billing(amount, timestamp)


def test_billing_live_read_takes_priority_over_snapshot(monkeypatch):
    from app.modules.voice_scam.benchmarking.ishiki import full_run

    monkeypatch.setattr(full_run, "billing_compute_usd", lambda: 1.5)
    assert full_run.stage_billing(-1, 0) == (1.5, "LIVE_WORKSPACE_API")


@pytest.fixture()
def full_protocol(tmp_path, monkeypatch):
    root = tmp_path / "protocol"
    source = root / "full-v3"
    source.mkdir(parents=True)
    parent = root / "dataset_manifest.jsonl"
    parent.write_bytes(b"immutable parent\n")
    parent_sha = pipeline.sha256(parent)
    monkeypatch.setattr(pipeline, "MANIFEST_SHA", parent_sha)
    rows = []
    revision = "92de668616780ed4f3d7f58a82262f82b56b4557"
    for split in ("train", "validation", "calibration", "test"):
        for label in ("bonafide", "spoof"):
            identity = f"{split}-{label}"
            rows.append(
                {
                    "sample_id": identity,
                    "path": f"audio/{identity}.wav",
                    "binary_label": label,
                    "partition": split,
                    "pilot_partition": "train",
                    "speaker_id": identity,
                    "audio_sha256": hashlib.sha256(identity.encode()).hexdigest(),
                    "dataset": "hustep-lab/VSASV-Dataset",
                    "dataset_revision": revision,
                    "utt_type": "bonafide" if label == "bonafide" else "voice_conversion",
                    "status": "VERIFIED",
                }
            )
    manifest = source / "dataset_manifest.jsonl"
    manifest.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    info = {
        "status": "VERIFIED_FULL",
        "parent_manifest_sha256": parent_sha,
        "dataset_revision": revision,
        "manifest_sha256": pipeline.sha256(manifest),
    }
    pipeline.atomic_json(source / "dataset_info.json", info)
    return root, tmp_path / "run", info


def test_full_view_uses_full_partitions_and_preserves_parent(full_protocol):
    root, run, _ = full_protocol
    before = (root / "dataset_manifest.jsonl").read_bytes()
    entries, digest = pipeline.full_training_manifest(root, run, expected_samples=8)
    assert {entry.split for entry in entries} == {"train", "validation", "calibration", "test"}
    assert len(entries) == 8 and digest == pipeline.sha256(run / "full_manifest.csv")
    assert (root / "dataset_manifest.jsonl").read_bytes() == before
    assert pipeline.full_training_manifest(root, run, expected_samples=8)[1] == digest
    (run / "full_manifest.csv").write_bytes(b"different existing protocol\n")
    with pytest.raises(ValueError, match="Existing full training manifest differs"):
        pipeline.full_training_manifest(root, run, expected_samples=8)
    assert (run / "full_manifest.csv").read_bytes() == b"different existing protocol\n"


@pytest.mark.parametrize(
    "field", ["status", "parent_manifest_sha256", "dataset_revision", "manifest_sha256"]
)
def test_full_view_rejects_unverified_or_changed_identity(full_protocol, field):
    root, run, info = full_protocol
    info[field] = "invalid"
    pipeline.atomic_json(root / "full-v3" / "dataset_info.json", info)
    with pytest.raises(ValueError, match="not verified"):
        pipeline.full_training_manifest(root, run, expected_samples=8)
    assert not (run / "full_manifest.csv").exists()


def test_adapter_identity_normalizes_git_line_endings_but_rejects_code_changes(tmp_path):
    for name in ("_runtime.py", "adapter.py"):
        (tmp_path / name).write_bytes(b"first\nsecond\n")
    identity = pipeline.adapter_preprocessing(tmp_path)
    for name in ("_runtime.py", "adapter.py"):
        (tmp_path / name).write_bytes(b"first\r\nsecond\r\n")
    assert pipeline.adapter_preprocessing(tmp_path) == identity
    (tmp_path / "adapter.py").write_bytes(b"first\nchanged\n")
    assert pipeline.adapter_preprocessing(tmp_path) != identity


def test_cache_fingerprint_changes_when_its_inputs_change():
    items = [("first", "c" * 64, "raw"), ("second", "d" * 64, "raw")]
    digest = pipeline.fingerprint(MANIFEST_SHA, MODEL_SHA, PREPROCESSING, items)

    assert len(digest) == 64
    assert pipeline.fingerprint(MANIFEST_SHA, MODEL_SHA, PREPROCESSING, list(items)) == digest
    variants = [
        ("e" * 64, MODEL_SHA, PREPROCESSING, items),
        (MANIFEST_SHA, "e" * 64, PREPROCESSING, items),
        (MANIFEST_SHA, MODEL_SHA, "mono/16k/padded/bf16:v1", items),
        (MANIFEST_SHA, MODEL_SHA, PREPROCESSING, list(reversed(items))),
        (MANIFEST_SHA, MODEL_SHA, PREPROCESSING, [("other", items[0][1], "raw"), items[1]]),
        (MANIFEST_SHA, MODEL_SHA, PREPROCESSING, [("first", "e" * 64, "raw"), items[1]]),
        (MANIFEST_SHA, MODEL_SHA, PREPROCESSING, [("first", items[0][1], "telephone"), items[1]]),
    ]
    assert all(pipeline.fingerprint(*inputs) != digest for inputs in variants)


def test_cache_allows_codec_variants_but_rejects_duplicate_scores():
    raw = ("first", "c" * 64, "raw")
    telephone = ("first", "c" * 64, "telephone")
    assert pipeline.fingerprint(MANIFEST_SHA, MODEL_SHA, PREPROCESSING, [raw, telephone])
    with pytest.raises(ValueError, match="Duplicate"):
        pipeline.fingerprint(MANIFEST_SHA, MODEL_SHA, PREPROCESSING, [raw, raw])


def test_resume_identity_rejects_cross_run_state():
    configuration = {"epochs": 2, "batch_size": 32}
    identity = {
        "model_sha256": MODEL_SHA,
        "manifest_sha256": MANIFEST_SHA,
        "preprocessing": PREPROCESSING,
        "config": configuration,
    }
    pipeline.validate_resume(dict(reversed(list(identity.items()))), identity)

    conflicting = [
        {**identity, "model_sha256": "e" * 64},
        {**identity, "manifest_sha256": "e" * 64},
        {**identity, "preprocessing": PREPROCESSING + ":changed"},
        {**identity, "config": {**configuration, "batch_size": 16}},
        {**identity, "unknown_field": True},
        {key: value for key, value in identity.items() if key != "manifest_sha256"},
    ]
    for saved in conflicting:
        with pytest.raises(ValueError):
            pipeline.validate_resume(saved, identity)


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({}, "READY"),
        ({"spent_usd": 24.50, "reserved_job_usd": 0.40}, "READY"),
        ({"spent_usd": 24.50, "reserved_job_usd": 0.50}, "READY"),
        ({"spent_usd": 24.50, "reserved_job_usd": 0.60}, "STOPPED_BUDGET"),
        ({"spent_usd": 25.01, "reserved_job_usd": 0}, "STOPPED_BUDGET"),
        ({"now": 2001}, "STOPPED_DEADLINE"),
        ({"now": 1980}, "STOPPED_DEADLINE"),
        ({"now": 1940}, "STOPPED_DEADLINE"),
    ],
)
def test_gate_counts_used_credit_and_time_remaining(overrides, expected):
    inputs = {
        "now": 1000,
        "deadline": 2000,
        "estimated_seconds": 60,
        "spent_usd": 5,
        "reserved_job_usd": 1,
    }
    assert pipeline.gate(**(inputs | overrides)) == expected


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("now", float("nan")),
        ("deadline", float("inf")),
        ("estimated_seconds", float("nan")),
        ("estimated_seconds", -1),
        ("spent_usd", float("-inf")),
        ("spent_usd", -1),
        ("reserved_job_usd", float("nan")),
        ("budget_usd", float("inf")),
        ("reserve_usd", float("nan")),
    ],
)
def test_gate_rejects_invalid_estimates(field, value):
    inputs = {
        "now": 1000,
        "deadline": 2000,
        "estimated_seconds": 60,
        "spent_usd": 5,
        "reserved_job_usd": 1,
    }
    with pytest.raises(ValueError):
        pipeline.gate(**(inputs | {field: value}))


@pytest.mark.parametrize(
    "override",
    [
        {"full_verified": False},
        {"pilot_completed": False},
        {"reloaded": False},
        {"finite": False},
        {"coverage": 0.49},
        {"validation_auc": 0.30},
        {"validation_auc": 0.60},
        {"resources_ready": False},
    ],
)
def test_full_requires_all_independent_conditions(override):
    inputs = {
        "full_verified": True,
        "pilot_completed": True,
        "reloaded": True,
        "finite": True,
        "coverage": 1.0,
        "baseline_auc": 0.65,
        "validation_auc": 0.80,
        "resources_ready": True,
    }
    assert pipeline.full_decision(**inputs)["status"] == "ELIGIBLE"
    decision = pipeline.full_decision(**(inputs | override))
    assert decision["status"] == "BLOCKED"
    assert decision["reasons"]


def test_progress_replaces_old_snapshot_only_with_valid_json(tmp_path):
    path = tmp_path / "run" / "progress.json"
    pipeline.atomic_json(path, {"stage": "PILOT", "loss": 0.25})
    first = path.read_bytes()
    with pytest.raises(ValueError):
        pipeline.atomic_json(path, {"stage": "PILOT", "loss": float("nan")})
    assert path.read_bytes() == first

    pipeline.atomic_json(path, {"stage": "PILOT", "loss": 0.2})
    assert json.loads(path.read_text(encoding="utf-8"))["loss"] == 0.2
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("failure", ["deadline", "worker_timeout", "connection"])
def test_controller_rereads_same_call_and_handles_second_read_failure(
    tmp_path, monkeypatch, failure
):
    from app.modules.voice_scam.benchmarking.ishiki import modal_app

    outcomes = [ConnectionError("temporary transport failure")]
    outcomes.append(
        {
            "deadline": modal_app.modal.exception.TimeoutError("deadline reached"),
            "worker_timeout": modal_app.modal.exception.FunctionTimeoutError("worker timed out"),
            "connection": ConnectionError("transport still unavailable"),
        }[failure]
    )
    if failure == "connection":
        outcomes.append(ConnectionError("read retry limit"))
    reads = []
    cancellations = []
    spawns = []

    def get_result(*, timeout):
        reads.append(timeout)
        raise outcomes.pop(0)

    child = SimpleNamespace(
        object_id="fc-offline-test",
        get=get_result,
        cancel=lambda **kwargs: cancellations.append(kwargs),
    )

    def spawn(run_id):
        spawns.append(run_id)
        if len(spawns) > 1:
            raise ValueError("confirmed worker timeout allows a new spawn")
        return child

    monkeypatch.setattr(modal_app, "paths", lambda run_id: (tmp_path, tmp_path / run_id))
    monkeypatch.setattr(
        modal_app, "volume", SimpleNamespace(reload=lambda: None, commit=lambda: None)
    )
    monkeypatch.setattr(modal_app, "progress", lambda *args, **kwargs: None)
    monkeypatch.setattr(modal_app, "prepare", SimpleNamespace(spawn=spawn))
    expected = {
        "deadline": (RuntimeError, "STOPPED_DEADLINE"),
        "worker_timeout": (ValueError, "confirmed worker timeout"),
        "connection": (ConnectionError, "read retry limit"),
    }[failure]
    with pytest.raises(expected[0], match=expected[1]):
        modal_app._orchestrate_body("test-run", 0, "2099-01-01T00:00:00+07:00", "fc-controller")
    state = json.loads((tmp_path / "test-run" / "controller.json").read_text())
    assert len(reads) == (3 if failure == "connection" else 2)
    assert len(spawns) == (2 if failure == "worker_timeout" else 1)
    assert cancellations == ([{"terminate_containers": True}] if failure == "deadline" else [])
    if failure == "connection":
        assert state["calls"]["PREPARE_DATA"] == child.object_id
    assert state["status"] in {"FAILED", "STOPPED_DEADLINE"}


def _promising_h100_report():
    return {
        "status": "COMPLETED_PILOT_H100",
        "fresh_process_reload": {"status": "PASS"},
        "training": {
            "coverage_complete": True,
            "baseline_validation": {"roc_auc": 0.80},
            "head_validation": {"roc_auc": 0.90},
        },
        # Final/pilot evaluation results must never determine stage admission.
        "test": {"roc_auc": 0.0},
    }


@pytest.mark.parametrize("head", [float("nan"), float("inf"), True, 0.5, 0.79, 1.1])
def test_full_controller_rejects_invalid_or_unpromising_validation(head):
    from app.modules.voice_scam.benchmarking.ishiki import full_run

    report = _promising_h100_report()
    assert full_run.pilot_promising(report)
    report["training"]["head_validation"]["roc_auc"] = head
    assert not full_run.pilot_promising(report)


@pytest.mark.parametrize("failure", ["workspace", "missing", "nan", "transport"])
def test_full_controller_billing_is_fail_closed(monkeypatch, failure):
    from app.modules.voice_scam.benchmarking.ishiki import full_run

    def summary(**kwargs):
        assert kwargs == {"cycle": "2026-12"}
        if failure == "transport":
            raise ConnectionError("sensitive transport detail")
        values = {} if failure == "missing" else {"Ephemeral Apps": float("nan")}
        return SimpleNamespace(metered_cost_breakdown=values)

    workspace = SimpleNamespace(
        name="other" if failure == "workspace" else "trungnghia1862",
        billing=SimpleNamespace(summary=summary),
    )
    monkeypatch.setattr(full_run.modal.Workspace, "from_context", lambda: workspace)
    with pytest.raises(RuntimeError, match="^BILLING_UNAVAILABLE$"):
        full_run.billing_compute_usd()


def test_billing_hydrates_lazy_workspace_before_checking_account(monkeypatch):
    from app.modules.voice_scam.benchmarking.ishiki import full_run

    workspace = SimpleNamespace(name=None)

    def summary(**kwargs):
        assert kwargs == {"cycle": "2026-12"}
        workspace.name = "trungnghia1862"
        return SimpleNamespace(metered_cost_breakdown={"Ephemeral Apps": 0.8})

    workspace.billing = SimpleNamespace(summary=summary)
    monkeypatch.setattr(full_run.modal.Workspace, "from_context", lambda: workspace)
    assert full_run.billing_compute_usd() == 0.8


def test_full_controller_budget_preserves_highwater_and_reserves_once():
    from app.modules.voice_scam.benchmarking.ishiki import full_run

    state = {"billing_start_usd": 1.0, "billing_highwater_usd": 2.0, "reservations": {}}
    full_run.budget_gate(state, "pilot", 0, 10000, 1.5)
    assert state["billing_highwater_usd"] == 2.0
    assert state["reservations"] == {"pilot": full_run.RESERVATIONS["pilot"]}
    before = json.loads(json.dumps(state))
    full_run.budget_gate(state, "pilot", 0, 10000, 1.0)
    assert state == before
    with pytest.raises(RuntimeError, match="STOPPED_BUDGET"):
        full_run.budget_gate(state, "full_h100", 0, 10000, 26.0)
    assert state == before
    with pytest.raises(RuntimeError, match="STOPPED_DEADLINE"):
        full_run.budget_gate(state, "full_h100", 9999, 10000, 1.0)
    assert state == before


def _mock_full_controller(tmp_path, monkeypatch, calls, *, dataset_app_id=""):
    from app.modules.voice_scam.benchmarking.ishiki import full_run

    root = tmp_path / "protocol"
    root.mkdir()
    run_dir = tmp_path / "full"
    run_dir.mkdir()
    identity = {
        "run_id": "full",
        "pilot_run_id": "pilot-h100",
        "source_run_id": "pilot-source",
        "manifest_sha256": pipeline.MANIFEST_SHA,
        "deadline": full_run.DEADLINE,
        "dataset_app_id": dataset_app_id,
        "calls": calls,
        "results": {},
        "reservations": {},
        "billing_start_usd": 1.0,
        "billing_highwater_usd": 1.0,
    }
    pipeline.atomic_json(run_dir / "full_controller.json", identity)
    monkeypatch.setattr(
        full_run, "paths", lambda name: (root, run_dir if name == "full" else tmp_path / name)
    )
    monkeypatch.setattr(
        full_run, "volume", SimpleNamespace(reload=lambda: None, commit=lambda: None)
    )
    monkeypatch.setattr(full_run, "billing_compute_usd", lambda: 1.0)
    monkeypatch.setattr(full_run.time, "time", lambda: 0)
    events = []

    def no_spawn(*args):
        pytest.fail("Existing child call must be reused instead of spawning again")

    for name in ("fit_h100", "materialize_full", "prepare_full_audio", "train_full_h100"):
        monkeypatch.setattr(full_run, name, SimpleNamespace(spawn=no_spawn))
    monkeypatch.setattr(
        full_run, "full_training_manifest", lambda *args: events.append("validate_full")
    )
    results = {
        "fc-pilot": _promising_h100_report(),
        "fc-dataset": {"status": "VERIFIED_FULL"},
        "fc-audio": {"rows": 65000},
        "fc-gpu": {"status": "COMPLETED_FULL"},
    }

    def from_id(call_id):
        def get(*, timeout):
            assert timeout == 0
            events.append(call_id)
            return results[call_id]

        return SimpleNamespace(get=get)

    monkeypatch.setattr(full_run.modal.FunctionCall, "from_id", from_id)
    return full_run, run_dir, events


def test_full_controller_reuses_durable_calls_in_dependency_order(tmp_path, monkeypatch):
    module, run_dir, events = _mock_full_controller(
        tmp_path,
        monkeypatch,
        {
            "pilot": "fc-pilot",
            "dataset": "fc-dataset",
            "full_audio": "fc-audio",
            "full_h100": "fc-gpu",
        },
    )
    state = module._run_controller(
        "full", "pilot-h100", "pilot-source", module.DEADLINE, "", "", "fc-controller"
    )
    assert events == ["fc-pilot", "fc-dataset", "validate_full", "fc-audio", "fc-gpu"]
    assert state["status"] == "COMPLETED_FULL"
    assert json.loads((run_dir / "full_controller.json").read_text())["status"] == "COMPLETED_FULL"


def test_full_controller_ambiguous_submission_blocks_respawn(tmp_path, monkeypatch):
    module, run_dir, events = _mock_full_controller(tmp_path, monkeypatch, {"pilot": "SUBMITTING"})
    with pytest.raises(RuntimeError, match="^FAILED$"):
        module._run_controller(
            "full", "pilot-h100", "pilot-source", module.DEADLINE, "", "", "fc-controller"
        )
    state = json.loads((run_dir / "full_controller.json").read_text())
    assert state["calls"] == {"pilot": "SUBMITTING"}
    assert events == []


def test_full_controller_external_dataset_app_does_not_spawn_second_writer(tmp_path, monkeypatch):
    module, run_dir, events = _mock_full_controller(
        tmp_path,
        monkeypatch,
        {"pilot": "fc-pilot", "full_audio": "fc-audio", "full_h100": "fc-gpu"},
        dataset_app_id="ap-existing-data",
    )
    root = tmp_path / "protocol"
    pipeline.atomic_json(root / "full-v3" / "dataset_info.json", {"status": "VERIFIED_FULL"})
    state = module._run_controller(
        "full",
        "pilot-h100",
        "pilot-source",
        module.DEADLINE,
        "",
        "",
        "fc-controller",
        "ap-existing-data",
    )
    assert state["status"] == "COMPLETED_FULL"
    assert "dataset" not in state["calls"]
    assert state["external_dataset_app_id"] == "ap-existing-data"
    assert events == ["fc-pilot", "validate_full", "fc-audio", "fc-gpu"]
    assert (run_dir / "full_controller.json").exists()


def test_full_controller_submits_independent_jobs_before_waiting(tmp_path, monkeypatch):
    module, _, events = _mock_full_controller(tmp_path, monkeypatch, {})

    def worker(name, call_id):
        def spawn(*args):
            events.append(f"spawn-{name}")
            return SimpleNamespace(object_id=call_id)

        return SimpleNamespace(spawn=spawn)

    monkeypatch.setattr(module, "fit_h100", worker("pilot", "fc-pilot"))
    monkeypatch.setattr(module, "materialize_full", worker("dataset", "fc-dataset"))
    monkeypatch.setattr(module, "prepare_full_audio", worker("audio", "fc-audio"))
    monkeypatch.setattr(module, "train_full_h100", worker("gpu", "fc-gpu"))
    state = module._run_controller(
        "full", "pilot-h100", "pilot-source", module.DEADLINE, "", "", "fc-controller"
    )
    assert state["status"] == "COMPLETED_FULL"
    assert events == [
        "spawn-pilot",
        "spawn-dataset",
        "fc-pilot",
        "fc-dataset",
        "validate_full",
        "spawn-audio",
        "fc-audio",
        "spawn-gpu",
        "fc-gpu",
    ]
