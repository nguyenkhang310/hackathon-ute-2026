import json
from collections import Counter
from itertools import count

import pytest

from app.modules.voice_scam.benchmarking.shared_plan import (
    SPLIT_PERCENT,
    plan,
    plan_protocol,
    select_pilot,
    speaker_split,
)

TAXONOMY = ("bonafide", "adversarial_attack", "voice_conversion")


def _speakers(split, limit):
    speakers = (f"id{index:05d}" for index in count())
    result = []
    for speaker in speakers:
        if speaker_split(speaker) == split:
            result.append(speaker)
        if len(result) == limit:
            return result


def _rows(speakers, kinds=TAXONOMY, samples=8, *, shard="data/a.parquet", size=None):
    return [
        {
            "file": f"{speaker}/{shard.rsplit('/', 1)[-1]}-{kind}-{index}.wav",
            "label": speaker,
            "utt_type": kind,
            "shard": shard,
            "row": row,
            "shard_size": size,
        }
        for row, (speaker, kind, index) in enumerate(
            (speaker, kind, index)
            for speaker in speakers
            for kind in kinds
            for index in range(samples)
        )
    ]


@pytest.fixture
def speakers():
    return [speaker for split in SPLIT_PERCENT for speaker in _speakers(split, 20)]


def test_plan_is_order_independent_balanced_and_serializable(speakers):
    rows = _rows(speakers)
    selected, report = plan(rows, target=200)
    assert (selected, report) == plan(reversed(rows), target=200)
    assert json.loads(json.dumps(report)) == report
    assert len(selected) == 200
    assert len({row["file"] for row in selected}) == 200
    assert all("normalized_label" not in row and "split" not in row for row in rows)
    assert report["origin_scope"] == "speaker_proxy"
    assert report["original_recordings_verified"] is False
    assert report["expected_download_bytes"] is None
    for split, percent in SPLIT_PERCENT.items():
        evidence = report["splits"][split]
        assert evidence["selected"] == 2 * percent
        assert evidence["label_counts"] == {"bonafide": percent, "spoof": percent}
        taxonomy = evidence["taxonomy_counts"]
        assert abs(taxonomy["voice_conversion"] - taxonomy["adversarial_attack"]) <= 1


def test_speaker_assignment_stable_and_pilot_excluded_from_test(speakers):
    test_pilot = _speakers("test", 1)[0]
    train_pilot = _speakers("train", 1)[0]
    rows = _rows(speakers, samples=2)
    excluded = {test_pilot, train_pilot}
    small, _ = plan(rows, target=100, excluded_test_speakers=excluded)
    large, report = plan(rows, target=400, excluded_test_speakers=excluded)
    assert all(row["label"] != test_pilot for row in small + large)
    assert any(row["label"] == train_pilot and row["split"] == "train" for row in large)
    by_speaker = {}
    for row in small + large:
        assert by_speaker.setdefault(row["label"], row["split"]) == row["split"]
        assert row["split"] == speaker_split(row["label"])
    assert report["test_pilot_speakers_excluded"] == 1
    assert report["test_pilot_rows_excluded"] == 6
    assert report["cross_target_subset_guaranteed"] is False


def test_plan_caps_speakers_and_reports_unbalanced_shortfall():
    speaker = _speakers("train", 1)[0]
    rows = _rows([speaker], kinds=("bonafide",), samples=90)
    selected, report = plan(rows, target=200)
    train = report["splits"]["train"]
    assert report["max_rows_per_speaker_per_label"] == 40
    assert len(selected) == 40 and report["shortfall"] == 160
    assert train["speakers"] == 1
    assert train["label_shortfalls"] == {"bonafide": 30, "spoof": 70}
    assert Counter(row["normalized_label"] for row in selected) == {"bonafide": 40}


def test_plan_reports_missing_class_when_filling_split_quota():
    train_speakers = _speakers("train", 2)
    selected, report = plan(_rows(train_speakers, kinds=("bonafide",), samples=8), target=20)
    assert len(selected) == 14
    assert report["splits"]["train"]["shortfall"] == 0
    assert report["splits"]["train"]["label_shortfalls"]["spoof"] == 7


def test_duplicate_source_metadata_keeps_one_file_and_validates_conflicts(speakers):
    rows = _rows(speakers)
    copy = {**rows[0], "shard": "data/duplicate.parquet", "row": 100}
    selected, report = plan([copy, *rows], target=2000)
    assert report["duplicate_source_rows"] == 1
    assert report["unique_source_files"] == len(rows)
    assert selected == plan(rows, target=2000)[0]
    assert len({row["file"] for row in selected}) == len(selected)
    assert copy["shard"] not in report["selected_shards"]
    with pytest.raises(ValueError, match="CONFLICTING_SOURCE_FILE"):
        plan([*rows, {**copy, "utt_type": "voice_conversion"}])
    with pytest.raises(ValueError, match="CONFLICTING_SOURCE_LOCATOR"):
        plan([*rows, {**rows[0], "file": f"{rows[0]['label']}/other.wav"}])


def test_shard_selection_tracks_bytes_and_preserves_rare_taxonomy(speakers):
    cheap = _rows(speakers, kinds=("bonafide", "voice_conversion"), size=100)
    rare = _rows(speakers, kinds=("adversarial_attack",), shard="data/b.parquet", size=200)
    unused = _rows(speakers, shard="data/c.parquet", size=2000)
    rows, report = plan([*unused, *rare, *cheap], target=200)
    assert len(rows) == 200
    assert report["selected_shards"] == ["data/a.parquet", "data/b.parquet"]
    assert report["expected_download_bytes"] == 300
    for evidence in report["splits"].values():
        assert evidence["taxonomy_counts"]["adversarial_attack"] > 0
        assert evidence["taxonomy_counts"]["voice_conversion"] > 0


