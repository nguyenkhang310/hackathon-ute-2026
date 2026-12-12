import csv
import hashlib
import math
from dataclasses import replace

import httpx
import pytest
from pydantic import ValidationError

from app.modules.voice_scam.benchmarking.evaluate import (
    build_report,
    pair_report,
    same_speaker_report,
    strata,
)
from app.modules.voice_scam.benchmarking.import_vsasv import source_identity, split_for
from app.modules.voice_scam.benchmarking.manifest import Entry, load_manifest, resolve_audio
from app.modules.voice_scam.benchmarking.metrics import (
    calibrate,
    operating_metrics,
    ranking_metrics,
)
from app.modules.voice_scam.benchmarking.vsasv import download_file, snapshot
from app.modules.voice_scam.contracts import VoiceReport
from app.modules.voice_scam.local import Segment
from app.modules.voice_scam.summary import summarize


def entry(**updates):
    values = dict(
        id="clip1",
        path="one.wav",
        label="bonafide",
        split="calibration",
        speaker_id="speaker1",
        origin_id="source1",
        sha256="a" * 64,
        dataset="synthetic-fixture",
        revision="fixture-v1",
    )
    return Entry(**{**values, **updates})


def write_manifest(tmp_path, entries):
    from dataclasses import asdict

    path = tmp_path / "manifest.csv"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(asdict(entries[0])))
        writer.writeheader()
        writer.writerows(asdict(e) for e in entries)
    return path


def row(id, label, score, split="evaluation", **metadata):
    return {
        "id": id,
        "label": label,
        "target": int(label == "spoof"),
        "score": score,
        "split": split,
        "condition": "raw",
        "error": None,
        "dataset": "fixture",
        "dialect": "unknown",
        "generator": "unknown",
        "channel": "unknown",
        "code_switching": "unknown",
        "similarity": "unknown",
        "pair_id": "",
        **metadata,
    }


@pytest.mark.parametrize(
    "scores,auc,eer",
    [
        ([0.0, 0.0, 1.0, 1.0], 1.0, 0.0),
        ([1.0, 1.0, 0.0, 0.0], 0.0, 1.0),
        ([1.0, 1.0, 1.0, 1.0], 0.5, 0.5),
    ],
)
def test_metrics_perfect_inverted_and_tied_scores(scores, auc, eer):
    result = ranking_metrics([0, 0, 1, 1], scores)
    assert result["roc_auc"] == pytest.approx(auc)
    assert result["eer"] == pytest.approx(eer)
    assert result["score_orientation_warning"] == (auc < 0.5)


@pytest.mark.parametrize(
    "labels,scores",
    [
        ([0, 0], [0.0, 1.0]),
        ([0, 1], [0.0, math.nan]),
        ([0, 1], [0.0, math.inf]),
        ([0, 1], [0.0]),
        ([False, True], [0.0, 1.0]),
    ],
)
def test_invalid_metric_inputs_rejected(labels, scores):
    with pytest.raises(ValueError):
        ranking_metrics(labels, scores)


@pytest.mark.parametrize(
    "kind,expected",
    [("bonafide", "bonafide"), ("voice_conversion", "spoof"), ("adversarial_attack", "spoof")],
)
def test_verified_vsasv_schema_uses_utt_type_not_speaker_label(kind, expected):
    speaker, label, attack = source_identity(
        {"file": "id01024/example.wav", "label": "id01024", "utt_type": kind}
    )
    assert speaker == "id01024" and label == expected and attack == kind


@pytest.mark.parametrize(
    "row",
    [
        {"file": "id01024/example.wav", "label": "spoof", "utt_type": "voice_conversion"},
        {"file": "id01025/example.wav", "label": "id01024", "utt_type": "bonafide"},
        {"file": "id01024/example.wav", "label": "id01024", "utt_type": "unverified-generator"},
    ],
)
def test_vsasv_importer_refuses_guessed_classes_or_identity_mismatch(row):
    with pytest.raises(ValueError):
        source_identity(row)


def test_speaker_split_is_stable_independent_of_utterance_and_attack():
    assert split_for("id01024") == split_for("id01024")
    assert {split_for(f"id{i:05d}") for i in range(100)} == {"calibration", "evaluation"}
    # One speaker always receives one split before utterance/type/model score is consulted.
    assert split_for("id01024") == "calibration"


