"""Build/verify the private demo artifacts. Standard library only; never reads .env."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path("docs-nghia/demo-handoff")
INDEX = (OUTPUT / "bundle_manifest.json").as_posix()
RUN = "docs-nghia/voice-data/ishiki/pilot-h100-v1"
DEMO_MANIFEST = "docs-nghia/voice-data/demo/demo_manifest.json"
SCENARIOS = "docs-nghia/voice-data/scenarios"
FILES = [
    "docs-nghia/models/ishiki/model.safetensors",
    "docs-nghia/models/ishiki/source/config.json",
    "docs-nghia/models/ishiki/source/README.md",
    "docs-nghia/models/url-random-forest.json",
    f"{RUN}/best_checkpoint/model.safetensors",
    f"{RUN}/best_checkpoint/artifact.json",
    f"{RUN}/threshold.json",
    f"{RUN}/metrics.json",
    f"{RUN}/benchmark_report.md",
    f"{RUN}/training_log.csv",
    f"{RUN}/preprocessing.json",
    DEMO_MANIFEST,
    *[f"docs-nghia/voice-data/demo/{label}_{i:02}.wav"
      for label in ("bonafide", "voice_conversion") for i in range(1, 4)],
    "docs-nghia/test-fixtures/receipt-synthetic.png",
    "docs-nghia/test-fixtures/qr-url.png",
    "docs-nghia/test-fixtures/qr-text.png",
    "docs-nghia/test-fixtures/blank.png",
    "docs-nghia/test-fixtures/silence.wav",
    "docs-nghia/evaluation/benchmark.json",
    f"{SCENARIOS}/scenario_manifest.json",
    f"{SCENARIOS}/smoke_results.json",
    *[f"{SCENARIOS}/{name}.wav" for name in (
        "muon_tien_gap", "bao_tai_nan", "mao_danh_nguoi_than",
        "muon_tien_xac_minh", "benh_vien_xac_minh", "nhac_lich_hop",
    )],
]


def digest(stream) -> str:
    return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_name(name: str) -> bool:
    path = PurePosixPath(name)
    return (
        name.startswith("docs-nghia/") and "\\" not in name and ":" not in name
        and not path.is_absolute() and ".." not in path.parts
        and path.as_posix() == name
    )


def check_pins(root: Path) -> None:
    """Check the same deployment hashes without needing Torch in this process."""
    from app.modules.voice_scam.assets import ISHIKI_MODEL

    info = json.loads((root / RUN / "best_checkpoint/artifact.json").read_bytes())
    pins = {
        "docs-nghia/models/ishiki/model.safetensors": info["pretrained_checkpoint_sha256"],
        "docs-nghia/models/ishiki/source/config.json": info["pretrained_config_sha256"],
        **{f"{RUN}/{name}": meta["sha256"]
           for name, meta in ISHIKI_MODEL.manifest["assets"].items()},
    }
    if info["model_revision"] != ISHIKI_MODEL.revision:
        raise ValueError("Deployment revision mismatch")
    for name, expected in pins.items():
        with (root / name).open("rb") as stream:
            if digest(stream) != expected:
                raise ValueError(f"Deployment checksum mismatch: {name}")
    samples = json.loads((root / DEMO_MANIFEST).read_bytes())["samples"]
    for sample in samples:
        name = f"docs-nghia/voice-data/demo/{sample['local_file']}"
        if name not in FILES:
            raise ValueError("Unexpected demo sample")
        with (root / name).open("rb") as stream:
            if digest(stream) != sample["audio_sha256"]:
                raise ValueError(f"Audio checksum mismatch: {name}")
    scenarios = json.loads((root / SCENARIOS / "scenario_manifest.json").read_bytes())
    for sample in scenarios["samples"]:
        name = f"{SCENARIOS}/{sample['file']}"
        if name not in FILES or sample["audio_origin"] != "synthetic_tts":
            raise ValueError("Unexpected scenario sample")
        with (root / name).open("rb") as stream:
            if digest(stream) != sample["sha256"]:
                raise ValueError(f"Scenario checksum mismatch: {name}")


def build(root: Path) -> Path:
    check_pins(root)
    output = root / OUTPUT
    output.mkdir(parents=True, exist_ok=True)
    # Explicit list only: no credentials, profiles, database, caches or training corpus.
    template = (root / ".env.example").read_text(encoding="utf-8")
    secret_keys = {
        "GEMINI_API_KEY", "GEMINI_API_KEYS", "SAFE_BROWSING_API_KEY",
        "BRAVE_SEARCH_API_KEY", "TELEGRAM_BOT_TOKEN", "DATABASE_URL", "POSTGRES_PASSWORD",
        "TELEGRAM_ALLOWED_CHAT_IDS",
    }
    for line in template.splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() in secret_keys and value.strip():
            raise ValueError("Template contains private configuration; bundle not built")
    payloads = {
        (OUTPUT / "README.md").as_posix(): (root / "docs/DEMO_GUIDE.md").read_bytes(),
        (OUTPUT / "DEMO_ENV.example").as_posix(): (
            template.replace("AI_PROVIDER=mock", "AI_PROVIDER=rules_only")
            + "\n# Private artifact bundle; paths default to this repository root.\n"
            + "VOICE_MODEL_ID=ishiki-deepfake-0.5-compact\n"
        ).encode("utf-8"),
    }
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True,
    ).strip()
    records = []
    target = output / "shipcode-demo-artifacts.zip"
    temporary = target.with_suffix(".zip.part")
    try:
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            for name in sorted([*FILES, *payloads]):
                if not safe_name(name):
                    raise ValueError("Unsafe archive member")
                if name in payloads:
                    data = payloads[name]
                    archive.writestr(name, data)
                    size, sha = len(data), hashlib.sha256(data).hexdigest()
                else:
                    path = root / name
                    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                        raise ValueError(f"Nonportable source: {name}")
                    with path.open("rb") as stream:
                        sha = digest(stream)
                    size = path.stat().st_size
                    archive.write(path, name)
                records.append({"path": name, "bytes": size, "sha256": sha})
            manifest = {
                "format": "shipcode-demo-bundle-v1", "source_commit": revision,
                "model_id": "ishiki-deepfake-0.5-compact",
                "model_revision": "e318dc00cb9f4595dc688e54b1d276eee927bc79",
                "dataset_revision": "92de668616780ed4f3d7f58a82262f82b56b4557",
                "scope": "private noncommercial team demo; pilot, not full50k",
                "files": records,
            }
            archive.writestr(INDEX, json.dumps(manifest, ensure_ascii=False, indent=2))
        verify_zip(temporary)
        temporary.replace(target)
        # Keep readable metadata beside the ZIP as well as inside it.
        for name, data in payloads.items():
            (root / name).write_bytes(data)
        (root / INDEX).write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        with target.open("rb") as stream:
            sha = digest(stream)
        target.with_suffix(".zip.sha256").write_text(
            f"{sha}  {target.name}\n", encoding="ascii",
        )
        print(f"Bundle: {target}\nBytes: {target.stat().st_size}\nSHA256: {sha}")
        return target
    finally:
        temporary.unlink(missing_ok=True)


def verify_zip(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or not all(map(safe_name, names)):
            raise ValueError("Unsafe or duplicate ZIP paths")
        info = json.loads(archive.read(INDEX))
        expected_names = [entry["path"] for entry in info["files"]]
        if len(expected_names) != len(set(expected_names)):
            raise ValueError("Duplicate manifest records")
        if set(names) != {*expected_names, INDEX}:
            raise ValueError("ZIP inventory mismatch")
        for entry in info["files"]:
            with archive.open(entry["path"]) as stream:
                if digest(stream) != entry["sha256"]:
                    raise ValueError(f"ZIP checksum mismatch: {entry['path']}")
            if archive.getinfo(entry["path"]).file_size != entry["bytes"]:
                raise ValueError("ZIP file size mismatch")
    print(f"Verified ZIP: {len(expected_names)} files")


def verify_files(root: Path) -> None:
    info = json.loads((root / INDEX).read_bytes())
    for entry in info["files"]:
        name = entry["path"]
        if not safe_name(name):
            raise ValueError("Unsafe manifest path")
        with (root / name).open("rb") as stream:
            if digest(stream) != entry["sha256"]:
                raise ValueError(f"Extracted checksum mismatch: {name}")
    check_pins(root)
    print(f"Verified extracted files: {len(info['files'])}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify-zip", "verify-files"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--zip", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        build(args.root.resolve())
    elif args.action == "verify-zip":
        verify_zip(args.zip or args.root / OUTPUT / "shipcode-demo-artifacts.zip")
    else:
        verify_files(args.root.resolve())


if __name__ == "__main__":
    main()
