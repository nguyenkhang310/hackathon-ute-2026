"""Head-only training on cached frozen-encoder features, with early stopping and resume.

Inputs are pooled per-layer features: train [N, V, 25, 1024] (V augmented views per clip) and
validation [M, 25, 1024] (clip-level, unaugmented). Labels use the shared convention
1 = spoof, 0 = bonafide; the model's class index is 0 = fake, 1 = real.
Validation EER/AUC come from the shared metrics module; calibration and evaluation are never
seen here.

Loss: class-weighted cross-entropy summed over every sample of an optimizer step and divided by
that step's sample count, so gradient accumulation and a short last micro-batch weigh each
sample equally. Logged loss is accumulated as a detached tensor and read once per evaluation.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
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
            scores.extend(margin(head(batch.float())).float().cpu().tolist())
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
    *,
    meta: dict[str, Any] | None = None,
    commit: Callable[[], None] = lambda: None,
    on_step: Callable[[dict[str, Any]], None] = lambda info: None,
) -> dict[str, Any]:
    """Return the best head state by validation EER (pretrained head included as step 0)."""
    import torch
    from safetensors.torch import save_file  # type: ignore[import-not-found]

    meta = meta or {}
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    head = build_head().to(device)
    head.load_state_dict(initial_state, strict=True)
    optimizer = torch.optim.AdamW(
        head.parameters(), lr=config.learning_rate, weight_decay=config.weight_decay
    )
    counts = torch.bincount(class_targets(train_labels), minlength=2).float()
    if (counts == 0).any():
        raise ValueError("Training needs both classes")
    objective = torch.nn.CrossEntropyLoss(
        weight=(counts.sum() / (2 * counts)).to(device), reduction="sum"
    )
    generator = torch.Generator().manual_seed(config.seed)
    clips, views = train_features.shape[:2]
    per_step = config.batch_size * config.accumulation
    steps_per_epoch = math.ceil(clips / per_step)
    evaluate_every = max(1, steps_per_epoch // config.evaluations_per_epoch)
    state: dict[str, Any] = {"step": 0, "epoch": 0, "history": [], "best": None, "stale": 0}
    seconds = {"forward": 0.0, "backward": 0.0, "optimizer": 0.0, "validation": 0.0}
    last = checkpoint_dir / "last.pt"
    if last.exists():
        saved = torch.load(last, map_location="cpu", weights_only=False)
        if saved["config"] != asdict(config) or saved.get("meta", {}) != meta:
            raise ValueError("Checkpoint config/provenance differs; use a new run directory")
        head.load_state_dict(saved["head"], strict=True)
        optimizer.load_state_dict(saved["optimizer"])
        generator.set_state(saved["generator"])
        torch.set_rng_state(saved["torch_rng"])
        state = saved["state"]

    def sync() -> None:
        if device.type == "cuda":
            torch.cuda.synchronize()

    def evaluate() -> dict[str, Any]:
        sync()
        started = time.perf_counter()
        result = validation_metrics(head, validation_features, validation_labels)
        seconds["validation"] += time.perf_counter() - started
        return result

    def publish_best() -> None:
        temporary = checkpoint_dir / "best.safetensors.tmp"
        save_file(state["best"]["head"], str(temporary))
        temporary.replace(checkpoint_dir / "best.safetensors")
        summary = {k: v for k, v in state["best"].items() if k != "head"}
        (checkpoint_dir / "best.json").write_text(
            json.dumps({**summary, **meta}, indent=2), encoding="utf-8"
        )

    def save() -> None:
        temporary = checkpoint_dir / "last.pt.tmp"
        torch.save(
            {
                "config": asdict(config),
                "meta": meta,
                "head": _cpu(head),
                "optimizer": optimizer.state_dict(),
                "generator": generator.get_state(),
                "torch_rng": torch.get_rng_state(),
                "state": state,
            },
            temporary,
        )
        temporary.replace(last)
        commit()

    if state["best"] is None:
        metrics = evaluate()
        state["history"].append({"step": 0, "epoch": 0.0, "loss": None, **metrics})
        state["best"] = {"step": 0, **metrics, "head": _cpu(head)}
        publish_best()
        save()
    stop = bool(state.get("stopped"))
    loss_sum = torch.zeros((), device=device)
    loss_samples = 0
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
            step_index = order[step * per_step : (step + 1) * per_step]
            for first in range(0, len(step_index), config.batch_size):
                index = step_index[first : first + config.batch_size]
                batch = train_features[index, picks[index]].to(device, non_blocking=True).float()
                target = class_targets(train_labels[index]).to(device, non_blocking=True)
                sync()
                started = time.perf_counter()
                loss = objective(head(batch), target) / len(step_index)
                sync()
                middle = time.perf_counter()
                loss.backward()  # backward uses the graph; only the logged copy is detached
                sync()
                seconds["forward"] += middle - started
                seconds["backward"] += time.perf_counter() - middle
                loss_sum += loss.detach() * len(step_index)
            loss_samples += len(step_index)
            grads = torch.stack([p.grad.norm() for p in head.parameters() if p.grad is not None])
            if not bool(torch.isfinite(grads).all()):
                raise ValueError("Non-finite gradient")
            started = time.perf_counter()
            optimizer.step()
            sync()
            seconds["optimizer"] += time.perf_counter() - started
            state["step"] += 1
            on_step(
                {
                    "epoch": state["epoch"] + 1,
                    "global_step": state["step"],
                    "samples_processed": min(state["step"] * per_step, clips * config.epochs),
                    "total_samples": clips * config.epochs,
                }
            )
            if state["step"] % evaluate_every == 0 or step == steps_per_epoch - 1:
                mean_loss = float(loss_sum) / max(loss_samples, 1)
                if not math.isfinite(mean_loss):
                    raise ValueError("Non-finite loss")
                loss_sum.zero_()
                loss_samples = 0
                metrics = evaluate()
                epoch = state["step"] / steps_per_epoch
                state["history"].append(
                    {"step": state["step"], "epoch": round(epoch, 3), "loss": mean_loss, **metrics}
                )
                on_step({"global_step": state["step"], "loss": mean_loss, **metrics})
                best = state["best"]
                if (metrics["eer"], -metrics["roc_auc"]) < (best["eer"], -best["roc_auc"]):
                    state["best"] = {"step": state["step"], **metrics, "head": _cpu(head)}
                    state["stale"] = 0
                    publish_best()
                else:
                    state["stale"] += 1
                if state["stale"] >= config.patience:
                    stop = state["stopped"] = True
                save()
                if stop:
                    break
        else:
            state["epoch"] += 1
            save()
    (checkpoint_dir / "history.json").write_text(
        json.dumps({"config": asdict(config), "meta": meta, "history": state["history"]}, indent=2),
        encoding="utf-8",
    )
    commit()
    best = state["best"]
    return {
        "head": best["head"],
        "best_step": best["step"],
        "best_validation": {"eer": best["eer"], "roc_auc": best["roc_auc"]},
        "pretrained_validation": {k: state["history"][0][k] for k in ("eer", "roc_auc")},
        "steps": state["step"],
        "steps_per_epoch": steps_per_epoch,
        "effective_batch_size": per_step,
        "micro_batch_size": config.batch_size,
        "early_stopped": stop,
        "history": state["history"],
        "seconds": seconds,
    }


def _cpu(head: Any) -> dict[str, Any]:
    state = head.state_dict()
    return {key: state[key].detach().cpu().clone().contiguous() for key in HEAD_KEYS}
