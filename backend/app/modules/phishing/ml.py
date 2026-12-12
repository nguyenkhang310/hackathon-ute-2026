"""Small local logistic model loaded as validated JSON, without executable artifacts."""

import hashlib
import json
import math
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from .features import FEATURE_NAMES, FEATURE_VERSION, extract_features
from .rules import URLValidationError

MAX_MODEL_BYTES = 131_072
MODEL_FORMAT = "shipcode-url-logistic-v1"


def artifact_id(payload: dict[str, Any]) -> str:
    content = {key: value for key, value in payload.items() if key != "model_id"}
    encoded = json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return "url-logistic-" + hashlib.sha256(encoded.encode()).hexdigest()[:16]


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


@lru_cache(maxsize=4)
def _load_model(path: str, modified_ns: int, size: int) -> LocalModel:
    del modified_ns  # Included in cache identity, so an atomic replacement reloads.
    if size > MAX_MODEL_BYTES:
        raise ValueError("Model too large")
    with Path(path).open("rb") as stream:
        content = stream.read(MAX_MODEL_BYTES + 1)
    if len(content) > MAX_MODEL_BYTES:
        raise ValueError("Model too large")
    data = json.loads(content, object_pairs_hook=_unique_object)
    expected = {
        "format",
        "feature_version",
        "feature_names",
        "means",
        "scales",
        "coefficients",
        "intercept",
        "threshold",
        "model_id",
        "metadata",
    }
    if not isinstance(data, dict) or set(data) != expected:
        raise ValueError("Invalid model schema")
    if data["format"] != MODEL_FORMAT or data["feature_version"] != FEATURE_VERSION:
        raise ValueError("Incompatible model")
    if data["feature_names"] != list(FEATURE_NAMES) or not isinstance(data["metadata"], dict):
        raise ValueError("Invalid feature schema")
    vectors: list[tuple[float, ...]] = []
    for name in ("means", "scales", "coefficients"):
        values = data[name]
        if not isinstance(values, list) or len(values) != len(FEATURE_NAMES):
            raise ValueError("Invalid model dimension")
        vectors.append(tuple(_number(value, positive=name == "scales") for value in values))
    threshold = _number(data["threshold"])
    if not 0 < threshold < 1 or data["model_id"] != artifact_id(data):
        raise ValueError("Invalid model threshold or checksum")
    return LocalModel(
        vectors[0], vectors[1], vectors[2], _number(data["intercept"]), threshold, data["model_id"]
    )


def default_model_path() -> Path:
    root = Path(__file__).resolve().parents[4]
    configured = os.environ.get("PHISHING_MODEL_PATH")
    if configured:
        path = Path(configured)
        return path if path.is_absolute() else root / path
    return root / "docs-nghia/models/url-logistic.json"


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
