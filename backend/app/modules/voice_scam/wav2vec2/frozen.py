"""Cache the pooled output of the frozen Wav2Vec2 encoder."""

import hashlib
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import torch
import torch.nn.functional as F
from safetensors.torch import load_file, save_file

from .adapter import Wav2Vec2Adapter, resample, windows
from .experiment import read_sample
from .spec import LABEL_IDS, PREPROCESSING, SAMPLE_RATE, WEIGHTS_SHA256, WINDOW_SAMPLES

FEATURE_REVISION = "last-hidden-affine-fp32-v1"


def synchronize(device):
    if device.type == "cuda":
        torch.cuda.synchronize(device)


class FrozenEncoder(Wav2Vec2Adapter):
    def check_architecture(self):
        if self.model.config.use_weighted_layer_sum or not all(
            isinstance(layer, torch.nn.Linear)
            for layer in (self.model.projector, self.model.classifier)
        ):
            raise ValueError("Checkpoint requires a different cache layer")
        if self.model.training or any(p.requires_grad for p in self.model.wav2vec2.parameters()):
            raise ValueError("Feature cache requires the frozen encoder in evaluation mode")

    def inputs(self, waves):
        grouped = [windows(wave) for wave in waves]
        extracted = self.extractor(
            [window for group in grouped for window in group],
            sampling_rate=SAMPLE_RATE,
            padding=False,
            return_attention_mask=False,
        ).input_values
        batch = np.zeros((len(extracted), WINDOW_SAMPLES), dtype=np.float32)
        for index, wave in enumerate(extracted):
            batch[index, : len(wave)] = wave
        return torch.from_numpy(batch), [len(group) for group in grouped]

    @torch.no_grad()
    def hidden(self, inputs):
        with torch.autocast(self.device.type, dtype=torch.bfloat16, enabled=self.bf16):
            return self.model.wav2vec2(inputs).last_hidden_state

    def head(self, features):
        return self.model.classifier(self.model.projector(features.float()))

    @torch.inference_mode()
    def score_wave(self, samples, rate=SAMPLE_RATE):
        inputs, lengths = self.inputs([resample(samples, rate)])
        features = self.pool(self.hidden(inputs.to(self.device)), lengths)
        fake, real = self.head(features)[0].tolist()
        if not np.isfinite(fake - real):
            raise ValueError("Nonfinite score")
        return fake - real

    def pool(self, hidden, lengths):
        # The unmasked temporal mean and file-window mean commute with the two linear layers.
        window_features = hidden.float().mean(dim=1)
        return torch.stack([group.mean(dim=0) for group in window_features.split(lengths)])

    @torch.no_grad()
    def check_parity(self, samples):
        self.check_architecture()
        wave = [resample(sample.samples, sample.sample_rate) for sample in samples]
        inputs, lengths = self.inputs(wave)
        hidden = self.hidden(inputs.to(self.device))
        exact = self.model.classifier(self.model.projector(hidden.float()).mean(dim=1))
        reference = torch.stack([group.mean(dim=0) for group in exact.split(lengths)])
        cached = self.head(self.pool(hidden, lengths))
        torch.testing.assert_close(cached, reference, atol=2e-5, rtol=1e-5)
        original = self._logits(wave)
        drift = float((cached - original).abs().max())
        if not np.isfinite(drift) or drift > 0.15:
            raise RuntimeError(
                "Score drift from the original mixed precision forward exceeds the bound"
            )
        return {
            "fp32_head_max_abs_difference": float((cached - reference).abs().max()),
            "original_forward_max_abs_difference": drift,
            "window_count": sum(lengths),
        }

    def measure_batch(self, root, entries, executor, timing):
        started = time.perf_counter()
        buffers = list(executor.map(lambda entry: read_blob(root, entry), entries))
        timing["read_and_hash_s"] += time.perf_counter() - started
        started = time.perf_counter()
        waves = list(executor.map(decode, buffers))
        timing["decode_s"] += time.perf_counter() - started
        started = time.perf_counter()
        waves = list(executor.map(lambda pair: resample(*pair), waves))
        timing["resample_s"] += time.perf_counter() - started
        started = time.perf_counter()
        inputs, lengths = self.inputs(waves)
        timing["normalize_pad_s"] += time.perf_counter() - started
        started = time.perf_counter()
        if self.device.type == "cuda":
            inputs = inputs.pin_memory().to(self.device, non_blocking=True)
        else:
            inputs = inputs.to(self.device)
        synchronize(self.device)
        timing["transfer_s"] += time.perf_counter() - started
        started = time.perf_counter()
        features = self.pool(self.hidden(inputs), lengths)
        synchronize(self.device)
        timing["encoder_and_pool_s"] += time.perf_counter() - started
        if not torch.isfinite(features).all():
            raise RuntimeError("Nonfinite frozen encoder features")
        return features.cpu()


