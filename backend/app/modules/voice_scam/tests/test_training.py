"""Synthetic fixtures for the shared training reader and checkpoint handoff."""

import hashlib
import json
import struct

import pytest

from app.modules.voice_scam.benchmarking.manifest import read_float_wav
from app.modules.voice_scam.benchmarking.training import (
    AudioDataset,
    load_artifact,
    load_cohort,
    save_artifact,
)


def float_wav(sample, *, rate=22050, seconds=2):
    count = seconds * rate
    pcm = struct.pack("<f", sample) * count
    return (
        struct.pack("<4sI4s", b"RIFF", 48 + len(pcm), b"WAVE")
        + struct.pack("<4sIHHIIHH", b"fmt ", 16, 3, 1, rate, rate * 4, 4, 32)
        + struct.pack("<4sII4sI", b"fact", 4, count, b"data", len(pcm))
        + pcm
    )


@pytest.fixture
def cohort(tmp_path):
    rows = []
    dataset = "synthetic/fixture"
    revision = "a" * 40
    (tmp_path / "audio").mkdir()
    full_splits = ("train", "validation", "calibration", "validation")
    pilot_splits = ("train", "validation", "calibration", "evaluation")
    for full, pilot in zip(full_splits, pilot_splits, strict=True):
        for attack, label in (("bonafide", "bonafide"), ("voice_conversion", "spoof")):
            index = len(rows)
            source_file = f"fixture-{index}.wav"
            identity = f"{dataset}@{revision}:{source_file}"
            sample_id = hashlib.sha256(identity.encode()).hexdigest()[:24]
            path = f"audio/{sample_id}.wav"
            audio = float_wav((index + 1) / 128)
            (tmp_path / path).write_bytes(audio)
            rows.append(
                {
                    "protocol_version": "shipcode-vsasv-v2",
                    "sample_id": sample_id,
                    "path": path,
                    "audio_sha256": hashlib.sha256(audio).hexdigest(),
                    "speaker_id": f"speaker-{index}",
                    "utt_type": attack,
                    "binary_label": label,
                    "partition": full,
                    "pilot_partition": pilot,
                    "dataset": dataset,
                    "dataset_revision": revision,
                    "source_shard": "fixture.parquet",
                    "row_id": index,
                    "source_file": source_file,
                    "source_sha256": "b" * 64,
                    "status": "VERIFIED",
                }
            )
    manifest = "".join(json.dumps(row) + "\n" for row in rows).encode()
    (tmp_path / "dataset_manifest.jsonl").write_bytes(manifest)
    digest = hashlib.sha256(manifest).hexdigest()
    info = {
        "dataset": dataset,
        "dataset_revision": revision,
        "manifest_sha256": digest,
        "pilot_samples": len(rows),
        "pilot_status": "VERIFIED",
    }
    (tmp_path / "dataset_info.json").write_text(json.dumps(info), encoding="utf-8")
    return tmp_path, digest, info


def test_cohort_binds_caller_manifest_and_info(cohort):
    root, digest, info = cohort
    assert len(load_cohort(root, digest)) == 8
    with pytest.raises(ValueError, match="SHA-256"):
        load_cohort(root, "f" * 64)

    info["manifest_sha256"] = "f" * 64
    (root / "dataset_info.json").write_text(json.dumps(info), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        load_cohort(root, digest)

    # Info and caller can agree while the actual manifest differs byte-for-byte.
    manifest = root / "dataset_manifest.jsonl"
    raw = manifest.read_bytes()
    manifest.write_bytes(raw.replace(b"\n", b" \n", 1))
    (root / "dataset_info.json").write_text(
        json.dumps({**info, "manifest_sha256": digest}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="SHA-256"):
        load_cohort(root, digest)


def test_cohort_rejects_provisional_and_isolates_smoke_mode(cohort):
    root, digest, info = cohort
    path = root / "dataset_info.json"
    info["pilot_status"] = "PROVISIONAL"
    path.write_text(json.dumps(info), encoding="utf-8")
    with pytest.raises(ValueError, match="VERIFIED"):
        load_cohort(root, digest)
    with pytest.raises(ValueError, match="SMOKE_ONLY"):
        load_cohort(root, digest, smoke=True)
    info["purpose"] = "SMOKE_ONLY"
    path.write_text(json.dumps(info), encoding="utf-8")
    assert len(load_cohort(root, digest, smoke=True)) == 8
    with pytest.raises(ValueError, match="VERIFIED"):
        load_cohort(root, digest)


def test_audio_dataset_selects_only_named_split_preserving_rates_and_floats(cohort):
    root, digest, _ = cohort
    entries = load_cohort(root, digest)
    with pytest.raises(ValueError, match="explicit pilot split"):
        AudioDataset(root, entries, "all")
    train = AudioDataset(root, entries, "train")
    test = AudioDataset(root, entries, "test")
    assert len(train) == len(test) == 2
    assert all(train[i].entry.split == "train" for i in range(len(train)))
    sample = test[1]
    assert sample.entry.split == "test" and sample.entry.attack_type == "voice_conversion"
    assert sample.entry.target == 1
    assert sample.sample_rate == 22050
    assert len(sample.samples) == 44100
    assert set(sample.samples) == {1 / 16}

    # A valid float WAV from another sample cannot substitute for the selected sample.
    (root / sample.entry.path).write_bytes(float_wav(0.5))
    with pytest.raises(ValueError, match="Audio checksum mismatch"):
        test[1]


@pytest.mark.parametrize("sample", [float("nan"), float("inf"), -float("inf")])
def test_float_wav_rejects_nonfinite_sample(sample):
    with pytest.raises(ValueError, match="Non-finite"):
        read_float_wav(float_wav(sample))


@pytest.mark.parametrize("damage", ["truncate", "pcm16", "too_short"])
def test_float_wav_rejects_invalid_header_and_duration(damage):
    data = bytearray(float_wav(0.25, seconds=1 if damage == "too_short" else 2))
    if damage == "pcm16":
        struct.pack_into("<H", data, 20, 1)  # PCM integer format tag, instead of IEEE float.
    if damage == "truncate":
        data.pop()
    with pytest.raises(ValueError, match="WAV header or duration"):
        read_float_wav(bytes(data))


def test_real_safetensors_roundtrip_rejects_modified_checkpoint(tmp_path):
    torch = pytest.importorskip("torch", reason="optional training environment")
    pytest.importorskip("safetensors.torch", reason="optional artifact dependency")
    out = tmp_path / "run"
    initial = {"layer.weight": torch.tensor([[0.125, -0.25]])}
    info = save_artifact(
        out,
        initial,
        {
            "model_id": "synthetic-test-model",
            "model_revision": "a" * 40,
            "adapter_revision": "b" * 40,
            "manifest_sha256": "c" * 64,
            "preprocessing": "fixed synthetic waveform",
        },
    )
    digest = info["checkpoint_sha256"]
    assert info["score_direction"] == "higher_is_spoof"
    actual = load_artifact(out, digest)
    assert actual["layer.weight"].device.type == "cpu"
    assert torch.equal(actual["layer.weight"], initial["layer.weight"])

    modified = tmp_path / "modified"
    modified.mkdir()
    (modified / "artifact.json").write_bytes((out / "artifact.json").read_bytes())
    encoded = (out / "model.safetensors").read_bytes()
    checkpoint = modified / "model.safetensors"
    checkpoint.write_bytes(encoded[:-1] + bytes([encoded[-1] ^ 1]))
    assert checkpoint.stat().st_size == info["checkpoint_bytes"]
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_artifact(modified, digest)
