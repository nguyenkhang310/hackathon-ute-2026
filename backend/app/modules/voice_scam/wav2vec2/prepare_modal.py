"""Stage verified upstream assets and a small engineering cohort on a private CPU Volume."""

import os

import modal
from spec import MODEL_COMMIT, MODEL_ID, WEIGHTS_SHA256

MODULE = "backend/app/modules/voice_scam"
REMOTE_MODULE = "/root/backend/app/modules/voice_scam"
VOLUME_NAME = os.getenv("VSASV_VOLUME_NAME", "shipcode-nk-wav2vec2-v1")
app = modal.App("shipcode-nk-wav2vec2-prepare")
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)
source = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "httpx==0.29.0",
        "python-dotenv==1.2.4",
        "pyarrow==26.0.1",
        "numpy==2.5.5",
        "huggingface-hub==0.36.0",
    )
    .env({"PYTHONPATH": "/root/backend", "HF_HUB_DISABLE_XET": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    .add_local_dir(
        f"{MODULE}/benchmarking",
        f"{REMOTE_MODULE}/benchmarking",
        ignore=["**/__pycache__/**", "**/*.pyc"],
    )
    .add_local_file(f"{MODULE}/assets.py", f"{REMOTE_MODULE}/assets.py")
    .add_local_file(f"{MODULE}/model_manifest.json", f"{REMOTE_MODULE}/model_manifest.json")
    .add_local_file(f"{MODULE}/wav2vec2/spec.py", "/root/spec.py")
)


@app.function(
    image=source,
    volumes={"/data": volume},
    cpu=2,
    memory=4096,
    timeout=1800,
    max_containers=1,
    secrets=[modal.Secret.from_name(os.getenv("VSASV_HF_SECRET", "huggingface-secret"))],
)
def prepare(stage: str):
    import hashlib
    import json
    import shutil
    from pathlib import Path
    from tempfile import TemporaryDirectory

    import httpx
    from huggingface_hub import hf_hub_download, model_info

    from app.modules.voice_scam.benchmarking.import_vsasv import export
    from app.modules.voice_scam.benchmarking.vsasv import credential, snapshot

    if stage not in {"model", "smoke", "both"}:
        raise ValueError("Choose model, smoke or both")
    volume.reload()
    token = credential()
    if not token:
        raise RuntimeError("HF_TOKEN is missing in the Modal secret")
    root = Path("/data/wav2vec2")
    root.mkdir(parents=True, exist_ok=True)
    result = {}
    if stage in {"model", "both"}:
        folder = root / "upstream"
        if not (folder / "provenance.json").is_file():
            try:
                info = model_info(MODEL_ID, revision=MODEL_COMMIT, files_metadata=True, token=token)
                revision = info.sha
                if revision != MODEL_COMMIT:
                    raise ValueError("Unexpected model revision")
                with TemporaryDirectory(dir=root) as temporary:
                    staging = Path(temporary) / "upstream"
                    for filename in (
                        "config.json",
                        "preprocessor_config.json",
                        "model.safetensors",
                        "README.md",
                    ):
                        hf_hub_download(
                            MODEL_ID, filename, revision=revision, local_dir=staging, token=token
                        )
                    weights = staging / "model.safetensors"
                    with weights.open("rb") as stream:
                        digest = hashlib.file_digest(stream, "sha256").hexdigest()
                    if digest != WEIGHTS_SHA256 or info.card_data.license != "apache-2.0":
                        raise ValueError("Model weights or license differ from the pin")
                    shutil.rmtree(staging / ".cache", ignore_errors=True)
                    provenance = {
                        "model_id": MODEL_ID,
                        "revision": revision,
                        "sha256": digest,
                        "bytes": weights.stat().st_size,
                        "license": "apache-2.0",
                    }
                    (staging / "provenance.json").write_text(json.dumps(provenance, indent=2))
                    staging.rename(folder)
                volume.commit()
            except Exception as error:
                # Provider errors may contain signed download URLs.
                raise RuntimeError(f"Model staging failed ({type(error).__name__})") from None
        result["model"] = json.loads((folder / "provenance.json").read_text())
        print(json.dumps(result["model"]), flush=True)
    if stage in {"smoke", "both"}:
        folder = root / "engineering-smoke"
        if not (folder / "source_receipt.json").is_file():
            with httpx.Client(
                headers={"Authorization": f"Bearer {token}"}, timeout=45, follow_redirects=True
            ) as client:
                metadata, payload = snapshot(client)
            if payload is None:
                raise RuntimeError(f"VSASV metadata: {metadata['status']}")
            try:
                with TemporaryDirectory(dir=root) as temporary:
                    snapshot_path = Path(temporary) / "snapshot.json"
                    snapshot_path.write_text(json.dumps(metadata))
                    staging = Path(temporary) / "data"
                    report = export(snapshot_path, staging)
                    if not 128 <= report["selected"] <= 500:
                        raise ValueError("Engineering subset outside smoke bound")
                    staging.rename(folder)
                volume.commit()
            except Exception as error:
                raise RuntimeError(
                    f"Shared smoke importer failed ({type(error).__name__})"
                ) from None
        report = json.loads((folder / "source_receipt.json").read_text())
        result["smoke"] = {
            "selected": report["selected"],
            "counts": report["counts"],
            "dataset_revision": report["revision"],
            "download_bytes": report["network_bytes_total"],
            "manifest_sha256": hashlib.sha256((folder / "manifest.csv").read_bytes()).hexdigest(),
        }
    return result


@app.local_entrypoint()
def main(stage: str = "both"):
    import json

    print(json.dumps(prepare.remote(stage), indent=2))
