"""Offline boundary tests for VSASV survey, export and checkpointed resume."""

import csv
import hashlib
import io
import json
import math
import os
import struct
import sys
import tarfile
from array import array
from types import ModuleType, SimpleNamespace

import httpx
import pytest

from app.modules.voice_scam.benchmarking import shared_data, shared_plan, vsasv
from app.modules.voice_scam.benchmarking.import_vsasv import float_wav
from app.modules.voice_scam.benchmarking.score_manifest import load_shared_manifest


def test_range_reader_requests_exact_slice_and_tracks_successful_bytes():
    source = b"abcdefghij"
    requests = []

    def reply(request):
        requests.append(request.headers["range"])
        lower, upper = map(int, requests[-1].removeprefix("bytes=").split("-"))
        return httpx.Response(
            206,
            headers={"Content-Range": f"bytes {lower}-{upper}/{len(source)}"},
            content=source[lower : upper + 1],
        )

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        reader = shared_data.RangeFile(client, "https://example.invalid/shard", len(source))
        assert reader.readable() and reader.seekable()
        assert reader.seek(2, io.SEEK_SET) == 2
        assert reader.read(3) == b"cde"
        assert reader.seek(-2, io.SEEK_END) == 8
        assert reader.read(10) == b"ij"
        assert reader.read(1) == b""
        assert reader.seek(-1, io.SEEK_CUR) == 9
        assert reader.tell() == 9
        assert reader.transferred == 5
        assert requests == ["bytes=2-4", "bytes=8-9"]


@pytest.mark.parametrize(
    "status,content_range,body,error",
    [
        (200, "bytes 0-3/10", b"abcd", "did not honor"),
        (206, None, b"abcd", "did not honor"),
        (206, "bytes 1-4/10", b"abcd", "did not honor"),
        (206, "bytes 0-3/11", b"abcd", "did not honor"),
        (206, "bytes 0-3/10", b"abcde", "exceeded byte cap"),
        (206, "bytes 0-3/10", b"abc", "Truncated range"),
    ],
)
def test_invalid_range_response_does_not_advance(status, content_range, body, error):
    def reply(request):
        assert request.headers["range"] == "bytes=0-3"
        headers = {"Content-Range": content_range} if content_range else {}
        return httpx.Response(status, headers=headers, content=body)

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        reader = shared_data.RangeFile(client, "https://example.invalid/shard", 10)
        with pytest.raises(ValueError, match=error):
            reader.read(4)
        assert reader.tell() == reader.transferred == 0


def test_range_cap_and_negative_position_fail_before_http():
    def reply(request):
        pytest.fail("Rejected read reached the transport")

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        reader = shared_data.RangeFile(client, "https://example.invalid/shard", 10 * 1024**2)
        with pytest.raises(ValueError, match="range exceeds cap"):
            reader.read(8 * 1024**2 + 1)
        with pytest.raises(ValueError, match="Invalid range"):
            reader.seek(-1)
        with pytest.raises(ValueError):
            reader.seek(0, 3)
        assert reader.tell() == reader.transferred == 0


def source_shard(index, content):
    return {
        "path": f"data/train-{index:05}.parquet",
        "size": len(content),
        "lfs": {"sha256": hashlib.sha256(content).hexdigest()},
    }


def source_snapshot(*items):
    return {"revision": shared_data.VERIFIED_REVISION, "dataset": vsasv.REPO, "files": list(items)}


def row(index, kind="bonafide"):
    speaker = f"id{index:05}"
    return {"file": f"{speaker}/{kind}-{index}.wav", "label": speaker, "utt_type": kind}


def test_survey_resumes_exact_snapshot_and_fails_on_changed_fingerprint(tmp_path, monkeypatch):
    first, second = source_shard(0, b"first"), source_shard(1, b"second")
    metadata = source_snapshot(second, first)

    def fake_read(client, snapshot, item):
        assert snapshot == metadata
        selected = row(0) if item == first else row(1, "voice_conversion")
        return [selected], 3

    monkeypatch.setattr(shared_data, "shard_metadata", fake_read)
    rows, report = shared_data.survey(None, metadata, tmp_path)
    assert [sample["shard"] for sample in rows] == [first["path"], second["path"]]
    assert report["metadata_network_bytes"] == 6
    assert report["pilot_excluded_test_speakers"] == ["id00000"]
    path = tmp_path / "metadata" / "train-00000.json"
    assert json.loads(path.read_text(encoding="utf-8"))["source"] == first

    def forbid_fetch(*args):
        pytest.fail("A cached shard should not be fetched")

    monkeypatch.setattr(shared_data, "shard_metadata", forbid_fetch)
    resumed, _ = shared_data.survey(None, metadata, tmp_path)
    assert resumed == rows
    changed = {**first, "lfs": {"sha256": "0" * 64}}
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        shared_data.survey(None, source_snapshot(second, changed), tmp_path)
    assert json.loads(path.read_text(encoding="utf-8"))["source"] == first


@pytest.mark.parametrize("conflicting", [False, True])
def test_survey_rejects_duplicate_source_file_ids(tmp_path, monkeypatch, conflicting):
    metadata = source_snapshot(source_shard(0, b"first"), source_shard(1, b"second"))
    source_row = row(0)

    def duplicate(client, snapshot, item):
        sample = dict(source_row)
        if conflicting and item["path"].endswith("00001.parquet"):
            sample["utt_type"] = "voice_conversion"
        return [sample], 3

    monkeypatch.setattr(shared_data, "shard_metadata", duplicate)
    with pytest.raises(ValueError, match="Duplicate source file IDs"):
        shared_data.survey(None, metadata, tmp_path)
    assert not (tmp_path / "survey.json").exists()


def test_plan_preserves_replay_taxonomy_and_normalizes_it_to_spoof():
    train_index = next(
        index for index in range(100) if shared_plan.speaker_split(f"id{index:05}") == "train"
    )
    rows = [
        {**row(train_index, kind), "shard": "data/train-00000.parquet", "row": index}
        for index, kind in enumerate(("bonafide", "replay"))
    ]
    selected, report = shared_plan.plan(rows, target=200)

    assert {sample["utt_type"]: sample["normalized_label"] for sample in selected} == {
        "bonafide": "bonafide",
        "replay": "spoof",
    }
    assert report["splits"]["train"]["taxonomy_counts"]["replay"] == 1


class FloatSamples:
    ndim = 1

    def __init__(self, values):
        self.values = array("f", values)

    def __len__(self):
        return len(self.values)

    def __iter__(self):
        return iter(self.values)

    def astype(self, dtype):
        assert dtype == "<f4"
        if sys.byteorder != "little":
            copied = array("f", self.values)
            copied.byteswap()
            return copied
        return self.values


