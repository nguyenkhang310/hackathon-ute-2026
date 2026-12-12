"""Binary detection metrics. Higher score MUST mean spoof; never flip using test labels."""

import math
from collections import defaultdict
from collections.abc import Sequence
from typing import Any


def validate(labels: Sequence[int], scores: Sequence[float]) -> None:
    if len(labels) != len(scores) or not labels or set(labels) != {0, 1}:
        raise ValueError("Metrics require both bonafide=0 and spoof=1")
    if any(type(v) is not int or v not in {0, 1} for v in labels):
        raise ValueError("Invalid labels")
    if any(not math.isfinite(s) or abs(s) > 1_000_000 for s in scores):
        raise ValueError("Invalid scores")


def roc(labels: Sequence[int], scores: Sequence[float]) -> list[tuple[float, float, float]]:
    """(threshold, false-positive rate, false-negative rate), tied scores handled together."""
    validate(labels, scores)
    grouped: dict[float, list[int]] = defaultdict(list)
    for label, score in zip(labels, scores, strict=True):
        grouped[score].append(label)
    positives, negatives = sum(labels), len(labels) - sum(labels)
    points = [(math.nextafter(max(scores), math.inf), 0.0, 1.0)]
    tp = fp = 0
    for threshold in sorted(grouped, reverse=True):
        tp += sum(grouped[threshold])
        fp += len(grouped[threshold]) - sum(grouped[threshold])
        points.append((threshold, fp / negatives, 1 - tp / positives))
    return points


def operating_metrics(
    labels: Sequence[int], scores: Sequence[float], threshold: float
) -> dict[str, Any]:
    validate(labels, scores)
    if not math.isfinite(threshold):
        raise ValueError("Threshold must be finite")
    tp = sum(y == 1 and score >= threshold for y, score in zip(labels, scores, strict=True))
    fp = sum(y == 0 and score >= threshold for y, score in zip(labels, scores, strict=True))
    fn, tn = sum(labels) - tp, len(labels) - sum(labels) - fp
    false_negative_rate = fn / (fn + tp)
    return {
        "n": len(labels),
        "bonafide": tn + fp,
        "spoof": tp + fn,
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "false_alarm_rate": fp / (fp + tn),
        "miss_rate": false_negative_rate,
        "false_negative_rate": false_negative_rate,
        "accuracy": (tp + tn) / len(labels),
        "balanced_accuracy": 0.5 * (tp / (tp + fn) + tn / (tn + fp)),
    }


def ranking_metrics(labels: Sequence[int], scores: Sequence[float]) -> dict[str, Any]:
    points = roc(labels, scores)
    auc = 0.0
    eer = None
    for (_, fpr0, fnr0), (_, fpr1, fnr1) in zip(points, points[1:], strict=False):
        auc += (fpr1 - fpr0) * ((1 - fnr0) + (1 - fnr1)) / 2
        d0, d1 = fpr0 - fnr0, fpr1 - fnr1
        if eer is None and d0 <= 0 <= d1:
            fraction = -d0 / (d1 - d0) if d1 != d0 else 0.0
            eer = fpr0 + fraction * (fpr1 - fpr0)
    return {
        "roc_auc": auc,
        "eer": eer,
        "eer_method": "linear ROC interpolation including ties; diagnostic, not deployed threshold",
        "score_orientation_warning": auc < 0.5,
    }


def calibrate(labels: Sequence[int], scores: Sequence[float], max_false_alarm: float) -> float:
    if not 0 <= max_false_alarm < 1:
        raise ValueError("Invalid false-alarm target")
    candidates = [point for point in roc(labels, scores) if point[1] <= max_false_alarm]
    threshold, _, _ = min(candidates, key=lambda p: (p[2], p[1], -p[0]))
    return threshold
