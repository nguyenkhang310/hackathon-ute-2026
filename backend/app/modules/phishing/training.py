"""Offline canonical-host training/evaluation CLI, never part of a request."""

import argparse
import csv
import hashlib
import json
import platform
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from .features import FEATURE_NAMES, FEATURE_VERSION, extract_features, normalize_and_group
from .ml import FOREST_FORMAT, MODEL_FORMAT, artifact_id, predict_url
from .rules import URLValidationError, analyze_url

SOURCE_URL = "https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset"


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1_048_576), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def partition(group: str, seed: int) -> str:
    """Label-independent deterministic 70/15/15 registrable-domain allocation."""
    number = int(_fingerprint(f"{seed}:{group}")[:16], 16) / 2**64
    return "train" if number < 0.7 else "validation" if number < 0.85 else "test"


def rule_positive(signals: list[dict[str, Any]]) -> bool:
    return (
        any(s["severity"] in {"medium", "high", "critical"} for s in signals)
        or sum(s["severity"] == "low" for s in signals) >= 2
    )


def _write_json(path: Path, content: Any, *, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(
            content,
            indent=None if compact else 2,
            separators=(",", ":") if compact else None,
            allow_nan=False,
        ),
        encoding="utf-8",
    )
    temporary.replace(path)


def load_dataset(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read URL and label only; exclude conflicting normalized identities entirely."""
    seen: dict[str, dict[str, Any]] = {}
    conflicts: set[str] = set()
    counts: Counter[str] = Counter()
    labels: Counter[str] = Counter()
    csv.field_size_limit(2_000_000)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not {"URL", "label"} <= set(reader.fieldnames):
            raise ValueError("Expected PhiUSIIL URL and label columns")
        for row in reader:
            counts["input_rows"] += 1
            label = row["label"]
            if label not in {"0", "1"}:
                raise ValueError("Unexpected PhiUSIIL label")
            labels[label] += 1
            raw = row["URL"]
            try:
                identity, group = normalize_and_group(raw)
                features = extract_features(raw)
            except URLValidationError:
                counts["invalid_url_rows"] += 1
                counts[f"invalid_label_{label}"] += 1
                continue
            target = 1 - int(label)  # Official UCI current card: 1 legitimate, 0 phishing.
            if identity in seen:
                counts["duplicate_rows"] += 1
                if seen[identity]["target"] != target:
                    conflicts.add(identity)
            else:
                seen[identity] = {
                    "url": raw,
                    "identity_hash": _fingerprint(identity),
                    "group": group,
                    "features": features,
                    "target": target,
                }
    for identity in conflicts:
        del seen[identity]
    records = list(seen.values())
    records.sort(key=lambda record: record["identity_hash"])
    return records, {
        **dict(counts),
        "original_label_counts": dict(labels),
        "conflicting_normalized_urls_removed": len(conflicts),
        "retained_urls": len(records),
    }


def train_and_evaluate(
    dataset: Path,
    model_path: Path,
    output: Path,
    seed: int = 20261212,
    algorithm: str = "logistic",
) -> dict[str, Any]:
    """Train on train only; select threshold on validation; report exploratory test.

    This project has reused the same test split after earlier audits. It is not
    an untouched lockbox or independent-source pretrained-model comparison.
    """
    import numpy as np
    import sklearn  # type: ignore[import-untyped]
    from sklearn.ensemble import RandomForestClassifier  # type: ignore[import-untyped]
    from sklearn.linear_model import LogisticRegression  # type: ignore[import-untyped]
    from sklearn.metrics import (  # type: ignore[import-untyped]
        confusion_matrix,
        precision_recall_fscore_support,
    )
    from sklearn.preprocessing import StandardScaler  # type: ignore[import-untyped]

    started = time.perf_counter()
    records, counts = load_dataset(dataset)
    x = np.asarray([record["features"] for record in records], dtype=np.float64)
    y = np.asarray([record["target"] for record in records], dtype=np.int64)
    split = [partition(record["group"], seed) for record in records]
    indices = {
        name: np.flatnonzero(np.asarray(split) == name) for name in ("train", "validation", "test")
    }
    for index in indices.values():
        if set(y[index]) != {0, 1}:
            raise ValueError("A split is empty or lacks a target class")
    domains = {name: {records[i]["group"] for i in index} for name, index in indices.items()}
    assert not (domains["train"] & domains["test"])
    assert not (domains["train"] & domains["validation"])
    assert not (domains["validation"] & domains["test"])
    if algorithm == "logistic":
        scaler = StandardScaler().fit(x[indices["train"]])
        inference_x = scaler.transform(x)
        model = LogisticRegression(C=1.0, max_iter=1000, random_state=seed)
        algorithm_description = "sklearn LogisticRegression C=1; StandardScaler train-only"
    elif algorithm == "random-forest":
        inference_x = x
        model = RandomForestClassifier(
            n_estimators=64,
            max_depth=12,
            min_samples_leaf=5,
            max_features=1.0,
            n_jobs=2,
            random_state=seed,
        )
        algorithm_description = (
            "sklearn RandomForestClassifier 64 trees; depth<=12; "
            "leaf>=5; all features; CPU 2 threads"
        )
    else:
        raise ValueError("Unsupported algorithm")
    training_start = time.perf_counter()
    model.fit(inference_x[indices["train"]], y[indices["train"]])
    training_seconds = time.perf_counter() - training_start

    def metrics(truth: Any, predicted: Any) -> dict[str, Any]:
        precision, recall, f1, _ = precision_recall_fscore_support(
            truth, predicted, average="binary", zero_division=0
        )
        return {
            "precision": float(precision),
            "recall": float(recall),
            "f1": float(f1),
            "confusion_matrix_tn_fp_fn_tp": confusion_matrix(
                truth, predicted, labels=[0, 1]
            ).tolist(),
        }

    validation_y = y[indices["validation"]]
    validation_probability = model.predict_proba(inference_x[indices["validation"]])[:, 1]
    threshold_results = [
        (float(threshold), metrics(validation_y, validation_probability >= threshold))
        for threshold in np.linspace(0.05, 0.95, 181)
    ]
    threshold, validation_metrics = max(
        threshold_results,
        key=lambda entry: (entry[1]["f1"], entry[1]["precision"], entry[0]),
    )
    dataset_sha = _sha(dataset)
    split_summary = {
        name: {
            "urls": len(index),
            "domains": len(domains[name]),
            "phishing": int(y[index].sum()),
            "legitimate": int(len(index) - y[index].sum()),
            "identity_hashes_sha256": _fingerprint(
                "\n".join(records[i]["identity_hash"] for i in index)
            ),
        }
        for name, index in indices.items()
    }
    parameters: dict[str, Any]
    if algorithm == "logistic":
        parameters = {
            "means": scaler.mean_.tolist(),
            "scales": scaler.scale_.tolist(),
            "coefficients": model.coef_[0].tolist(),
            "intercept": float(model.intercept_[0]),
        }
    else:
        trees = []
        for estimator in model.estimators_:
            tree = estimator.tree_
            nodes = []
            for node_index in range(tree.node_count):
                values = tree.value[node_index, 0]
                nodes.append(
                    [
                        int(tree.feature[node_index]),
                        float(tree.threshold[node_index]),
                        int(tree.children_left[node_index]),
                        int(tree.children_right[node_index]),
                        float(values[1] / values.sum()),
                    ]
                )
            trees.append(nodes)
        parameters = {"trees": trees}
    payload = {
        "format": MODEL_FORMAT if algorithm == "logistic" else FOREST_FORMAT,
        "feature_version": FEATURE_VERSION,
        "feature_names": list(FEATURE_NAMES),
        **parameters,
        "threshold": threshold,
        "metadata": {
            "algorithm": algorithm_description,
            "sklearn_version": sklearn.__version__,
            "source": SOURCE_URL,
            "dataset_license": "CC BY 4.0",
            "dataset_creators": "Arvind Prasad, Shalini Chandra",
            "dataset_sha256": dataset_sha,
            "source_label_to_phishing": {"0": 1, "1": 0},
            "seed": seed,
            "split_method": "SHA256 seed:registrable-domain 70/15/15 offline PSL",
            "split_summary": split_summary,
            "threshold_policy": "maximum validation F1",
            "calibrated": False,
            "training_features": "Canonical hostname only; no scheme/path/query/leading www",
            "revision_reason": (
                "Host-only features remove v1 acquisition bias; RF chosen on validation"
            ),
            "source_code_sha256": {
                name: _sha(Path(__file__).with_name(name))
                for name in ("features.py", "rules.py", "training.py")
            },
        },
    }
    payload["model_id"] = artifact_id(payload)
    _write_json(model_path, payload, compact=True)

    test_index = indices["test"]
    truth = y[test_index]
    probability = model.predict_proba(inference_x[test_index])[:, 1]
    ml_predicted = probability >= threshold
    rule_predicted = np.asarray(
        [rule_positive(analyze_url(records[i]["url"])["signals"]) for i in test_index]
    )
    hybrid_predicted = ml_predicted | rule_predicted
    # Compare the actual stdlib JSON runtime with sklearn on fixed held-out rows.
    parity_errors: list[float] = []
    for j, i in enumerate(test_index[:1000]):
        actual = predict_url(records[i]["url"], model_path)
        if actual["status"] != "ok":
            raise ValueError("Exported model unavailable")
        actual_probability = actual["probability_phishing"]
        if not isinstance(actual_probability, float):
            raise ValueError("Exported model returned a non-numeric probability")
        parity_errors.append(abs(actual_probability - probability[j]))
    parity_error = max(parity_errors, default=0)
    if parity_error > 1e-12:
        raise ValueError("Exported model disagrees with sklearn")

    benchmark_rows = test_index[:1000]
    latency: dict[str, Any] = {}
    for method in ("rule", "ml", "hybrid"):
        elapsed: list[float] = []
        for i in benchmark_rows:
            raw = records[i]["url"]
            tick = time.perf_counter_ns()
            if method in {"rule", "hybrid"}:
                rule_positive(analyze_url(raw)["signals"])
            if method in {"ml", "hybrid"}:
                predict_url(raw, model_path)
            elapsed.append((time.perf_counter_ns() - tick) / 1_000_000)
        latency[method] = {
            "samples": len(elapsed),
            "p50_ms": float(np.percentile(elapsed, 50)),
            "p95_ms": float(np.percentile(elapsed, 95)),
            "mean_ms": float(np.mean(elapsed)),
            "scope": "warm local CPU; includes validation and features, excludes network/API/UI",
        }
    report = {
        "status": "measured",
        "model_id": payload["model_id"],
        "algorithm": algorithm_description,
        "model_artifact_bytes": model_path.stat().st_size,
        "dataset_sha256": dataset_sha,
        "source": SOURCE_URL,
        "license": "CC BY 4.0",
        "source_label_mapping": {"0": "phishing", "1": "legitimate"},
        "counts": counts,
        "split": split_summary,
        "domain_overlap_count": 0,
        "all_test_domains_unseen_in_train_and_validation": True,
        "threshold": threshold,
        "validation_ml": validation_metrics,
        "test": {
            "rule": {**metrics(truth, rule_predicted), "latency": latency["rule"]},
            "ml": {**metrics(truth, ml_predicted), "latency": latency["ml"]},
            "hybrid": {**metrics(truth, hybrid_predicted), "latency": latency["hybrid"]},
        },
        "rule_policy": "any medium/high/critical OR at least two low signals",
        "hybrid_policy": "ML positive OR rule positive; no threat feed or Gemini",
        "runtime_sklearn_max_probability_error": parity_error,
        "training_seconds": training_seconds,
        "total_seconds": time.perf_counter() - started,
        "environment": {
            "python": sys.version.split()[0],
            "sklearn": sklearn.__version__,
            "platform": platform.platform(),
        },
        "limitations": [
            "v2 revised after v1 dataset audit; same test split reused, not an untouched lockbox.",
            "Single 2024 dataset; domain-disjoint split is not a temporal or live benchmark.",
            "Host-only model; cannot identify a malicious path on an otherwise benign domain.",
            "Probability is not calibrated; dataset construction may encode source/time biases.",
            "Invalid URLs excluded and separately counted; they are not counted as benign.",
            "LegitPhish excluded because exact provenance, license and labels were not verified.",
            "Pretrained URLBERT not downloaded/evaluated; no A/B quality claim.",
            "Hybrid OR can increase false positives; TI does not supply benchmark ground truth.",
        ],
    }
    _write_json(output / "benchmark.json", report)
    _write_json(
        output / "split-manifest.json",
        {
            "dataset_sha256": dataset_sha,
            "seed": seed,
            "method": "SHA256 seed:registrable-domain 70/15/15; private domains included",
            "members": {
                name: [
                    {
                        "url_sha256": records[i]["identity_hash"],
                        "domain_sha256": _fingerprint(records[i]["group"]),
                    }
                    for i in index
                ]
                for name, index in indices.items()
            },
        },
    )
    # Private fixture material: never visit these URLs or use them as a threat feed.
    qr_samples: list[dict[str, Any]] = []
    for target, label in ((0, "legitimate"), (1, "phishing")):
        eligible = [
            i
            for i in test_index
            if y[i] == target
            and len(records[i]["url"]) < 180
            and "?" not in records[i]["url"]
            and "@" not in records[i]["url"]
        ]
        for i in eligible[:3]:
            qr_samples.append(
                {
                    "url": records[i]["url"],
                    "dataset_label": label,
                    "split": "test",
                    "url_sha256": records[i]["identity_hash"],
                    "source": SOURCE_URL,
                    "warning": "Offline QR fixture only. Do not navigate to the URL.",
                }
            )
    _write_json(output / "qr_samples.json", qr_samples)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261212)
    parser.add_argument("--algorithm", choices=("logistic", "random-forest"), default="logistic")
    args = parser.parse_args()
    report = train_and_evaluate(
        args.dataset, args.model.resolve(), args.output, args.seed, args.algorithm
    )
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "model_id",
                    "counts",
                    "split",
                    "threshold",
                    "test",
                    "training_seconds",
                    "total_seconds",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
