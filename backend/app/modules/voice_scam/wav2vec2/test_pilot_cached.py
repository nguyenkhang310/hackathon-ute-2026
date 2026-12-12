"""Regression checks for atomic progress, epoch resume and the spending bound."""

import copy
from pathlib import Path

import pytest

from .run_state import Progress, limits, read_json


def test_budget_reserves_five_dollars_and_bounds_runtime():
    assert limits(27, 10000, now=0) == (0, 0)
    assert limits(2.6, 310, now=0) == (10, 10)
    seconds, cap = limits(23, 10000, now=0)
    assert 0 < seconds < 800
    assert cap == 2


def test_progress_has_one_committed_status(tmp_path):
    writes = []
    progress = Progress(tmp_path / "progress.json", lambda: writes.append(True))
    progress.emit("PREFLIGHT")
    progress.emit("FINISHED", "COMPLETED_PILOT")
    assert read_json(tmp_path / "progress.json")["status"] == "COMPLETED_PILOT"
    assert len(writes) == 2
    assert list(tmp_path.iterdir()) == [tmp_path / "progress.json"]


def test_resume_epoch_state_and_do_not_reuse_wrong_manifest(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("transformers")
    pytest.importorskip("scipy")
    pytest.importorskip("safetensors")
    from .pilot_cached import fit, load_snapshot

    gen = torch.Generator().manual_seed(43)
    features = torch.randn(96, 7, generator=gen)
    targets = (features[:, 0] > 0).long()
    config = {
        "learning_rate": 0.03,
        "epochs": 2,
        "effective_batch": 16,
        "manifest_sha256": "a" * 64,
    }
    head = torch.nn.Linear(7, 2)
    progress = Progress(tmp_path / "progress.json", lambda: None)
    folder = tmp_path / "recovery"
    before = copy.deepcopy(head.state_dict())
    epochs = fit(
        head,
        features,
        targets,
        features,
        targets,
        config,
        folder,
        progress,
        lambda: None,
        lambda: None,
    )
    assert epochs["step"] == 12
    assert not torch.equal(before["weight"], head.weight)

    reload = torch.nn.Linear(7, 2)
    same = fit(
        reload,
        features,
        targets,
        features,
        targets,
        config,
        folder,
        progress,
        lambda: None,
        lambda: None,
    )
    assert same["step"] == epochs["step"]
    assert torch.equal(reload.weight, head.weight)
    with pytest.raises(ValueError, match="Recovery config"):
        load_snapshot(folder, {**config, "manifest_sha256": "b" * 64})
    receipt = read_json(folder / "latest.json")
    checkpoint = Path(folder / receipt["file"])
    with checkpoint.open("ab") as stream:
        stream.write(b"damaged")
    with pytest.raises(RuntimeError, match="checksum"):
        load_snapshot(folder, config)
