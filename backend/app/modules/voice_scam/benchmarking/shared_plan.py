"""Select VSASV rows from metadata before reading audio or model scores."""

import hashlib
from collections import Counter, defaultdict, deque
from collections.abc import Iterable, Iterator, Mapping, Set
from typing import Any

from .import_vsasv import TYPE_MAP, source_identity

SEED = "shipcode-vsasv-shared-v1"
SPLIT_PERCENT = {"train": 70, "validation": 10, "calibration": 5, "test": 15}
LABELS = ("bonafide", "spoof")
SPOOF_TYPES = tuple(kind for kind, label in TYPE_MAP.items() if label == "spoof")
FULL_TARGET = 50_000
PILOT_TARGETS = {"train": 5600, "validation": 800, "calibration": 400, "evaluation": 1200}
PILOT_VALIDATION_PERCENT = 40

Row = dict[str, Any]
Locator = tuple[str, int]


def _rank(namespace: str, identity: str) -> bytes:
    return hashlib.sha256(f"{SEED}:{namespace}:{identity}".encode()).digest()


def speaker_split(speaker: str) -> str:
    """Assign one immutable split even when the pool size or sample target changes."""
    point = int.from_bytes(_rank("split", speaker)[:8]) % 100
    for split, percent in SPLIT_PERCENT.items():
        if point < percent:
            return split
        point -= percent
    raise AssertionError("Split percentages must sum to 100")


