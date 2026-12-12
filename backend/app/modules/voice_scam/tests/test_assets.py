"""Offline checks for the Voice model registry and checkpoint integrity."""

import pytest

from app.modules.voice_scam import assets


@pytest.mark.parametrize(
    "model_id",
    ["ishiki-deepfake-0.5-compact", "tamarillo-voice-deepfake-guard", "w2v2-aasist"],
)
def test_candidates_require_a_reviewed_adapter(monkeypatch, model_id):
    monkeypatch.setenv("VOICE_MODEL_ID", model_id)
    with pytest.raises(ValueError, match="^MODEL_ADAPTER_UNAVAILABLE$"):
        assets.select_model()


def test_model_selection_only_accepts_registered_ids(monkeypatch):
    monkeypatch.delenv("VOICE_MODEL_ID", raising=False)
    model = assets.select_model()
    assert model.model_id == "aasist-l"
    assert model.worker_module == "app.modules.voice_scam.local"
    assert model.manifest["calibration"] == {"status": "unvalidated", "threshold": None}

    monkeypatch.setenv("VOICE_MODEL_ID", "app.modules.unreviewed.local")
    with pytest.raises(ValueError, match="^MODEL_SELECTION_INVALID$"):
        assets.select_model()


def test_checkpoint_missing_and_checksum_mismatch_are_distinct(monkeypatch, tmp_path):
    monkeypatch.setattr(assets, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="^MODEL_ASSET_MISSING$"):
        assets.verified_asset_bytes(assets.WEIGHT_KEY)

    checkpoint = tmp_path / assets.WEIGHT_KEY
    checkpoint.parent.mkdir()
    checkpoint.write_bytes(b"synthetic invalid checkpoint")
    with pytest.raises(ValueError, match="^MODEL_CHECKSUM_MISMATCH$"):
        assets.verified_asset_bytes(assets.WEIGHT_KEY)
