"""CPU-only private Modal dataset preparation; no production runtime imports."""

import os

import modal  # type: ignore[import-not-found]

VOLUME_NAME = os.environ.get("VSASV_VOLUME_NAME", "shipcode-vsasv-shared")
app = modal.App("shipcode-vsasv-prepare")
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)
image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("httpx==0.29.0", "python-dotenv==1.2.4", "pyarrow==26.0.1", "numpy==2.5.5")
    .env({"PYTHONPATH": "/root/backend", "PYTHONDONTWRITEBYTECODE": "1"})
    .add_local_dir(
        "backend/app/modules/voice_scam/benchmarking",
        remote_path="/root/backend/app/modules/voice_scam/benchmarking",
        ignore=["**/__pycache__/**", "**/*.pyc"],
    )
    .add_local_file(
        "backend/app/modules/voice_scam/assets.py",
        remote_path="/root/backend/app/modules/voice_scam/assets.py",
    )
    .add_local_file(
        "backend/app/modules/voice_scam/model_manifest.json",
        remote_path="/root/backend/app/modules/voice_scam/model_manifest.json",
    )
)
protocol_directory = os.environ.get("VSASV_PROTOCOL_DIR")
if protocol_directory:
    # Explicit directory containing protocol files only; never mount the repository/.env.
    from pathlib import Path

    for protocol_name in ("dataset_manifest.jsonl", "dataset_info.json"):
        image = image.add_local_file(
            str(Path(protocol_directory) / protocol_name),
            remote_path=f"/protocol/{protocol_name}",
        )


@app.function(
    image=image,
    secrets=[modal.Secret.from_name(os.environ.get("VSASV_HF_SECRET", "huggingface-secret"))],
    volumes={"/data": volume},
    cpu=2,
    memory=8192,
    timeout=14400,
    max_containers=1,
)
def prepare(mode: str = "inspect", target: int = 5000, manifest_sha: str = "") -> dict:
    # HTTP exception strings can contain signed redirect URLs. Return only safe types.
    try:
        return run(mode, target, manifest_sha)
    except Exception as exc:
        return {
            "status": "FAILED",
            "stage": mode,
            "error_type": type(exc).__name__,
            "resume": "Inspect committed Volume checkpoints before retry",
        }


@app.function(
    image=image,
    secrets=[modal.Secret.from_name(os.environ.get("VSASV_HF_SECRET", "huggingface-secret"))],
    volumes={"/data": volume},
    cpu=2,
    memory=8192,
    timeout=7200,
    max_containers=1,
    retries=0,
)
def prepare_full(manifest_sha: str) -> dict:
    """Bounded CPU-only full export, independently runnable from GPU training."""
    try:
        return run("full", 50000, manifest_sha)
    except Exception as exc:
        # Upstream exception messages may contain signed URLs or credentials.
        return {
            "status": "FAILED", "stage": "full", "error_type": type(exc).__name__,
            "resume": "Inspect full-v3 and committed audio receipts before retry",
        }