def _targets(target: int) -> dict[str, dict[str, int]]:
    counts = {split: (target * percent) // 100 for split, percent in SPLIT_PERCENT.items()}
    by_remainder = sorted(SPLIT_PERCENT, key=lambda split: -(target * SPLIT_PERCENT[split] % 100))
    for split in by_remainder[: target - sum(counts.values())]:
        counts[split] += 1
    targets = {}
    extra_label = 0
    for split, count in counts.items():
        targets[split] = dict.fromkeys(LABELS, count // 2)
        if count % 2:
            targets[split][LABELS[extra_label]] += 1
            extra_label = 1 - extra_label
    return targets


def _read_rows(rows: Iterable[Mapping[str, Any]]) -> tuple[dict[str, Row], dict[str, int], int]:
    unique: dict[str, Row] = {}
    files_by_locator: dict[Locator, str] = {}
    sizes: dict[str, int] = {}
    duplicates = 0
    for row in rows:
        file, speaker, kind = row.get("file"), row.get("label"), row.get("utt_type")
        shard, index = row.get("shard"), row.get("row")
        if (
            not isinstance(file, str)
            or not isinstance(speaker, str)
            or not isinstance(kind, str)
            or not isinstance(shard, str)
            or not shard
            or type(index) is not int
            or index < 0
        ):
            raise ValueError("INVALID_VSASV_METADATA")
        locator = (shard, index)
        size = row.get("shard_size")
        if size is not None:
            if type(size) is not int or size <= 0 or sizes.setdefault(shard, size) != size:
                raise ValueError("INVALID_VSASV_SHARD_SIZE")
        if files_by_locator.setdefault(locator, file) != file:
            raise ValueError("CONFLICTING_SOURCE_LOCATOR")
        item = {"file": file, "label": speaker, "utt_type": kind, "shard": shard, "row": index}
        _, normalized_label, _ = source_identity(item)
        item["normalized_label"] = normalized_label
        existing = unique.get(file)
        if existing is not None:
            duplicates += 1
            if (existing["label"], existing["utt_type"]) != (speaker, kind):
                raise ValueError("CONFLICTING_SOURCE_FILE")
            if locator >= (existing["shard"], existing["row"]):
                continue
        unique[file] = item
    return unique, sizes, duplicates


def _shards_needed(
    by_shard: dict[str, list[Row]],
    sizes: dict[str, int],
    targets: dict[str, dict[str, int]],
    cap: int,
) -> dict[str, int]:
    # Use deterministic cheaper shards first. Stop once the prefix can satisfy all feasible
    # quotas, so sampling need not materialize every parquet just to retrieve a few rows.
    ranks = sorted(
        by_shard, key=lambda shard: (sizes.get(shard, float("inf")), _rank("shard", shard), shard)
    )
    needed: Counter[tuple[str, str]] = Counter()
    capacity: Counter[tuple[str, str]] = Counter()
    occurrences: Counter[tuple[str, str]] = Counter()
    for items in by_shard.values():
        for row in items:
            key = (row["label"], row["normalized_label"])
            if occurrences[key] < cap:
                capacity[row["split"], row["normalized_label"]] += 1
                occurrences[key] += 1
    for split, target in targets.items():
        for label, other in (LABELS, LABELS[::-1]):
            desired = target[label] + max(0, target[other] - capacity[split, other])
            needed[split, label] = min(desired, capacity[split, label])

    remaining = needed.total()
    selected: dict[str, int] = {}
    occurrences.clear()
    for shard in ranks:
        if remaining == 0:
            break
        for row in by_shard[shard]:
            key = (row["label"], row["normalized_label"])
            quota = (row["split"], row["normalized_label"])
            if needed[quota] and occurrences[key] < cap:
                occurrences[key] += 1
                needed[quota] -= 1
                remaining -= 1
                selected.setdefault(shard, len(selected))
    # Preserve rare spoof families where available, even if the cheap sample quotas would
    # otherwise take only the dominant family. At most one extra shard per missing family.
    first_available: dict[tuple[str, str], str] = {}
    covered: set[tuple[str, str]] = set()
    for shard in ranks:
        for row in by_shard[shard]:
            key = (row["split"], row["utt_type"])
            if row["normalized_label"] == "spoof" and targets[row["split"]]["spoof"] >= 2:
                first_available.setdefault(key, shard)
                if shard in selected:
                    covered.add(key)
    for key, shard in sorted(first_available.items()):
        if key not in covered:
            selected.setdefault(shard, len(selected))
    return selected


def _rotate(streams: Iterable[Iterator[Row]]) -> Iterator[Row]:
    queues = deque(streams)
    while queues:
        queue = queues.popleft()
        row = next(queue, None)
        if row is not None:
            yield row
            queues.append(queue)


def _spread(rows: list[Row], shards: dict[str, int]) -> Iterator[Row]:
    by_speaker: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        by_speaker[row["label"]].append(row)
    speakers = sorted(by_speaker, key=lambda speaker: (_rank("speaker", speaker), speaker))
    return _rotate(
        iter(
            sorted(
                by_speaker[speaker],
                key=lambda row: (shards[row["shard"]], _rank("file", row["file"]), row["file"]),
            )
        )
        for speaker in speakers
    )


def _spoof_rows(by_type: dict[str, list[Row]], shards: dict[str, int]) -> Iterator[Row]:
    # Give rare types the first slot and rotate types while both have valid candidates.
    return _rotate(
        _spread(by_type[kind], shards)
        for kind in sorted(SPOOF_TYPES, key=lambda kind: len(by_type[kind]))
    )


def _select_split(
    by_type: dict[str, list[Row]],
    desired: dict[str, int],
    shards: dict[str, int],
    cap: int,
    *,
    balance: bool = False,
) -> list[Row]:
    counts: Counter[tuple[str, str]] = Counter()
    pools = {
        "bonafide": _spread(by_type["bonafide"], shards),
        "spoof": _spoof_rows(by_type, shards),
    }

    def take(label: str, count: int) -> list[Row]:
        picked: list[Row] = []
        while len(picked) < count:
            row = next(pools[label], None)
            if row is None:
                break
            key = (row["label"], label)
            if counts[key] < cap:
                counts[key] += 1
                picked.append(row)
        return picked

    bonafide, spoof = take("bonafide", desired["bonafide"]), take("spoof", desired["spoof"])
    if balance:
        matched = min(len(bonafide), len(spoof))
        return bonafide[:matched] + spoof[:matched]
    # Keep the split assignment and cap even if one label needs to fill the other's deficit.
    bonafide.extend(take("bonafide", desired["spoof"] - len(spoof)))
    spoof.extend(take("spoof", max(0, desired["bonafide"] - len(bonafide))))
    return bonafide + spoof


def _summarize_split(picked: list[Row], desired: dict[str, int]) -> dict[str, Any]:
    count = sum(desired.values())
    labels = Counter(row["normalized_label"] for row in picked)
    taxonomy = Counter(row["utt_type"] for row in picked)
    return {
        "target": count,
        "selected": len(picked),
        "shortfall": count - len(picked),
        "speakers": len({row["label"] for row in picked}),
        "label_counts": {label: labels[label] for label in LABELS},
        "label_targets": desired,
        "label_shortfalls": {label: max(0, desired[label] - labels[label]) for label in LABELS},
        "taxonomy_counts": {kind: taxonomy[kind] for kind in TYPE_MAP},
    }


def plan(
    rows: Iterable[Mapping[str, Any]],
    target: int = 5000,
    excluded_test_speakers: Set[str] = frozenset(),
) -> tuple[list[Row], dict[str, Any]]:
    """Plan speaker-disjoint splits with a best-effort target and no reassignment."""
    if type(target) is not int or target < 1:
        raise ValueError("INVALID_SAMPLE_TARGET")
    unique, sizes, duplicates = _read_rows(rows)
    cap = max(40, target // 100)
    targets = _targets(target)
    by_shard: dict[str, list[Row]] = defaultdict(list)
    speaker_splits: dict[str, str] = {}
    excluded_rows = 0
    excluded_speakers: set[str] = set()
    for row in unique.values():
        speaker = row["label"]
        split = speaker_splits.get(speaker)
        if split is None:
            split = speaker_splits[speaker] = speaker_split(speaker)
        if split == "test" and speaker in excluded_test_speakers:
            excluded_rows += 1
            excluded_speakers.add(speaker)
            continue
        row["split"] = split
        by_shard[row["shard"]].append(row)

    shards = _shards_needed(by_shard, sizes, targets, cap)
    candidates: dict[str, dict[str, list[Row]]] = {
        split: {kind: [] for kind in TYPE_MAP} for split in SPLIT_PERCENT
    }
    for shard in shards:
        for row in by_shard[shard]:
            candidates[row["split"]][row["utt_type"]].append(row)

    selected: list[Row] = []
    splits: dict[str, Any] = {}
    for split, desired in targets.items():
        picked = _select_split(candidates[split], desired, shards, cap)
        selected.extend(picked)
        splits[split] = _summarize_split(picked, desired)
    selected_shards = sorted({row["shard"] for row in selected})
    report = {
        "seed": SEED,
        "target": target,
        "selected": len(selected),
        "shortfall": target - len(selected),
        "split_percent": SPLIT_PERCENT.copy(),
        "max_rows_per_speaker_per_label": cap,
        "selected_shards": selected_shards,
        "expected_download_bytes": (
            sum(sizes[shard] for shard in selected_shards)
            if all(shard in sizes for shard in selected_shards)
            else None
        ),
        "cross_target_subset_guaranteed": False,
        "unique_source_files": len(unique),
        "duplicate_source_rows": duplicates,
        "test_pilot_rows_excluded": excluded_rows,
        "test_pilot_speakers_excluded": len(excluded_speakers),
        "origin_scope": "speaker_proxy",
        "original_recordings_verified": False,
        "splits": splits,
    }
    return selected, report


def select_pilot(
    records: Iterable[Mapping[str, Any]], excluded_files: Set[str] = frozenset()
) -> tuple[list[Row], dict[str, Any]]:
    """Replay pilot selection on the same full cohort, retaining row order and metadata."""
    updated = [dict(record, pilot_partition=None) for record in records]
    candidates: dict[str, dict[str, list[Row]]] = {
        partition: {kind: [] for kind in TYPE_MAP} for partition in PILOT_TARGETS
    }
    excluded = 0
    for row in updated:
        split = row["split"]
        if split == "test":
            continue
        if row["file"] in excluded_files:
            excluded += 1
            continue
        if split == "validation":
            point = int.from_bytes(_rank("pilot-validation", row["label"])[:8]) % 100
            split = "validation" if point < PILOT_VALIDATION_PERCENT else "evaluation"
        candidates[split][row["utt_type"]].append(row)

    partitions: dict[str, Any] = {}
    pilot_target = sum(PILOT_TARGETS.values())
    pilot_selected = 0
    # Rank the whole cohort's shards so adding an exclusion cannot change their relative order.
    shards = {shard: rank for rank, shard in enumerate(sorted({r["shard"] for r in updated}))}
    # The frozen cohort already caps each speaker per label. A second, lower cap can
    # make a balanced quota impossible even when enough rows remain after round robin.
    cap = FULL_TARGET // 100
    for partition, target in PILOT_TARGETS.items():
        desired = dict.fromkeys(LABELS, target // 2)
        picked = _select_split(candidates[partition], desired, shards, cap, balance=True)
        for row in picked:
            row["pilot_partition"] = partition
        pilot_selected += len(picked)
        partitions[partition] = _summarize_split(picked, desired)

    return updated, {
        "target": pilot_target,
        "selected": pilot_selected,
        "shortfall": pilot_target - pilot_selected,
        "excluded_files": excluded,
        "max_rows_per_speaker_per_label": cap,
        "full_validation_speaker_percent": {
            "validation": PILOT_VALIDATION_PERCENT,
            "evaluation": 100 - PILOT_VALIDATION_PERCENT,
        },
        "partitions": partitions,
    }


def plan_protocol(
    rows: Iterable[Mapping[str, Any]], excluded_test_speakers: Set[str] = frozenset()
) -> tuple[list[Row], dict[str, Any]]:
    """Plan a provisional full cohort and a nested pilot without decoding audio."""
    records, full = plan(rows, target=FULL_TARGET, excluded_test_speakers=excluded_test_speakers)
    records, pilot = select_pilot(records)
    return records, {
        "status": "PROVISIONAL",
        "origin_scope": full["origin_scope"],
        "original_recordings_verified": full["original_recordings_verified"],
        "full": {**full, "status": "PROVISIONAL"},
        "pilot": pilot,
    }