def read_blob(root, entry):
    from ..benchmarking.manifest import read_audio_bytes

    return read_audio_bytes(root, entry)


def decode(blob):
    from ..benchmarking.manifest import read_float_wav

    return read_float_wav(blob)


def cache_batches(adapter, root, entries, path, batch_size, commit, progress):
    """Persist fixed chunks with a content fingerprint and check their shapes on resume."""
    adapter.check_architecture()
    identity = {
        "features": FEATURE_REVISION,
        "weights": WEIGHTS_SHA256,
        "preprocessing": PREPROCESSING,
        "encoder_bf16": adapter.bf16,
        "device": torch.cuda.get_device_name() if adapter.device.type == "cuda" else "cpu",
        "torch": str(torch.__version__),
        "batch_size": batch_size,
        "samples": [(entry.id, entry.sha256) for entry in entries],
    }
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    folder = path / key
    folder.mkdir(parents=True, exist_ok=True)
    timing = Counter()
    chunks = []
    started = time.perf_counter()
    extracted = reused = 0
    # Threads overlap private Volume reads and numpy/scipy work, with a bounded batch buffer.
    with ThreadPoolExecutor(max_workers=4) as executor:
        for offset in range(0, len(entries), 256):
            cohort = entries[offset : offset + 256]
            target = folder / f"{offset:06d}.safetensors"
            if target.exists():
                with target.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                if target.with_suffix(".sha256").read_text().strip() != digest:
                    raise RuntimeError("Feature cache checksum mismatch")
                values = load_file(target)["features"]
                reused += len(cohort)
            else:
                values = torch.cat(
                    [
                        adapter.measure_batch(root, cohort[i : i + batch_size], executor, timing)
                        for i in range(0, len(cohort), batch_size)
                    ]
                )
                temporary = target.with_suffix(".tmp")
                save_file({"features": values}, temporary)
                with temporary.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                target_hash = target.with_suffix(".sha256")
                target_hash.write_text(digest + "\n")
                temporary.replace(target)
                extracted += len(cohort)
                commit()
            if (
                values.shape != (len(cohort), adapter.model.config.hidden_size)
                or not torch.isfinite(values).all()
            ):
                raise RuntimeError("Feature cache shape or values are invalid")
            chunks.append(values)
            progress(
                min(offset + len(cohort), len(entries)), len(entries), time.perf_counter() - started
            )
    labels = torch.tensor([LABEL_IDS[row.label] for row in entries], dtype=torch.long)
    elapsed = time.perf_counter() - started
    return (
        torch.cat(chunks),
        labels,
        {
            "cache_key": key,
            "extracted": extracted,
            "reused": reused,
            "seconds": elapsed,
            "extracted_samples_per_second": extracted / elapsed,
            **timing,
        },
    )