def run(mode: str, target: int, manifest_sha: str = "") -> dict:
    import json
    from pathlib import Path

    import httpx

    from app.modules.voice_scam.benchmarking.import_vsasv import VERIFIED_REVISION
    from app.modules.voice_scam.benchmarking.vsasv import credential, snapshot

    modes = {
        "inspect",
        "survey",
        "build",
        "pack",
        "protocol",
        "pilot",
        "replicate",
        "smoke",
        "verify",
        "full",
    }
    if mode not in modes:
        raise ValueError("Unknown preparation mode")
    volume.reload()
    root = Path("/data/vsasv-shared-v1")
    if mode == "full":
        from app.modules.voice_scam.benchmarking.shared_data import _read_protocol

        if target != 50000 or _read_protocol(root)[1]["manifest_sha256"] != manifest_sha:
            raise ValueError("Full preparation needs the explicit locked parent manifest hash")
    if mode == "verify":
        from app.modules.voice_scam.benchmarking.training import AudioDataset, load_cohort

        if target not in (8, 8000):
            raise ValueError("Verify target must be 8 or 8000")
        if target == 8:
            root /= "smoke"
        entries = load_cohort(root, manifest_sha, smoke=target == 8)
        if len(entries) != target:
            raise ValueError("Manifest sample count differs from verify target")
        for split in ("train", "validation", "calibration", "test"):
            dataset = AudioDataset(root, entries, split)
            for index in range(len(dataset)):
                dataset[index]
        return {"status": "VERIFIED", "samples": len(entries), "manifest_sha256": manifest_sha}
    token = credential()
    if not token:
        return {"status": "AUTH_REQUIRED", "secret_env": "VSASV_HF_SECRET"}
    if mode == "pack":
        from app.modules.voice_scam.benchmarking.shared_data import pack

        return pack(root, target, volume.commit)
    with httpx.Client(
        headers={"Authorization": f"Bearer {token}"}, timeout=60, follow_redirects=True
    ) as client:
        metadata, payload = snapshot(client, revision=VERIFIED_REVISION)
        if payload is None:
            return metadata
        root.mkdir(parents=True, exist_ok=True)
        if mode == "full":
            from app.modules.voice_scam.benchmarking.shared_data import prepare_full_v3

            return prepare_full_v3(client, metadata, root, volume.commit)
        if mode == "smoke":
            from app.modules.voice_scam.benchmarking.shared_data import smoke

            return smoke(client, metadata, root, volume.commit)
        if mode == "protocol":
            from app.modules.voice_scam.benchmarking.shared_data import make_protocol

            return make_protocol(client, metadata, root, volume.commit)
        if mode in ("pilot", "replicate"):
            from app.modules.voice_scam.benchmarking.shared_data import prepare_pilot

            external = Path("/protocol")
            return prepare_pilot(
                client,
                metadata,
                root,
                volume.commit,
                replicate=mode == "replicate",
                protocol_root=external if external.is_dir() else None,
            )
        (root / "snapshot.json").write_text(json.dumps(metadata, indent=2))
        card = client.get(
            f"https://huggingface.co/datasets/{metadata['dataset']}/raw/"
            f"{metadata['revision']}/README.md"
        )
        card.raise_for_status()
        (root / "SOURCE_README.md").write_text(card.text)
        volume.commit()
        if mode == "inspect":
            from app.modules.voice_scam.benchmarking.shared_data import inspect_source

            result = inspect_source(client, metadata, root)
            volume.commit()
            return result
        if mode == "survey":
            from app.modules.voice_scam.benchmarking.shared_data import survey

            return survey(client, metadata, root, volume.commit)[1]
        from app.modules.voice_scam.benchmarking.shared_data import build

        return build(client, metadata, root, target, volume.commit)


@app.local_entrypoint()
def main(mode: str = "inspect", target: int = 5000, manifest_sha: str = ""):
    import hashlib
    import json
    from pathlib import Path

    destination = Path("docs-nghia/voice-data")
    destination.mkdir(parents=True, exist_ok=True)
    record = {
        "volume": VOLUME_NAME,
        "mode": mode,
        "target": target,
        "entrypoint_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "app_id": app.app_id,
        "state": "RUNNING",
    }
    record_path = destination / f"run-{mode}-{target}.json"
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    result = (
        prepare_full.remote(manifest_sha)
        if mode == "full"
        else prepare.remote(mode, target, manifest_sha)
    )
    record.update(state=result.get("status", "UNKNOWN"), result=result)
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result.get("status") in (
        "FAILED",
        "AUTH_REQUIRED",
        "PARTIAL",
        "ACCESS_NOT_GRANTED",
        "RATE_LIMITED",
        "SOURCE_UNAVAILABLE",
    ):
        raise SystemExit(2)
