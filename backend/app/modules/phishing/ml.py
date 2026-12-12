"""Local CPU classifiers loaded as bounded JSON, without executable artifacts."""

import hashlib
import json
import math
import os
import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from .features import FEATURE_NAMES, FEATURE_VERSION, extract_features
from .rules import URLValidationError

MAX_MODEL_BYTES = 16_777_216
MODEL_FORMAT = "shipcode-url-logistic-v1"
FOREST_FORMAT = "shipcode-url-forest-v1"
MAX_FOREST_TREES = 128
MAX_FOREST_NODES = 262_144


def artifact_id(payload: dict[str, Any]) -> str:
    content = {key: value for key, value in payload.items() if key != "model_id"}
    encoded = json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False)
    prefix = "url-forest-" if payload.get("format") == FOREST_FORMAT else "url-logistic-"
    return prefix + hashlib.sha256(encoded.encode()).hexdigest()[:16]


def _number(value: Any, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Invalid model number")
    number = float(value)
    if not math.isfinite(number) or abs(number) > 1_000_000 or (positive and number <= 0):
        raise ValueError("Invalid model number")
    return number


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate model key")
        result[key] = value
    return result


@dataclass(frozen=True)
class LocalModel:
    means: tuple[float, ...]
    scales: tuple[float, ...]
    coefficients: tuple[float, ...]
    intercept: float
    threshold: float
    model_id: str


@dataclass(frozen=True)
class TreeNode:
    feature: int
    threshold: float
    left: int
    right: int
    probability: float


@dataclass(frozen=True)
class ForestModel:
    trees: tuple[tuple[TreeNode, ...], ...]
    threshold: float
    model_id: str


def _integer(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Invalid tree integer")
    return int(value)


def _forest(data: dict[str, Any], threshold: float) -> ForestModel:
    source = data["trees"]
    if not isinstance(source, list) or not 1 <= len(source) <= MAX_FOREST_TREES:
        raise ValueError("Invalid forest size")
    trees: list[tuple[TreeNode, ...]] = []
    total_nodes = 0
    for tree in source:
        if not isinstance(tree, list) or not 1 <= len(tree) <= 16_383:
            raise ValueError("Invalid tree size")
        total_nodes += len(tree)
        if total_nodes > MAX_FOREST_NODES:
            raise ValueError("Too many forest nodes")
        parents = [0] * len(tree)
        depths = [0] * len(tree)
        nodes: list[TreeNode] = []
        for index, row in enumerate(tree):
            if not isinstance(row, list) or len(row) != 5:
                raise ValueError("Invalid tree node")
            feature, split, left, right, probability = row
            feature, left, right = _integer(feature), _integer(left), _integer(right)
            split, probability = _number(split), _number(probability)
            if not 0 <= probability <= 1:
                raise ValueError("Invalid class probability")
            if feature == -2:
                if left != -1 or right != -1:
                    raise ValueError("Invalid leaf")
            else:
                if not 0 <= feature < len(FEATURE_NAMES) or left == right:
                    raise ValueError("Invalid branch feature")
                for child in (left, right):
                    if not index < child < len(tree):
                        raise ValueError("Tree edges must point forward")
                    parents[child] += 1
                    depths[child] = depths[index] + 1
                    if depths[child] > 32:
                        raise ValueError("Tree too deep")
            nodes.append(TreeNode(feature, split, left, right, probability))
        if parents[0] != 0 or any(count != 1 for count in parents[1:]):
            raise ValueError("Tree contains shared or unreachable nodes")
        trees.append(tuple(nodes))
    return ForestModel(tuple(trees), threshold, data["model_id"])


@lru_cache(maxsize=2)
def _load_model(path: str, modified_ns: int, size: int) -> LocalModel | ForestModel:
    del modified_ns  # Included in cache identity, so an atomic replacement reloads.
    if size > MAX_MODEL_BYTES:
        raise ValueError("Model too large")
    with Path(path).open("rb") as stream:
        content = stream.read(MAX_MODEL_BYTES + 1)
    if len(content) > MAX_MODEL_BYTES:
        raise ValueError("Model too large")
    data = json.loads(content, object_pairs_hook=_unique_object)
    common = {
        "format",
        "feature_version",
        "feature_names",
        "threshold",
        "model_id",
        "metadata",
    }
    if not isinstance(data, dict):
        raise ValueError("Invalid model schema")
    model_format = data.get("format")
    expected = common | (
        {"trees"}
        if model_format == FOREST_FORMAT
        else {"means", "scales", "coefficients", "intercept"}
    )
    if set(data) != expected:
        raise ValueError("Invalid model schema")
    if (
        model_format not in {MODEL_FORMAT, FOREST_FORMAT}
        or data["feature_version"] != FEATURE_VERSION
    ):
        raise ValueError("Incompatible model")
    if data["feature_names"] != list(FEATURE_NAMES) or not isinstance(data["metadata"], dict):
        raise ValueError("Invalid feature schema")
    threshold = _number(data["threshold"])
    if not 0 < threshold < 1 or data["model_id"] != artifact_id(data):
        raise ValueError("Invalid model threshold or checksum")
    if model_format == FOREST_FORMAT:
        return _forest(data, threshold)
    vectors: list[tuple[float, ...]] = []
    for name in ("means", "scales", "coefficients"):
        values = data[name]
        if not isinstance(values, list) or len(values) != len(FEATURE_NAMES):
            raise ValueError("Invalid model dimension")
        vectors.append(tuple(_number(value, positive=name == "scales") for value in values))
    return LocalModel(
        vectors[0], vectors[1], vectors[2], _number(data["intercept"]), threshold, data["model_id"]
    )


def default_model_path() -> Path:
    root = Path(__file__).resolve().parents[4]
    configured = os.environ.get("PHISHING_MODEL_PATH")
    if configured:
        path = Path(configured)
        return path if path.is_absolute() else root / path
    return root / "docs-nghia/models/url-random-forest.json"


def _predict_forest(model: ForestModel, features: tuple[float, ...]) -> dict[str, object]:
    # sklearn decision trees compare float32 input, even when trained from float64.
    values = struct.unpack(f"{len(features)}f", struct.pack(f"{len(features)}f", *features))
    contributions = [0.0] * len(FEATURE_NAMES)
    probabilities: list[float] = []
    for tree in model.trees:
        node = tree[0]
        while node.feature != -2:
            child = tree[node.left if values[node.feature] <= node.threshold else node.right]
            contributions[node.feature] += (child.probability - node.probability) / len(model.trees)
            node = child
        probabilities.append(node.probability)
    top = sorted(
        zip(FEATURE_NAMES, contributions, strict=True), key=lambda pair: abs(pair[1]), reverse=True
    )[:5]
    probability = sum(probabilities) / len(probabilities)
    return {
        "probability_phishing": probability,
        "predicted_phishing": probability >= model.threshold,
        "explanation_method": "forest_path_probability_delta",
        "baseline_probability": sum(tree[0].probability for tree in model.trees) / len(model.trees),
        "top_features": [
            {"feature": name, "probability_contribution": value} for name, value in top
        ],
    }


def predict_url(raw: str, model_path: Path | None = None) -> dict[str, object]:
    """Estimate phishing probability; this is not a calibrated final risk score.

    Invalid input and unavailable model are explicit, never silently safe. The
    returned feature contributions explain local model terms, not website facts.
    """
    result: dict[str, object] = {
        "status": "unavailable",
        "probability_phishing": None,
        "threshold": None,
        "predicted_phishing": None,
        "model_id": None,
    }
    try:
        features = extract_features(raw)
    except URLValidationError:
        return {**result, "status": "invalid"}
    try:
        path = (model_path or default_model_path()).resolve()
        info = path.stat()
        model = _load_model(str(path), info.st_mtime_ns, info.st_size)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return result
    if isinstance(model, ForestModel):
        return {
            "status": "ok",
            "threshold": model.threshold,
            "model_id": model.model_id,
            "probability_calibrated": False,
            **_predict_forest(model, features),
        }
    contributions = tuple(
        ((value - mean) / scale) * coefficient
        for value, mean, scale, coefficient in zip(
            features, model.means, model.scales, model.coefficients, strict=True
        )
    )
    logit = model.intercept + sum(contributions)
    if not math.isfinite(logit):
        return result
    probability = (
        1 / (1 + math.exp(-logit)) if logit >= 0 else math.exp(logit) / (1 + math.exp(logit))
    )
    top = sorted(
        zip(FEATURE_NAMES, contributions, strict=True), key=lambda pair: abs(pair[1]), reverse=True
    )[:5]
    return {
        "status": "ok",
        "probability_phishing": probability,
        "threshold": model.threshold,
        "predicted_phishing": probability >= model.threshold,
        "model_id": model.model_id,
        "probability_calibrated": False,
        "top_features": [{"feature": name, "log_odds_contribution": value} for name, value in top],
    }