def profile(root, output, commit):
    from ..benchmarking.manifest import load_manifest
    from .experiment import write_json

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable in the GPU container")
    torch.set_num_threads(2)
    started = time.perf_counter()
    adapter = FrozenEncoder(root / "wav2vec2/upstream", "cuda", bf16=torch.cuda.is_bf16_supported())
    load_seconds = time.perf_counter() - started
    trainable = adapter.freeze_backbone()
    data = root / "wav2vec2/engineering-smoke"
    rows = load_manifest(data / "manifest.csv")
    by_label = [[r for r in rows if r.label == label][:48] for label in LABEL_IDS]
    entries = [row for pair in zip(*by_label, strict=True) for row in pair]
    warm = [read_sample(data, row) for row in entries[:8]]
    parity = adapter.check_parity(warm)
    torch.cuda.reset_peak_memory_stats()
    opt = torch.optim.AdamW(trainable, lr=3e-4, weight_decay=0.01)
    # Compare the same sequential reader and inputs after an untimed warm-up.
    subset = entries[8:72]
    original_started = time.perf_counter()
    for index in range(0, len(subset), 8):
        samples = [read_sample(data, row) for row in subset[index : index + 8]]
        loss = adapter.loss(samples)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(trainable, 1, error_if_nonfinite=True)
        opt.step()
        opt.zero_grad(set_to_none=True)
    synchronize(adapter.device)
    original_seconds = time.perf_counter() - original_started
    output.mkdir(parents=True, exist_ok=True)
    measured = []
    for batch_size in (8, 16):
        timing = Counter()
        with ThreadPoolExecutor(max_workers=4) as executor:
            adapter.measure_batch(data, subset[:batch_size], executor, timing)
            timing.clear()
            started = time.perf_counter()
            features = torch.cat(
                [
                    adapter.measure_batch(data, subset[i : i + batch_size], executor, timing)
                    for i in range(0, len(subset), batch_size)
                ]
            )
        seconds = time.perf_counter() - started
        measured.append(
            {
                "microbatch": batch_size,
                "samples_per_second": len(subset) / seconds,
                "seconds": seconds,
                **timing,
            }
        )
    labels = torch.tensor([LABEL_IDS[row.label] for row in subset], device=adapter.device)
    features = features.to(adapter.device)
    initial = float(F.cross_entropy(adapter.head(features), labels).detach())
    times = Counter()
    for _ in range(16):
        start = time.perf_counter()
        loss = F.cross_entropy(adapter.head(features), labels)
        synchronize(adapter.device)
        times["head_forward_s"] += time.perf_counter() - start
        start = time.perf_counter()
        loss.backward()
        synchronize(adapter.device)
        times["backward_s"] += time.perf_counter() - start
        start = time.perf_counter()
        torch.nn.utils.clip_grad_norm_(trainable, 1, error_if_nonfinite=True)
        opt.step()
        opt.zero_grad(set_to_none=True)
        synchronize(adapter.device)
        times["optimizer_s"] += time.perf_counter() - start
    final = float(F.cross_entropy(adapter.head(features), labels).detach())
    if not final < initial or any(p.grad is not None for p in adapter.model.wav2vec2.parameters()):
        raise RuntimeError("Mini-overfit or backbone freeze check failed")
    total_params = sum(p.numel() for p in adapter.model.parameters())
    trainable_params = sum(p.numel() for p in trainable)
    result = {
        "status": "GPU_PROFILE_VERIFIED",
        "cuda_available": True,
        "device": torch.cuda.get_device_name(),
        "model_device": str(next(adapter.model.parameters()).device),
        "input_device": str(features.device),
        "label_device": str(labels.device),
        "parameter_dtype": str(next(adapter.model.parameters()).dtype),
        "label_dtype": str(labels.dtype),
        "logits_shape": list(adapter.head(features).shape),
        "bf16": adapter.bf16,
        "total_parameters": total_params,
        "trainable_parameters": trainable_params,
        "frozen_parameters": total_params - trainable_params,
        "nominal_input_batch": 8,
        "gpu_utilization": None,
        "peak_gpu_memory_bytes": torch.cuda.max_memory_allocated(),
        "load_s": load_seconds,
        "legacy_steady_samples_per_second": len(subset) / original_seconds,
        "cached_extraction": measured,
        "mini_overfit": {"initial_loss": initial, "final_loss": final, **times},
        "parity": parity,
        "model_revision": adapter.revision,
        "feature_revision": FEATURE_REVISION,
    }
    write_json(output / "profile.json", result)
    commit()
    print(json.dumps(result), flush=True)
    return result