def test_same_speaker_diagnostic_does_not_match_ids_across_datasets():
    rows = [
        row("b1", "bonafide", -1, speaker_id="a"),
        row("s1", "spoof", 1, speaker_id="a", dataset="other"),
    ]
    assert same_speaker_report(rows, 0)["metrics"] is None
    rows.append(row("s2", "spoof", 2, speaker_id="a"))
    result = same_speaker_report(rows, 0)
    assert result["shared_speaker_count"] == 1
    assert result["metrics"]["n"] == 2
    assert "not verified" in result["note"]


def test_attack_type_metrics_share_bonafide_pool_but_not_other_attacks():
    rows = [
        row("b1", "bonafide", -1),
        row("s1", "spoof", 2, attack_type="voice_conversion"),
        row("s2", "spoof", -2, attack_type="adversarial_attack"),
    ]
    groups = strata(rows, 0)["attack_type"]
    assert groups["voice_conversion"]["bonafide"] == 1
    assert groups["voice_conversion"]["miss_rate"] == 0
    assert groups["adversarial_attack"]["bonafide"] == 1
    assert groups["adversarial_attack"]["miss_rate"] == 1


def test_calibration_controls_false_alarms_and_never_reads_evaluation():
    labels, scores = [0, 0, 1, 1], [-3.0, -1.0, 1.0, 3.0]
    threshold = calibrate(labels, scores, 0)
    assert threshold == 1
    metrics = operating_metrics(labels, scores, threshold)
    assert metrics["false_alarm_rate"] == 0 and metrics["miss_rate"] == 0
    rows = [
        row("c1", "bonafide", -1.0, "calibration"),
        row("c2", "spoof", 1.0, "calibration"),
        row("e1", "bonafide", -2.0),
        row("e2", "spoof", 2.0),
    ]
    first = build_report(rows, max_false_alarm=0.05, provenance={})
    rows[-1]["score"], rows[-2]["score"] = -100.0, 100.0
    second = build_report(rows, max_false_alarm=0.05, provenance={})
    assert first["threshold"] == second["threshold"]
    assert second["evaluation"]["raw"]["score_orientation_warning"]
    assert second["status"] == "PILOT_NOT_PRODUCTION_VALIDATION"


def test_coverage_and_missing_class_never_hidden():
    rows = [
        row("c1", "bonafide", -1.0, "calibration"),
        row("c2", "spoof", 1.0, "calibration"),
        row("e1", "bonafide", None, error="SILENT_OR_TOO_QUIET"),
        row("e2", "spoof", 2.0),
    ]
    result = build_report(rows, max_false_alarm=0.05, provenance={})["evaluation"]["raw"]
    assert result["attempted"] == 2 and result["scored"] == 1 and result["coverage"] == 0.5
    assert result["coverage_by_class"]["bonafide"]["scored"] == 0
    assert "metrics_unavailable" in result and "accuracy" not in result


def test_matched_pair_comparison_requires_explicit_ids():
    rows = [
        row("r", "bonafide", -1.0, pair_id="pair1"),
        row("s", "spoof", 1.0, pair_id="pair1"),
        row("other", "spoof", 5.0),
    ]
    assert pair_report(rows)["matched_comparisons"] == 1
    assert pair_report(rows)["spoof_ranked_higher_fraction"] == 1
    assert pair_report([row("unpaired", "spoof", 4.0)])["matched_comparisons"] == 0


def test_strata_distinguish_matched_references_and_exclude_unknown_from_macro():
    rows = [
        row("r1", "bonafide", -1.0, dialect="North", pair_id="p1"),
        row("s1", "spoof", 1.0, dialect="North", pair_id="p1", generator="g1"),
        row("r2", "bonafide", -2.0, dialect="South", pair_id="p2"),
        row("s2", "spoof", 2.0, dialect="South", pair_id="p2", generator="g2"),
        row("u", "bonafide", -3.0),
    ]
    result = strata(rows, 0.0)
    assert result["macro_eer"]["dialect"]["groups"] == ["North", "South"]
    assert result["macro_eer"]["dialect"]["eer"] == 0
    assert result["generator"]["g1"]["matched_subset"]["attempted"] == 2
    assert result["generator"]["g1"]["all_reference_pool"]["attempted"] == 4


def test_matched_pairs_must_share_verified_origin_and_speaker(tmp_path):
    entries = [
        entry(pair_id="p"),
        entry(
            id="two", path="two.wav", sha256="b" * 64, pair_id="p", origin_id="another-recording"
        ),
    ]
    with pytest.raises(ValueError, match="Matched pair metadata"):
        load_manifest(write_manifest(tmp_path, entries))