def test_empty_pool_and_invalid_metadata():
    assert plan([], target=1)[1]["shortfall"] == 1
    with pytest.raises(ValueError, match="INVALID_SAMPLE_TARGET"):
        plan([], target=False)
    with pytest.raises(ValueError, match="INVALID_VSASV_METADATA"):
        plan([{"file": "wrong"}])


@pytest.fixture(scope="module")
def protocol_inputs():
    counts = {"train": 85, "validation": 30, "calibration": 20, "test": 25}
    speakers = [speaker for split, size in counts.items() for speaker in _speakers(split, size)]
    return _rows(speakers, samples=220), {_speakers("test", 1)[0]}


@pytest.fixture(scope="module")
def protocol_result(protocol_inputs):
    rows, excluded = protocol_inputs
    return plan_protocol(rows, excluded_test_speakers=excluded)


def test_protocol_reproducible_full_and_balanced_nested_pilot(protocol_inputs, protocol_result):
    rows, excluded = protocol_inputs
    records, info = protocol_result
    assert plan_protocol(reversed(rows), excluded_test_speakers=excluded) == protocol_result
    assert json.loads(json.dumps(info)) == info
    assert info["status"] == info["full"]["status"] == "PROVISIONAL"
    assert info["origin_scope"] == "speaker_proxy"
    assert info["original_recordings_verified"] is False
    assert len(records) == len({row["file"] for row in records}) == 50_000
    assert Counter(row["split"] for row in records) == {
        "train": 35_000,
        "validation": 5000,
        "calibration": 2500,
        "test": 7500,
    }
    assert info["pilot"]["selected"] == 8000 and info["pilot"]["shortfall"] == 0
    expected = {"train": 5600, "validation": 800, "calibration": 400, "evaluation": 1200}
    speakers = {}
    group_counts: Counter[tuple[str, str]] = Counter()
    for record in records:
        assert record["label"] not in excluded
        partition = record["pilot_partition"]
        if record["split"] == "test":
            assert partition is None
        if partition is not None:
            full_split = "validation" if partition == "evaluation" else partition
            assert record["split"] == full_split
            assert speakers.setdefault(record["label"], partition) == partition
            group_counts[partition, record["normalized_label"]] += 1
    for partition, expected_count in expected.items():
        assert group_counts[partition, "bonafide"] == expected_count // 2
        assert group_counts[partition, "spoof"] == expected_count // 2


def test_replay_keeps_full_membership_and_replaces_rejected_pilot_rows(protocol_result):
    records, _ = protocol_result
    rejected = next(row for row in records if row["pilot_partition"] == "train")
    working = [{**row, "validated": row is not rejected} for row in records]
    excluded = {rejected["file"]}
    replay, info = select_pilot(working, excluded_files=excluded)
    assert [row["file"] for row in replay] == [row["file"] for row in working]
    assert info["selected"] == 8000 and info["excluded_files"] == 1
    assert rejected["pilot_partition"] == "train"
    assert [row["pilot_partition"] for row in replay if row["file"] in excluded] == [None]
    for original, updated in zip(working, replay, strict=True):
        assert {**original, "pilot_partition": updated["pilot_partition"]} == updated
    assert select_pilot(replay, excluded_files=excluded) == (replay, info)


def test_pilot_uses_available_evaluation_rows_when_speaker_counts_are_uneven():
    def validation_rows(speakers, samples, shard="data/a.parquet"):
        return [
            {
                **row,
                "split": "validation",
                "normalized_label": "bonafide" if row["utt_type"] == "bonafide" else "spoof",
            }
            for row in _rows(speakers, ("bonafide", "voice_conversion"), samples, shard=shard)
        ]

    probe, _ = select_pilot(validation_rows(_speakers("validation", 20), 1))
    evaluation_speakers = dict.fromkeys(
        row["label"] for row in probe if row["pilot_partition"] == "evaluation"
    )
    counts = dict(zip(evaluation_speakers, (140, 130, 120, 110, 100, 5), strict=False))
    records = [
        row
        for speaker, samples in counts.items()
        for row in validation_rows([speaker], samples, shard=f"data/{speaker}.parquet")
    ]

    selected, info = select_pilot(records)
    evaluation = info["partitions"]["evaluation"]
    assert evaluation["label_counts"] == {"bonafide": 600, "spoof": 600}
    assert evaluation["speakers"] == len(counts) == 6
    assert {row["label"] for row in selected if row["pilot_partition"] == "evaluation"} == set(
        counts
    )
    assert all(
        {**old, "pilot_partition": new["pilot_partition"]} == new
        for old, new in zip(records, selected, strict=True)
    )


def test_pilot_shortfalls_remain_balanced_and_preserve_full_splits(speakers):
    rows = _rows(speakers, kinds=("bonafide",), samples=2)
    full, info = plan_protocol(rows)
    assert len(full) == len(rows)
    assert all(row["pilot_partition"] is None for row in full)
    assert info["pilot"]["shortfall"] == 8000
    assert info["full"]["shortfall"] == 50_000 - len(rows)