@pytest.fixture()
def mocked_build(monkeypatch):
    shard_bytes = b"synthetic parquet source"
    item = source_shard(0, shard_bytes)
    metadata = source_snapshot(item)
    selected, decoded = [], []
    for index, split in enumerate(("train", "validation", "calibration", "test")):
        for offset, (kind, normalized) in enumerate(
            (("bonafide", "bonafide"), ("voice_conversion", "spoof"))
        ):
            number = 2 * index + offset
            sample = row(number, kind)
            selected.append(
                {
                    **sample,
                    "split": split,
                    "normalized_label": normalized,
                    "shard": item["path"],
                    "row": number,
                }
            )
            decoded.append(
                {
                    **sample,
                    "audio": {"array": [0.01 * (number + 1)] * 16_000, "sampling_rate": 8000},
                }
            )
    monkeypatch.setattr(
        shared_data, "survey", lambda *args: (selected, {"pilot_excluded_test_speakers": []})
    )
    monkeypatch.setattr(shared_plan, "plan", lambda *args, **kwargs: (selected, {"fixture": True}))

    def download(client, snapshot, name, destination, max_bytes):
        assert snapshot == metadata and name == item["path"] and max_bytes >= len(shard_bytes)
        (destination / name.rsplit("/", 1)[-1]).write_bytes(shard_bytes)
        return {
            "status": "DOWNLOADED_NOT_EVALUATED",
            "bytes": len(shard_bytes),
            "sha256": item["lfs"]["sha256"],
        }

    class FakeParquet:
        schema_arrow = SimpleNamespace(names=["file", "audio", "label", "utt_type"])

        def __init__(self, path, **kwargs):
            assert path.read_bytes() == shard_bytes

        def iter_batches(self, *, batch_size, use_threads):
            assert batch_size == 1 and not use_threads
            for sample in decoded:
                yield SimpleNamespace(to_pylist=lambda sample=sample: [sample])

    fake_parquet = ModuleType("pyarrow.parquet")
    fake_parquet.ParquetFile = FakeParquet
    fake_arrow = ModuleType("pyarrow")
    fake_arrow.parquet = fake_parquet
    fake_numpy = ModuleType("numpy")
    fake_numpy.asarray = lambda values, **kwargs: FloatSamples(values)
    fake_numpy.einsum = lambda expr, a, b, dtype: sum(x * y for x, y in zip(a, b, strict=True))
    fake_numpy.float32 = object()
    fake_numpy.float64 = object()
    fake_numpy.isfinite = lambda samples: SimpleNamespace(
        all=lambda: all(map(math.isfinite, samples.values))
    )
    monkeypatch.setitem(sys.modules, "numpy", fake_numpy)
    monkeypatch.setitem(sys.modules, "pyarrow", fake_arrow)
    monkeypatch.setitem(sys.modules, "pyarrow.parquet", fake_parquet)
    monkeypatch.setattr(vsasv, "download_file", download)
    return metadata, decoded


def test_build_publishes_verified_float_wav_and_manifest(tmp_path, mocked_build, monkeypatch):
    metadata, _ = mocked_build
    report = shared_data.build(None, metadata, tmp_path, 5000)
    manifest, manifest_hash = load_shared_manifest(tmp_path / "manifest-5000.csv")
    assert report["status"] == "PARTIAL"
    assert report["selected"] == len(manifest) == 8
    assert report["manifest_sha256"] == manifest_hash
    for entry in manifest:
        data = (tmp_path / entry.path).read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"
        assert struct.unpack_from("<HHI", data, 20) == (3, 1, 8000)
        assert hashlib.sha256(data).hexdigest() == entry.sha256
    assert not any((tmp_path / "temporary-shard").iterdir())
    assert not list(tmp_path.rglob("*.part"))

    def forbid_download(*args):
        pytest.fail("Completed shard should resume from the verified progress receipt")

    monkeypatch.setattr(vsasv, "download_file", forbid_download)
    resumed = shared_data.build(None, metadata, tmp_path, 5000)
    assert resumed["manifest_sha256"] == manifest_hash
    (tmp_path / manifest[0].path).write_bytes(b"modified locally")
    with pytest.raises(ValueError, match="Resume audio checksum mismatch"):
        shared_data.build(None, metadata, tmp_path, 5000)


def test_build_does_not_resume_a_changed_selection(tmp_path, mocked_build):
    metadata, _ = mocked_build
    (tmp_path / "plan-5000.json").write_text(json.dumps({"sha256": "0" * 64}), encoding="utf-8")
    with pytest.raises(ValueError, match="Resume plan changed"):
        shared_data.build(None, metadata, tmp_path, 5000)
    assert not (tmp_path / "manifest-5000.csv").exists()
    assert not (tmp_path / "audio").exists()


@pytest.mark.parametrize(
    "mode",
    ["source-mismatch", "cross-split-duplicate", "same-split-label-conflict", "missing-class"],
)
def test_invalid_build_does_not_publish_final_manifest(tmp_path, mocked_build, mode):
    metadata, decoded = mocked_build
    if mode == "source-mismatch":
        decoded[-1]["file"] = "id00007/changed.wav"
        error = "Metadata/audio source mismatch"
    elif mode == "cross-split-duplicate":
        decoded[-1]["audio"] = decoded[1]["audio"]
        error = "Duplicate audio conflicts"
    elif mode == "same-split-label-conflict":
        decoded[-1]["audio"] = decoded[-2]["audio"]
        error = "Duplicate audio conflicts"
    else:
        decoded[-1]["audio"]["array"] = [float("nan")] * 16_000
        error = "Each split requires both"
    with pytest.raises(ValueError, match=error):
        shared_data.build(None, metadata, tmp_path, 5000)
    assert not (tmp_path / "manifest-5000.csv").exists()
    assert not (tmp_path / "report-5000.json").exists()


@pytest.mark.parametrize(("field", "value"), [("lfs", None), ("size", 0)])
def test_build_requires_pinned_source_before_downloading(
    tmp_path, mocked_build, monkeypatch, field, value
):
    metadata, _ = mocked_build
    metadata["files"][0][field] = value

    def forbid_download(*args):
        pytest.fail("Shard without pinned size or checksum reached download")

    monkeypatch.setattr(vsasv, "download_file", forbid_download)
    with pytest.raises(ValueError, match="Pinned LFS checksum and size required"):
        shared_data.build(None, metadata, tmp_path, 5000)
    assert not (tmp_path / "manifest-5000.csv").exists()