@pytest.mark.parametrize("field", ["speaker_id", "origin_id", "pair_id"])
def test_group_split_leakage_rejected(tmp_path, field):
    first = replace(entry(), **{field: "shared"})
    second = entry(
        id="clip2",
        path="two.wav",
        sha256="b" * 64,
        split="evaluation",
        speaker_id="speaker2",
        origin_id="source2",
        **({"pair_id": "shared"} if field == "pair_id" else {}),
    )
    second = replace(second, **{field: "shared"})
    with pytest.raises(ValueError, match="Split leakage"):
        load_manifest(write_manifest(tmp_path, [first, second]))


@pytest.mark.parametrize(
    "field,value",
    [
        ("speaker_id", "unknown"),
        ("label", "scam"),
        ("sha256", "unverified"),
        ("code_switching", "probably"),
        ("similarity", "nan"),
    ],
)
def test_unverified_or_mislabeled_metadata_rejected(tmp_path, field, value):
    with pytest.raises(ValueError):
        load_manifest(write_manifest(tmp_path, [replace(entry(), **{field: value})]))


def test_official_test_must_not_tune_threshold(tmp_path):
    with pytest.raises(ValueError, match="Official test"):
        load_manifest(write_manifest(tmp_path, [entry(official_split="test")]))


def test_audio_hash_and_path_escape_checks(tmp_path):
    data = b"RIFF synthetic unit fixture, not speech"
    (tmp_path / "one.wav").write_bytes(data)
    sample = entry(sha256=hashlib.sha256(data).hexdigest())
    assert resolve_audio(tmp_path, sample).name == "one.wav"
    for bad in [replace(sample, path="../private.wav"), replace(sample, sha256="f" * 64)]:
        with pytest.raises(ValueError):
            resolve_audio(tmp_path, bad)


def test_audio_symlink_is_rejected(tmp_path):
    data = b"RIFF synthetic unit fixture, not speech"
    original = tmp_path / "one.wav"
    original.write_bytes(data)
    try:
        (tmp_path / "link.wav").symlink_to(original)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows account lacks permission to create symlinks")
        raise
    sample = entry(sha256=hashlib.sha256(data).hexdigest(), path="link.wav")
    with pytest.raises(ValueError):
        resolve_audio(tmp_path, sample)


def test_tail_duration_weighting_and_disagreement_do_not_imply_authenticity():
    segments = [
        Segment(0.0, 4.0375, 0.0, 2.0, "SPOOF_LIKE"),
        Segment(4.0375, 4.5, 2.0, 0.0, "BONAFIDE_LIKE"),
    ]
    summary = summarize(segments)
    assert summary.conflicting_segments and summary.padded_tail_seconds == 3.575
    assert summary.spoof_margin == pytest.approx((4.0375 * 2 - 0.4625 * 2) / 4.5)
    assert summarize([]) is None


def test_runtime_rejects_summary_not_matching_actual_segments():
    data = {
        "duration_seconds": 3.0,
        "status": "SCORED_UNVALIDATED",
        "segments": [
            {
                "start_seconds": 0.0,
                "end_seconds": 3.0,
                "spoof_logit": 2.0,
                "bonafide_logit": 0.0,
                "model_preference": "SPOOF_LIKE",
            }
        ],
        "acoustic_summary": {
            "aggregation": "duration_weighted_margin_v1",
            "spoof_margin": 99.0,
            "min_segment_margin": 2.0,
            "max_segment_margin": 2.0,
            "analyzed_seconds": 3.0,
            "padded_tail_seconds": 1.0375,
            "conflicting_segments": False,
        },
    }
    with pytest.raises(ValidationError, match="Summary"):
        VoiceReport.model_validate(data)


def test_access_probe_reports_gate_or_rate_limit_without_secret():
    for status, expected in [
        (401, "AUTH_REQUIRED"),
        (403, "ACCESS_NOT_GRANTED"),
        (429, "RATE_LIMITED"),
    ]:
        with httpx.Client(
            transport=httpx.MockTransport(lambda request, status=status: httpx.Response(status))
        ) as c:
            report, payload = snapshot(c)
        assert report["status"] == expected and payload is None


