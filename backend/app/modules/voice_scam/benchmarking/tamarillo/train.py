"""Head-only training on cached frozen-encoder features, with early stopping and resume.

Inputs are pooled per-layer features: train [N, V, 25, 1024] (V augmented views per clip) and
validation [M, 25, 1024] (clip-level, unaugmented). Labels use the shared convention
1 = spoof, 0 = bonafide; the model's class index is 0 = fake, 1 = real.
Validation EER/AUC come from the shared metrics module; calibration and evaluation are never
seen here.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..metrics import ranking_metrics
from .adapter import FAKE_INDEX, HEAD_KEYS, REAL_INDEX, build_head, margin


@dataclass(frozen=True)
class HeadConfig:
    epochs: int = 2
    batch_size: int = 32
    accumulation: int = 2
    learning_rate: float = 3e-4
    weight_decay: float = 0.01
    evaluations_per_epoch: int = 4
    patience: int = 4
    seed: int = 2026


def class_targets(labels: Any) -> Any:
    """Shared label (1 spoof) -> model class index (0 fake, 1 real)."""
    return (1 - labels) * REAL_INDEX + labels * FAKE_INDEX


def validation_metrics(head: Any, features: Any, labels: list[int]) -> dict[str, Any]:
    import torch  # type: ignore[import-not-found]

    head.eval()
    scores: list[float] = []
    with torch.no_grad():
        for start in range(0, len(features), 256):
            batch = features[start : start + 256].to(next(head.parameters()).device)
            scores.extend(margin(head(batch)).float().cpu().tolist())
    if not all(math.isfinite(score) for score in scores):
        raise ValueError("Non-finite validation score")
    result = ranking_metrics(labels, scores)
    return {"eer": result["eer"], "roc_auc": result["roc_auc"]}


def train_head(
    initial_state: dict[str, Any],
    train_features: Any,
    train_labels: Any,
    validation_features: Any,
    validation_labels: list[int],
    config: HeadConfig,
    checkpoint_dir: Path,
    device: Any,
) -> dict[str, Any]:
    """Return the best head state by validation EER (pretrained head included as step 0)."""
    import torch

    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    head = build_head().to(device)
    head.load_state_dict(initial_state, strict=True)
    optimizer = torch.optim.AdamW(
        head.parameters(), lr=config.learning_rate, weight_decay=config.weight_decay
    )
    counts = torch.bincount(class_targets(train_labels), minlength=2).float()
    if (counts == 0).any():
        raise ValueError("Training needs both classes")
    objective = torch.nn.CrossEntropyLoss(weight=(counts.sum() / (2 * counts)).to(device))
    generator = torch.Generator().manual_seed(config.seed)
    clips, views = train_features.shape[:2]
    steps_per_epoch = math.ceil(clips / (config.batch_size * config.accumulation))
    evaluate_every = max(1, steps_per_epoch // config.evaluations_per_epoch)
    state: dict[str, Any] = {"step": 0, "epoch": 0, "history": [], "best": None, "stale": 0}
    last = checkpoint_dir / "last.pt"
    if last.exists():
        saved = torch.load(last, map_location="cpu", weights_only=False)
        if saved["config"] != asdict(config):
            raise ValueError("Checkpoint config differs; use a new run directory")
        head.load_state_dict(saved["head"], strict=True)
        optimizer.load_state_dict(saved["optimizer"])
        generator.set_state(saved["generator"])
        state = saved["state"]
    if state["best"] is None:
        metrics = validation_metrics(head, validation_features, validation_labels)
        state["history"].append({"step": 0, "epoch": 0.0, "loss": None, **metrics})
        state["best"] = {"step": 0, **metrics, "head": _cpu(head)}

    def save() -> None:
        temporary = checkpoint_dir / "last.pt.tmp"
        torch.save(
            {
                "config": asdict(config),
                "head": _cpu(head),
                "optimizer": optimizer.state_dict(),
                "generator": generator.get_state(),
                "state": state,
            },
            temporary,
        )
        temporary.replace(last)

    stop = bool(state.get("stopped"))
    while state["epoch"] < config.epochs and not stop:
        if state.get("order_epoch") == state["epoch"]:  # resume inside an epoch: same order
            order, picks = state["order"], state["picks"]
        else:
            order = torch.randperm(clips, generator=generator)
            picks = torch.randint(views, (clips,), generator=generator)
            state.update(order=order, picks=picks, order_epoch=state["epoch"])
        start_step = state["step"] - state["epoch"] * steps_per_epoch
        for step in range(start_step, steps_per_epoch):
            head.train()
            optimizer.zero_grad(set_to_none=True)
            running = 0.0
            for micro in range(config.accumulation):
                first = (step * config.accumulation + micro) * config.batch_size
                index = order[first : first + config.batch_size]
                if not len(index):
                    continue
                batch = train_features[index, picks[index]].to(device).float()
                target = class_targets(train_labels[index]).to(device)
                loss = objective(head(batch), target) / config.accumulation
                loss.backward()
                running += loss.item()
            grads = [p.grad for p in head.parameters() if p.grad is not None]
            if not math.isfinite(running) or not all(torch.isfinite(g).all() for g in grads):
                raise ValueError("Non-finite loss or gradient")
            optimizer.step()
            state["step"] += 1
            if state["step"] % evaluate_every == 0 or step == steps_per_epoch - 1:
                metrics = validation_metrics(head, validation_features, validation_labels)
                epoch = state["step"] / steps_per_epoch
                state["history"].append(
                    {"step": state["step"], "epoch": round(epoch, 3), "loss": running, **metrics}
                )
                best = state["best"]
                if (metrics["eer"], -metrics["roc_auc"]) < (best["eer"], -best["roc_auc"]):
                    state["best"] = {"step": state["step"], **metrics, "head": _cpu(head)}
                    state["stale"] = 0
                else:
                    state["stale"] += 1
                save()
                if state["stale"] >= config.patience:
                    stop = state["stopped"] = True
                    save()
                    break
        else:
            state["epoch"] += 1
            save()
    (checkpoint_dir / "history.json").write_text(
        json.dumps({"config": asdict(config), "history": state["history"]}, indent=2),
        encoding="utf-8",
    )
    best = state["best"]
    return {
        "head": best["head"],
        "best_step": best["step"],
        "best_validation": {"eer": best["eer"], "roc_auc": best["roc_auc"]},
        "pretrained_validation": {k: state["history"][0][k] for k in ("eer", "roc_auc")},
        "steps": state["step"],
        "early_stopped": stop,
        "history": state["history"],
    }


def _cpu(head: Any) -> dict[str, Any]:
    state = head.state_dict()
    return {key: state[key].detach().cpu().clone() for key in HEAD_KEYS}