@pytest.mark.parametrize(("field", "value"), [("sha256", "0" * 64), ("bytes", 0)])
def test_build_rejects_contradictory_download_receipt(
    tmp_path, mocked_build, monkeypatch, field, value
):
    metadata, _ = mocked_build
    fixture_download = vsasv.download_file

    def contradictory_receipt(*args):
        return {**fixture_download(*args), field: value}

    monkeypatch.setattr(vsasv, "download_file", contradictory_receipt)
    with pytest.raises(ValueError, match="Downloaded shard differs from pinned inventory"):
        shared_data.build(None, metadata, tmp_path, 5000)
    assert not (tmp_path / "manifest-5000.csv").exists()


def test_build_20k_caps_valid_rows_and_preserves_selection_on_resume(
    tmp_path, mocked_build, monkeypatch
):
    metadata, _ = mocked_build
    shared_data.build(None, metadata, tmp_path, 5000)
    plan = json.loads((tmp_path / "plan-5000.json").read_text(encoding="utf-8"))
    [pilot_marker] = (tmp_path / "progress-5000").glob("*.json")
    state = json.loads(pilot_marker.read_text(encoding="utf-8"))
    [example] = (
        entry
        for entry in state["entries"]
        if entry["split"] == "calibration" and entry["label"] == "spoof"
    )
    [template] = (
        sample
        for sample in plan["rows"]
        if sample["split"] == "calibration" and sample["normalized_label"] == "spoof"
    )

    for index in range(500):
        source_row = {
            **template,
            "file": f"{template['label']}/extra-{index}.wav",
            "row": len(plan["rows"]),
        }
        sample_id = f"extra-{index}"
        audio_path = f"audio/{sample_id}.wav"
        data = sample_id.encode()
        (tmp_path / audio_path).write_bytes(data)
        plan["rows"].append(source_row)
        state["entries"].append(
            {
                **example,
                "id": sample_id,
                "path": audio_path,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
        state["source_rows"].append({**source_row, "id": sample_id})

    state["plan_sha256"] = hashlib.sha256(
        json.dumps(plan["rows"], sort_keys=True).encode()
    ).hexdigest()
    progress = tmp_path / "progress-20000"
    progress.mkdir()
    (progress / pilot_marker.name).write_text(json.dumps(state), encoding="utf-8")

    def plan_with_headroom(rows, *, target, excluded_test_speakers):
        assert target == 28000
        return plan["rows"], {"fixture": True}

    monkeypatch.setattr(shared_plan, "plan", plan_with_headroom)
    report = shared_data.build(None, metadata, tmp_path, 20000)
    entries, manifest_hash = load_shared_manifest(tmp_path / "manifest-20000.csv")
    provenance = json.loads((tmp_path / "source-rows-20000.json").read_text(encoding="utf-8"))

    assert report["status"] == "PARTIAL"
    assert report["counts"]["calibration/spoof"] == 500
    assert report["selected"] == len(entries) == 507
    assert {source["id"] for source in provenance} == {entry.id for entry in entries}
    assert shared_data.build(None, metadata, tmp_path, 20000)["manifest_sha256"] == manifest_hash


@pytest.fixture()
def built_bundle_source(tmp_path, mocked_build):
    metadata, _ = mocked_build
    shared_data.build(None, metadata, tmp_path, 5000)
    (tmp_path / "SOURCE_README.md").write_text("Synthetic non-commercial fixture", encoding="utf-8")
    (tmp_path / "snapshot.json").write_text(json.dumps(metadata), encoding="utf-8")
    (tmp_path / "survey.json").write_text('{"status":"SURVEY_COMPLETE"}', encoding="utf-8")
    (tmp_path / "temporary-shard" / "unused.parquet").write_bytes(b"excluded shard bytes")
    (tmp_path / "metadata").mkdir(exist_ok=True)
    (tmp_path / "metadata" / "unused.json").write_text("excluded raw metadata", encoding="utf-8")
    (tmp_path / "audio" / "unselected.wav").write_bytes(b"excluded audio bytes")
    return load_shared_manifest(tmp_path / "manifest-5000.csv")


def test_pack_publishes_only_manifest_members_and_verified_receipt(tmp_path, built_bundle_source):
    entries, manifest_hash = built_bundle_source
    receipt = shared_data.pack(tmp_path, 5000)
    bundle = tmp_path / receipt["file"]
    assert receipt["status"] == "BUNDLE_VERIFIED"
    assert receipt["samples"] == len(entries) == 8
    assert receipt["bytes"] == bundle.stat().st_size
    assert receipt["sha256"] == hashlib.sha256(bundle.read_bytes()).hexdigest()
    assert receipt["manifest_sha256"] == manifest_hash
    assert json.loads((tmp_path / "vsasv-5000.bundle.json").read_text(encoding="utf-8")) == receipt
    expected_docs = {
        "SOURCE_README.md",
        "snapshot.json",
        "survey.json",
        "manifest-5000.csv",
        "report-5000.json",
        "source-rows-5000.json",
    }
    with tarfile.open(bundle, "r:gz") as archive:
        assert sorted(archive.getnames()) == sorted(expected_docs | {e.path for e in entries})
        assert all(member.isfile() for member in archive.getmembers())
        manifest = archive.extractfile("manifest-5000.csv")
        assert manifest is not None
        assert hashlib.sha256(manifest.read()).hexdigest() == manifest_hash
        for entry in entries:
            audio = archive.extractfile(entry.path)
            assert audio is not None
            assert hashlib.sha256(audio.read()).hexdigest() == entry.sha256


def test_pack_resumes_without_rewriting_verified_artifacts(tmp_path, built_bundle_source):
    first = shared_data.pack(tmp_path, 5000)
    bundle = tmp_path / first["file"]
    receipt = tmp_path / "vsasv-5000.bundle.json"
    for path in (bundle, receipt):
        os.utime(path, (1_700_000_000, 1_700_000_000))
    before = [path.stat().st_mtime_ns for path in (bundle, receipt)]

    def forbid_commit():
        pytest.fail("A verified bundle should be reused without writing")

    assert shared_data.pack(tmp_path, 5000, forbid_commit) == first
    assert [path.stat().st_mtime_ns for path in (bundle, receipt)] == before
    with bundle.open("ab") as stream:
        stream.write(b"changed bundle")
    with pytest.raises(ValueError, match="Existing bundle fingerprint mismatch"):
        shared_data.pack(tmp_path, 5000, forbid_commit)


def test_pack_tampered_audio_fails_before_publishing_bundle(tmp_path, built_bundle_source):
    entries, _ = built_bundle_source
    (tmp_path / entries[-1].path).write_bytes(b"changed audio")
    with pytest.raises(ValueError, match="[Aa]udio.*(fingerprint|checksum) mismatch"):
        shared_data.pack(tmp_path, 5000)
    assert not (tmp_path / "vsasv-5000.tar.gz").exists()
    assert not (tmp_path / "vsasv-5000.bundle.json").exists()
    assert not list(tmp_path.rglob("*.part"))


@pytest.mark.parametrize(
    ("update_report", "error"),
    [
        (False, "Manifest/report fingerprint mismatch"),
        (True, "Audio path must remain under the dataset root"),
    ],
)
def test_pack_rejects_path_outside_dataset_root(
    tmp_path, built_bundle_source, update_report, error
):
    manifest = tmp_path / "manifest-5000.csv"
    with manifest.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        fields, rows = reader.fieldnames, list(reader)
    rows[-1]["path"] = "../outside.wav"
    with manifest.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    if update_report:
        report_path = tmp_path / "report-5000.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["manifest_sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
        report_path.write_text(json.dumps(report), encoding="utf-8")

    with pytest.raises(ValueError, match=error):
        shared_data.pack(tmp_path, 5000)
    assert not (tmp_path / "vsasv-5000.tar.gz").exists()
    assert not (tmp_path / "vsasv-5000.bundle.json").exists()
    assert not list(tmp_path.rglob("*.part"))


def protocol_record(index, partition, pilot_partition, binary_label="bonafide", *, speaker_id=None):
    if speaker_id is None:
        speaker_id = f"id{index:05}"
    utt_type = "bonafide" if binary_label == "bonafide" else "voice_conversion"
    source_file = f"{speaker_id}/{utt_type}-{index}.wav"
    identity = f"{vsasv.REPO}@{shared_data.VERIFIED_REVISION}:{source_file}"
    sample_id = hashlib.sha256(identity.encode()).hexdigest()[:24]
    return {
        "protocol_version": shared_data.PROTOCOL,
        "dataset": vsasv.REPO,
        "dataset_revision": shared_data.VERIFIED_REVISION,
        "source_shard": "data/train-00000.parquet",
        "source_sha256": hashlib.sha256(b"mock shard").hexdigest(),
        "source_bytes": 10,
        "row_id": index,
        "source_file": source_file,
        "sample_id": sample_id,
        "speaker_id": speaker_id,
        "utt_type": utt_type,
        "binary_label": binary_label,
        "partition": partition,
        "pilot_partition": pilot_partition,
        "path": f"audio/{sample_id}.wav",
        "audio_sha256": hashlib.sha256(f"audio-{index}".encode()).hexdigest(),
        "status": "VERIFIED",
        "origin_scope": "speaker_proxy",
    }


@pytest.mark.parametrize(
    "fault",
    [
        "full-test-in-pilot",
        "pilot-speaker-leak",
        "full-speaker-leak",
        "duplicate-audio",
        "duplicate-sample-id",
        "duplicate-source-file",
        "inconsistent-label",
        "missing-verified-hash",
        "invalid-verified-hash",
    ],
)
@pytest.mark.parametrize("have_publication", [False, True])
def test_protocol_rejects_invalid_members_before_publication(tmp_path, fault, have_publication):
    records = [
        protocol_record(0, "validation", "validation"),
        protocol_record(1, "validation", "evaluation", "spoof"),
        protocol_record(2, "test", None),
    ]
    manifest = tmp_path / "dataset_manifest.jsonl"
    metadata = tmp_path / "dataset_info.json"
    if have_publication:
        shared_data._protocol_write(tmp_path, records, {})
        previous = (manifest.read_bytes(), metadata.read_bytes())
        records = [dict(record) for record in records]

    if fault == "full-test-in-pilot":
        records[2]["pilot_partition"] = "evaluation"
    elif fault == "pilot-speaker-leak":
        records[1] = protocol_record(
            1, "validation", "evaluation", "spoof", speaker_id=records[0]["speaker_id"]
        )
    elif fault == "full-speaker-leak":
        records[2] = protocol_record(2, "test", None, speaker_id=records[0]["speaker_id"])
    elif fault == "duplicate-audio":
        records[1]["audio_sha256"] = records[0]["audio_sha256"]
    elif fault == "duplicate-sample-id":
        records[1]["sample_id"] = records[0]["sample_id"]
    elif fault == "duplicate-source-file":
        records[1]["source_file"] = records[0]["source_file"]
    elif fault == "inconsistent-label":
        records[1]["binary_label"] = "bonafide"
    elif fault == "missing-verified-hash":
        records[0]["audio_sha256"] = None
    else:
        records[0]["audio_sha256"] = "g" * 64

    with pytest.raises(ValueError):
        shared_data._protocol_write(tmp_path, records, {})
    if have_publication:
        assert (manifest.read_bytes(), metadata.read_bytes()) == previous
    else:
        assert not manifest.exists()
        assert not metadata.exists()
    assert not list(tmp_path.glob("*.tmp"))


def protocol_pilot_records():
    records = []
    for pilot, full, per_label in (
        ("train", "train", 2800),
        ("validation", "validation", 400),
        ("calibration", "calibration", 200),
        ("evaluation", "validation", 600),
    ):
        for label in ("bonafide", "spoof"):
            records.extend(
                protocol_record(index, full, pilot, label)
                for index in range(len(records), len(records) + per_label)
            )
    return records


@pytest.mark.parametrize("fault", [None, "shortfall", "imbalance", "unverified"])
def test_protocol_pilot_verification_requires_exact_balanced_verified_quotas(tmp_path, fault):
    records = protocol_pilot_records()
    records.append(
        {
            **protocol_record(8000, "test", None),
            "status": "PROVISIONAL",
            "audio_sha256": None,
        }
    )
    if fault == "shortfall":
        records.pop(0)
    elif fault == "imbalance":
        records[0] = protocol_record(8001, "train", "train", "spoof")
    elif fault == "unverified":
        records[0].update(status="PROVISIONAL", audio_sha256=None)

    info = shared_data._protocol_write(tmp_path, records, {"status": "COMPLETE"})

    assert info["status"] == "PROVISIONAL"
    assert info["full_audio_authorized"] is False
    assert info["pilot_status"] == ("VERIFIED" if fault is None else "PROVISIONAL")
    assert info["pilot_samples"] == (7999 if fault == "shortfall" else 8000)
    assert info["verified_pilot_samples"] == (8000 if fault in (None, "imbalance") else 7999)
    assert info["full_counts"]["test/bonafide"] == 1
    assert "test/bonafide" not in info["pilot_counts"]
    assert json.loads((tmp_path / "dataset_info.json").read_text(encoding="utf-8")) == info


def test_protocol_jsonl_hash_is_reproducible_and_uses_lf(tmp_path):
    records = [protocol_record(0, "train", "train"), protocol_record(1, "test", None)]
    manifest = tmp_path / "dataset_manifest.jsonl"
    first = shared_data._protocol_write(tmp_path, records, {})
    payload = manifest.read_bytes()
    second = shared_data._protocol_write(
        tmp_path, [dict(reversed(record.items())) for record in records], {}
    )

    assert payload == manifest.read_bytes()
    assert b"\r" not in payload and payload.endswith(b"\n")
    assert [json.loads(line) for line in payload.splitlines()] == records
    assert first["manifest_sha256"] == second["manifest_sha256"]
    assert first["manifest_sha256"] == hashlib.sha256(payload).hexdigest()


def cache_receipt(record):
    return {
        "id": record["sample_id"],
        "path": record["path"],
        "sha256": record["audio_sha256"],
        "revision": record["dataset_revision"],
        "dataset": record["dataset"],
        "sample_rate_hz": record.get("sample_rate_hz", 8000),
        "duration_seconds": record.get("duration_seconds", 2),
    }


def cached_wav(amplitude=0.01, *, rate=8000, frames=16000):
    return float_wav(FloatSamples([amplitude] * frames), rate)


@pytest.mark.parametrize("legacy", [False, True])
def test_known_audio_omits_missing_wav_and_keeps_valid_receipt(tmp_path, legacy):
    existing, missing = (
        cache_receipt(protocol_record(index, "train", "train")) for index in range(2)
    )
    audio = tmp_path / existing["path"]
    audio.parent.mkdir()
    wav = cached_wav(rate=16000, frames=48000)
    audio.write_bytes(wav)
    existing["sha256"] = hashlib.sha256(wav).hexdigest()
    del existing["sample_rate_hz"], existing["duration_seconds"]
    if legacy:
        folder = tmp_path / "progress-5000"
        folder.mkdir()
        receipt = folder / "source.json"
        value = {"entries": [existing, missing]}
    else:
        receipt = tmp_path / "pilot-audio-receipts.json"
        value = {record["id"]: record for record in (existing, missing)}
    receipt.write_text(json.dumps(value), encoding="utf-8")

    assert shared_data._known_audio(tmp_path) == {
        existing["id"]: {**existing, "sample_rate_hz": 16000, "duration_seconds": 3.0}
    }
    assert json.loads(receipt.read_text(encoding="utf-8")) == value


@pytest.mark.parametrize("fault", ["traversal", "checksum", "symlink"])
def test_known_audio_rejects_untrusted_cache(tmp_path, monkeypatch, fault):
    cached = cache_receipt(protocol_record(0, "train", "train"))
    path = tmp_path / cached["path"]
    path.parent.mkdir()
    if fault == "checksum":
        path.write_bytes(b"contents differ from recorded digest")
        error = "checksum mismatch"
    else:

        def forbid_hash(path):
            pytest.fail("An untrusted cache path was opened")

        monkeypatch.setattr(shared_data, "file_hash", forbid_hash)
        if fault == "traversal":
            cached["path"] = "../outside.wav"
            error = "Invalid cached audio path/ID"
        else:
            is_symlink = type(path).is_symlink
            monkeypatch.setattr(type(path), "is_symlink", lambda p: p == path or is_symlink(p))
            error = "Cached audio symlink forbidden"
    (tmp_path / "pilot-audio-receipts.json").write_text(
        json.dumps({cached["id"]: cached}), encoding="utf-8"
    )

    with pytest.raises(ValueError, match=error):
        shared_data._known_audio(tmp_path)


@pytest.mark.parametrize(
    ("wave", "reason"),
    [
        (cached_wav(0.0), "silent_or_too_quiet"),
        (cached_wav(0.0001), "silent_or_too_quiet"),
        (b"invalid WAV", "invalid_cached_audio"),
    ],
    ids=("silence", "quiet", "malformed"),
)
def test_known_audio_rejects_bad_waveform_even_with_matching_receipt(tmp_path, wave, reason):
    cached = cache_receipt(protocol_record(0, "train", "train"))
    cached["sha256"] = hashlib.sha256(wave).hexdigest()
    path = tmp_path / cached["path"]
    path.parent.mkdir()
    path.write_bytes(wave)
    (tmp_path / "pilot-audio-receipts.json").write_text(
        json.dumps({cached["id"]: cached}), encoding="utf-8"
    )
    invalid = {}

    assert shared_data._known_audio(tmp_path, invalid) == {}
    assert invalid == {cached["id"]: reason}
    assert path.read_bytes() == wave


@pytest.mark.parametrize(
    ("fault", "expected_error"),
    [
        ("manifest", "Protocol manifest/info mismatch"),
        ("info-hash", "Protocol manifest/info mismatch"),
        ("revision", "Protocol revision mismatch"),
        ("version", "Protocol revision mismatch"),
    ],
)
def test_read_and_resume_protocol_reject_mismatched_artifact(tmp_path, fault, expected_error):
    info = shared_data._protocol_write(tmp_path, [protocol_record(0, "train", "train")], {})
    expected_checks = {
        "info-hash": "manifest_sha256",
        "revision": "dataset_revision",
        "version": "protocol_version",
    }
    if fault == "manifest":
        with (tmp_path / "dataset_manifest.jsonl").open("ab") as stream:
            stream.write(b"\n")
    else:
        info[expected_checks[fault]] = "changed"
        (tmp_path / "dataset_info.json").write_text(json.dumps(info), encoding="utf-8")

    with pytest.raises(ValueError, match=expected_error):
        shared_data._read_protocol(tmp_path)
    with pytest.raises(ValueError, match=expected_error):
        shared_data.make_protocol(None, source_snapshot(), tmp_path)


def test_replicate_rejects_provisional_pilot_before_materializing(tmp_path, monkeypatch):
    shared_data._protocol_write(tmp_path, [protocol_record(0, "train", "train")], {})

    def forbid_materialize(*args):
        pytest.fail("Provisional manifest reached the audio materializer")

    monkeypatch.setattr(shared_data, "_pilot_materialize", forbid_materialize)
    with pytest.raises(ValueError, match="Replication requires canonical VERIFIED pilot"):
        shared_data.prepare_pilot(None, source_snapshot(), tmp_path, replicate=True)
    assert not (tmp_path / "replication_report.json").exists()


def test_replicate_missing_audio_stays_partial_despite_old_receipt(tmp_path, monkeypatch):
    records = protocol_pilot_records()
    wav = cached_wav()
    records[1]["audio_sha256"] = hashlib.sha256(wav).hexdigest()
    info = shared_data._protocol_write(tmp_path, records, {})
    missing, existing = (cache_receipt(record) for record in records[:2])
    audio = tmp_path / existing["path"]
    audio.parent.mkdir()
    audio.write_bytes(wav)
    (tmp_path / "pilot-audio-receipts.json").write_text(
        json.dumps({record["id"]: record for record in (missing, existing)}), encoding="utf-8"
    )

    def reject_missing_audio(client, metadata, root, requested, known, rejected, commit):
        assert requested == records
        assert known == {existing["id"]: existing}
        rejected[records[0]["source_file"]] = "invalid_audio"
        return 0

    monkeypatch.setattr(shared_data, "_pilot_materialize", reject_missing_audio)
    result = shared_data.prepare_pilot(None, source_snapshot(), tmp_path, replicate=True)

    assert result["status"] == "PARTIAL"
    assert result["missing"] == [
        record["sample_id"] for record in records if record["sample_id"] != existing["id"]
    ]
    assert result["manifest_sha256"] == info["manifest_sha256"]
    assert json.loads((tmp_path / "replication_report.json").read_text(encoding="utf-8")) == result


def test_replicate_publishes_exact_protocol_to_own_volume(tmp_path, monkeypatch):
    source = tmp_path / "protocol"
    source.mkdir()
    root = tmp_path / "volume"
    root.mkdir()
    records = protocol_pilot_records()
    info = shared_data._protocol_write(source, records, {})
    receipts = {
        record["sample_id"]: {
            "sha256": record["audio_sha256"],
            "sample_rate_hz": 16000,
            "duration_seconds": 3.0,
        }
        for record in records
    }
    monkeypatch.setattr(shared_data, "_known_audio", lambda *_: receipts)
    monkeypatch.setattr(shared_data, "_pilot_materialize", lambda *_: 0)

    def commit():
        for name in ("dataset_manifest.jsonl", "dataset_info.json"):
            assert (root / name).read_bytes() == (source / name).read_bytes()

    result = shared_data.prepare_pilot(
        None, source_snapshot(), root, commit, replicate=True, protocol_root=source
    )
    assert result["status"] == "VERIFIED"
    assert result["manifest_sha256"] == info["manifest_sha256"]


@pytest.mark.parametrize("cached_before_selection", [False, True])
def test_pilot_reselects_audio_duplicated_in_full_test(
    tmp_path, monkeypatch, cached_before_selection
):
    duplicate = protocol_record(0, "train", "train")
    replacement = protocol_record(1, "train", None)
    held_out = protocol_record(2, "test", None)
    records = [duplicate, replacement, held_out]
    shared_data._protocol_write(
        tmp_path,
        [{**record, "audio_sha256": None, "status": "PROVISIONAL"} for record in records],
        {},
    )
    duplicate_receipt = cache_receipt(duplicate)
    known = {
        held_out["sample_id"]: {**cache_receipt(held_out), "sha256": duplicate_receipt["sha256"]}
    }
    if cached_before_selection:
        known[duplicate["sample_id"]] = duplicate_receipt
    monkeypatch.setattr(shared_data, "_known_audio", lambda root, invalid: dict(known))

    exclusions = []

    def select_one(rows, excluded_files):
        exclusions.append(excluded_files)
        chosen = next(
            r["file"] for r in rows if r["split"] == "train" and r["file"] not in excluded_files
        )
        return [
            {**r, "pilot_partition": "train" if r["file"] == chosen else None} for r in rows
        ], {}

    def materialize(client, metadata, root, requested, cache, rejected, commit):
        for original, request in zip(records, requested, strict=True):
            if request["pilot_partition"]:
                cache[request["sample_id"]] = cache_receipt(original)
        return 0

    monkeypatch.setattr(shared_plan, "select_pilot", select_one)
    monkeypatch.setattr(shared_data, "_pilot_materialize", materialize)
    info = shared_data.prepare_pilot(None, source_snapshot(), tmp_path)

    collisions = frozenset({duplicate["source_file"], held_out["source_file"]})
    assert exclusions == ([collisions] if cached_before_selection else [frozenset(), collisions])
    assert info["rejected_samples"] == 2
    saved, _ = shared_data._read_protocol(tmp_path)
    assert [(r["sample_id"], r["audio_sha256"]) for r in saved if r["pilot_partition"]] == [
        (replacement["sample_id"], replacement["audio_sha256"])
    ]
    assert all(
        r["status"] == "PROVISIONAL" and r["audio_sha256"] is None for r in (saved[0], saved[2])
    )


def test_smoke_exports_balanced_manifest_and_resumes_from_receipts(
    tmp_path, monkeypatch, mocked_build
):
    metadata, _ = mocked_build
    shard = metadata["files"][0]
    records = []
    for full, pilot in (
        ("train", "train"),
        ("validation", "validation"),
        ("calibration", "calibration"),
        ("validation", "evaluation"),
    ):
        for label in ("bonafide", "spoof"):
            record = protocol_record(len(records), full, pilot, label)
            record.update(
                source_shard=shard["path"],
                source_sha256=shard["lfs"]["sha256"],
                source_bytes=shard["size"],
                audio_sha256=None,
                status="PROVISIONAL",
            )
            records.append(record)
    protocol = tmp_path / "input"
    protocol.mkdir()
    input_info = shared_data._protocol_write(protocol, records, {})
    read_protocol = shared_data._read_protocol
    monkeypatch.setattr(shared_data, "_read_protocol", lambda root, source: read_protocol(protocol))

    result = shared_data.smoke(None, metadata, tmp_path)

    assert result["status"] == "SMOKE_VERIFIED"
    assert result["samples"] == 8
    assert result["download_bytes"] == shard["size"]
    assert result["resume_download_bytes"] == 0
    assert result["source_manifest_sha256"] == input_info["manifest_sha256"]
    assert result["pilot_status"] == "PROVISIONAL"
    assert result["model_inference"] == "NOT_TESTED"
    verified_rows, _ = read_protocol(tmp_path / "smoke")
    assert len(verified_rows) == 8
    assert all(
        row["sample_rate_hz"] == 8000 and row["duration_seconds"] == 2 for row in verified_rows
    )

    def forbid_download(*args):
        pytest.fail("Resume should use the verified WAV receipts")

    monkeypatch.setattr(vsasv, "download_file", forbid_download)
    resumed = shared_data.smoke(None, metadata, tmp_path)
    assert resumed["download_bytes"] == resumed["resume_download_bytes"] == 0
    assert resumed["manifest_sha256"] == result["manifest_sha256"]


def test_pilot_materializer_rejects_silence_and_records_waveform_details(tmp_path, mocked_build):
    metadata, decoded = mocked_build
    shard = metadata["files"][0]
    records = [protocol_record(0, "train", "train"), protocol_record(1, "train", "train", "spoof")]
    for record in records:
        record.update(
            source_shard=shard["path"],
            source_sha256=shard["lfs"]["sha256"],
            source_bytes=shard["size"],
            audio_sha256=None,
            status="PROVISIONAL",
        )
    decoded[0]["audio"]["array"] = [0.0] * 16000
    decoded[1]["audio"]["sampling_rate"] = 16000
    decoded[1]["audio"]["array"] = [0.03] * 40000
    known, rejected = {}, {}

    shared_data._pilot_materialize(None, metadata, tmp_path, records, known, rejected, lambda: None)

    assert rejected == {records[0]["source_file"]: "silent_or_too_quiet"}
    assert records[0]["sample_id"] not in known
    assert not (tmp_path / records[0]["path"]).exists()
    trusted = known[records[1]["sample_id"]]
    assert trusted["sample_rate_hz"] == 16000 and trusted["duration_seconds"] == 2.5
    assert (
        trusted["sha256"]
        == hashlib.sha256((tmp_path / records[1]["path"]).read_bytes()).hexdigest()
    )


def test_owner_upgrades_legacy_manifest_with_verified_cache_without_download(
    tmp_path, monkeypatch, mocked_build
):
    metadata, _ = mocked_build
    shard = metadata["files"][0]
    records = [protocol_record(0, "train", "train"), protocol_record(1, "train", "train", "spoof")]
    waveforms = [cached_wav(0), cached_wav(rate=16000, frames=48000)]
    receipts = {}
    for record, wav in zip(records, waveforms, strict=True):
        record.update(
            source_shard=shard["path"],
            source_sha256=shard["lfs"]["sha256"],
            source_bytes=shard["size"],
            audio_sha256=hashlib.sha256(wav).hexdigest(),
        )
        audio = tmp_path / record["path"]
        audio.parent.mkdir(exist_ok=True)
        audio.write_bytes(wav)
        receipt = cache_receipt(record)
        del receipt["sample_rate_hz"], receipt["duration_seconds"]
        receipts[record["sample_id"]] = receipt
    (tmp_path / "pilot-audio-receipts.json").write_text(json.dumps(receipts), encoding="utf-8")
    first = shared_data._protocol_write(tmp_path, records, {})

    def forbid_download(*args):
        pytest.fail("Prior snapshot audio should be reused or excluded without a download")

    def select_remaining(rows, excluded_files):
        assert excluded_files == {records[0]["source_file"]}
        return [
            {**row, "pilot_partition": "train" if row["file"] not in excluded_files else None}
            for row in rows
        ], {}

    monkeypatch.setattr(vsasv, "download_file", forbid_download)
    monkeypatch.setattr(shared_plan, "select_pilot", select_remaining)
    upgraded = shared_data.prepare_pilot(None, metadata, tmp_path)
    rows, _ = shared_data._read_protocol(tmp_path)

    assert [row["sample_id"] for row in rows] == [record["sample_id"] for record in records]
    assert upgraded["download_bytes_this_run"] == 0 and upgraded["rejected_samples"] == 1
    assert upgraded["manifest_sha256"] != first["manifest_sha256"]
    assert rows[0]["status"] == "PROVISIONAL" and rows[0]["sample_rate_hz"] is None
    assert rows[0]["pilot_partition"] is None and rows[0]["duration_seconds"] is None
    assert rows[1]["status"] == "VERIFIED" and rows[1]["sample_rate_hz"] == 16000
    assert (
        rows[1]["duration_seconds"] == 3 and rows[1]["audio_sha256"] == records[1]["audio_sha256"]
    )


def full_materialization_records():
    return [
        protocol_record(0, "train", "train"),
        protocol_record(1, "validation", None, "spoof"),
        protocol_record(2, "calibration", None),
        protocol_record(3, "test", None, "spoof"),
    ]


def test_full_materialization_preserves_protocol_and_resumes_all_partitions(tmp_path, monkeypatch):
    records = full_materialization_records()
    source_info = shared_data._protocol_write(tmp_path, records, {})
    paths = [tmp_path / name for name in ("dataset_manifest.jsonl", "dataset_info.json")]
    original = [path.read_bytes() for path in paths]
    cached = {records[0]["sample_id"]: cache_receipt(records[0])}
    downloaded_ids = []
    commit_calls = []

    monkeypatch.setattr(shared_data, "_known_audio", lambda root, invalid=None: cached)

    def materialize(client, metadata, root, selected, known, rejected, commit):
        assert root == tmp_path
        assert [record["pilot_partition"] for record in selected] == [
            "train", "validation", "calibration", "test"
        ]
        assert all(
            record is not canonical for record, canonical in zip(selected, records, strict=True)
        )
        missing = [record for record in selected if record["sample_id"] not in known]
        for record in missing:
            downloaded_ids.append(record["sample_id"])
            known[record["sample_id"]] = cache_receipt(record)
        return 17 if missing else 0

    monkeypatch.setattr(shared_data, "_pilot_materialize", materialize)
    result = shared_data.materialize_full(
        None, source_snapshot(), tmp_path, commit=lambda: commit_calls.append(True)
    )

    assert result["status"] == "MATERIALIZED_ALL_CANDIDATES"
    assert result["source_manifest_sha256"] == source_info["manifest_sha256"]
    assert result["dataset_revision"] == shared_data.VERIFIED_REVISION
    assert result["candidate_provenance"] == "LOCKED_METADATA_NO_REPLACEMENT"
    assert {field: result[field] for field in (
        "expected_samples", "cached_samples", "rejected_samples", "missing_samples",
        "downloaded_bytes",
    )} == {
        "expected_samples": 4, "cached_samples": 4, "rejected_samples": 0,
        "missing_samples": 0, "downloaded_bytes": 17,
    }
    assert downloaded_ids == [record["sample_id"] for record in records[1:]]
    assert [path.read_bytes() for path in paths] == original
    assert shared_data._read_protocol(tmp_path)[0] == records
    assert json.loads((tmp_path / "full-materialization.json").read_text()) == result
    assert commit_calls

    resumed = shared_data.materialize_full(None, source_snapshot(), tmp_path)
    assert resumed["downloaded_bytes"] == 0
    assert resumed["cached_samples"] == 4
    assert downloaded_ids == [record["sample_id"] for record in records[1:]]
    assert [path.read_bytes() for path in paths] == original


def test_full_materialization_distinguishes_rejected_and_unexplained_missing(tmp_path, monkeypatch):
    records = full_materialization_records()
    shared_data._protocol_write(tmp_path, records, {})
    manifest = tmp_path / "dataset_manifest.jsonl"
    original = manifest.read_bytes()
    prior = {records[1]["source_file"]: "outside_2_to_15_seconds"}
    (tmp_path / "pilot-rejections.json").write_text(json.dumps(prior))
    cached = {records[0]["sample_id"]: cache_receipt(records[0])}
    monkeypatch.setattr(shared_data, "_known_audio", lambda root, invalid=None: cached)

    def materialize(client, metadata, root, selected, known, rejected, commit):
        assert rejected == prior
        rejected[records[2]["source_file"]] = "silent_or_too_quiet"
        return 5

    monkeypatch.setattr(shared_data, "_pilot_materialize", materialize)
    result = shared_data.materialize_full(None, source_snapshot(), tmp_path)

    assert result["status"] == "MATERIALIZED_WITH_REJECTIONS"
    assert result["expected_samples"] == 4
    assert result["cached_samples"] == 1
    assert result["rejected_samples"] == 2
    assert result["missing_samples"] == 1
    assert result["downloaded_bytes"] == 5
    assert manifest.read_bytes() == original
    saved_rejections = json.loads((tmp_path / "pilot-rejections.json").read_text())
    assert saved_rejections == {**prior, records[2]["source_file"]: "silent_or_too_quiet"}


def test_full_materialization_rejects_audio_collisions_without_reassignment(tmp_path, monkeypatch):
    records = full_materialization_records()
    shared_data._protocol_write(tmp_path, records, {})
    original = (tmp_path / "dataset_manifest.jsonl").read_bytes()
    cached = {record["sample_id"]: cache_receipt(record) for record in records}
    cached[records[3]["sample_id"]]["sha256"] = cached[records[0]["sample_id"]]["sha256"]
    monkeypatch.setattr(shared_data, "_known_audio", lambda root, invalid=None: cached)
    monkeypatch.setattr(shared_data, "_pilot_materialize", lambda *args: 0)

    result = shared_data.materialize_full(None, source_snapshot(), tmp_path)

    assert result["status"] == "MATERIALIZED_WITH_REJECTIONS"
    assert result["rejected_samples"] == 2
    assert result["missing_samples"] == 0
    assert (tmp_path / "dataset_manifest.jsonl").read_bytes() == original
    assert shared_data._read_protocol(tmp_path)[0] == records
    rejected = json.loads((tmp_path / "pilot-rejections.json").read_text())
    assert set(rejected) == {records[0]["source_file"], records[3]["source_file"]}


def replacement_row(record, index, *, speaker=None, kind=None):
    speaker = speaker or record["speaker_id"]
    kind = kind or record["utt_type"]
    return {
        "file": f"{speaker}/{kind}-replacement-{index}.wav",
        "label": speaker,
        "utt_type": kind,
        "shard": record["source_shard"],
        "row": index,
    }


def test_full_v3_replacements_preserve_pilot_split_label_and_reproduce_selection():
    records = full_materialization_records()
    original = json.dumps(records, sort_keys=True)
    failed = records[1]
    blocked = replacement_row(failed, 10)
    candidates = [
        replacement_row(failed, 11),
        replacement_row(failed, 12),
        blocked,
        replacement_row(failed, 13, speaker=records[3]["speaker_id"]),
        replacement_row(failed, 14, kind="bonafide"),
    ]
    rejected = {failed["source_file"]: "outside_2_to_15_seconds", blocked["file"]: "invalid_audio"}
    shard = source_shard(0, b"mock shard")
    members = {shard["path"]: shard}

    replaced, changes = shared_data._replace_full_rejections(records, candidates, members, rejected)
    replay, replay_changes = shared_data._replace_full_rejections(
        records, list(reversed(candidates)), members, dict(reversed(rejected.items()))
    )

    assert replay == replaced and replay_changes == changes
    assert json.dumps(records, sort_keys=True) == original
    assert replaced[0] == records[0]
    assert replaced[2:] == records[2:]
    selected = replaced[1]
    assert selected["speaker_id"] == failed["speaker_id"]
    assert selected["partition"] == "validation"
    assert selected["binary_label"] == "spoof"
    assert selected["pilot_partition"] is None
    assert selected["source_file"] in {candidates[0]["file"], candidates[1]["file"]}
    assert selected["source_file"] not in rejected
    assert selected["status"] == "PROVISIONAL" and selected["audio_sha256"] is None
    assert selected["sample_id"] != failed["sample_id"]
    assert selected["source_sha256"] == shard["lfs"]["sha256"]
    assert changes == [{
        "old_sample_id": failed["sample_id"], "new_sample_id": selected["sample_id"],
        "reason": "outside_2_to_15_seconds", "partition": "validation", "binary_label": "spoof",
    }]
    splits = {}
    for record in replaced:
        assert splits.setdefault(record["speaker_id"], record["partition"]) == record["partition"]


def test_full_v3_replacements_do_not_borrow_an_existing_test_speaker():
    records = full_materialization_records()
    failed = records[1]
    candidate = replacement_row(failed, 10, speaker=records[3]["speaker_id"])
    shard = source_shard(0, b"mock shard")

    with pytest.raises(ValueError, match="same split and label"):
        shared_data._replace_full_rejections(
            records, [candidate], {shard["path"]: shard}, {failed["source_file"]: "invalid_audio"}
        )


def test_full_v3_replacements_never_replace_a_failed_locked_pilot_member():
    records = full_materialization_records()
    original = json.dumps(records, sort_keys=True)
    shard = source_shard(0, b"mock shard")

    with pytest.raises(ValueError, match="locked pilot"):
        shared_data._replace_full_rejections(
            records, [replacement_row(records[0], 10)], {shard["path"]: shard},
            {records[0]["source_file"]: "invalid_audio"},
        )
    assert json.dumps(records, sort_keys=True) == original