@pytest.mark.parametrize("response_sha", ["a" * 40, "b" * 40])
def test_snapshot_retrieves_only_the_requested_revision(response_sha):
    revision = "a" * 40
    requests = []

    def serve(request):
        requests.append(request)
        return httpx.Response(200, json={"sha": response_sha, "siblings": []})

    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        if response_sha == revision:
            report, _ = snapshot(client, revision=revision)
            assert report["revision"] == revision
        else:
            with pytest.raises(ValueError, match="differs from requested revision"):
                snapshot(client, revision=revision)

    (request,) = requests
    assert request.url.path == f"/api/datasets/hustep-lab/VSASV-Dataset/revision/{revision}"
    assert request.url.params["blobs"] == "true"


def test_missing_pinned_revision_does_not_fall_back_to_head():
    requests = []

    def serve(request):
        requests.append(request)
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        report, payload = snapshot(client, revision="a" * 40)

    assert report["status"] == "SOURCE_UNAVAILABLE"
    assert payload is None
    assert len(requests) == 1
    assert requests[0].url.path.endswith("/revision/" + "a" * 40)


def test_download_is_bounded_checked_and_does_not_leak_auth_on_redirect(tmp_path):
    data = b"synthetic fixture shard"
    digest = hashlib.sha256(data).hexdigest()
    metadata = {
        "revision": "a" * 40,
        "files": [{"path": "data/shard.parquet", "size": len(data), "lfs": {"sha256": digest}}],
    }

    def serve(request):
        if request.url.host == "huggingface.co":
            return httpx.Response(302, headers={"location": "https://cdn.example.test/shard"})
        assert "authorization" not in request.headers
        return httpx.Response(200, content=data)

    with httpx.Client(
        headers={"Authorization": "Bearer unit-test-placeholder"},
        transport=httpx.MockTransport(serve),
        follow_redirects=True,
    ) as client:
        report = download_file(client, metadata, "data/shard.parquet", tmp_path, 1024)
    assert report["status"] == "DOWNLOADED_NOT_EVALUATED" and report["source_hash_verified"]
    assert (tmp_path / "shard.parquet").read_bytes() == data
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200))) as client:
        with pytest.raises(ValueError, match="cap"):
            download_file(client, metadata, "data/shard.parquet", tmp_path / "small", 1)


@pytest.mark.parametrize("duplicate", [False, True])
def test_end_to_end_runner_with_controlled_scores_preserves_audit(tmp_path, monkeypatch, duplicate):
    from types import SimpleNamespace

    from app.modules.voice_scam import local
    from app.modules.voice_scam.benchmarking.evaluate import run

    # Pure fixtures with a controlled scorer: this test is not real audio accuracy evidence.
    entries = []
    for index, score in enumerate([-2.0, 2.0, -3.0, 3.0]):
        data = f"fixture-{index}".encode()
        (tmp_path / f"{index}.wav").write_bytes(data)
        entries.append(
            entry(
                id=f"clip{index}",
                path=f"{index}.wav",
                sha256=hashlib.sha256(data).hexdigest(),
                label="spoof" if score > 0 else "bonafide",
                split="calibration" if index < 2 else "evaluation",
                speaker_id=f"speaker{index}",
                origin_id=f"recording{index}",
            )
        )

    class Samples:
        def __init__(self, path):
            self.id = int(path.stem)

        def astype(self, _):
            return self

        def tobytes(self):
            return b"duplicate" if duplicate else str(self.id).encode()

    class Model:
        def __init__(self, _):
            pass

        def assess_samples(self, samples):
            score = [-2.0, 2.0, -3.0, 3.0][samples.id]
            return SimpleNamespace(
                error_code=None, acoustic_summary=SimpleNamespace(spoof_margin=score)
            )

    monkeypatch.setattr(local, "LocalAasist", Model)
    monkeypatch.setattr(local, "decode_audio", Samples)
    manifest = write_manifest(tmp_path, entries)
    output = tmp_path / "results"
    report = run(manifest, tmp_path, output, 0.05, False)
    assert all((output / name).is_file() for name in ("scores.json", "report.json", "report.md"))
    if duplicate:
        assert report["status"] == "INTEGRITY_FAILED" and report["evaluation"] == {}
    else:
        assert report["status"] == "PILOT_NOT_PRODUCTION_VALIDATION"
        assert report["evaluation"]["raw"]["roc_auc"] == 1
    with pytest.raises(ValueError, match="fresh output"):
        run(manifest, tmp_path, output, 0.05, False)
