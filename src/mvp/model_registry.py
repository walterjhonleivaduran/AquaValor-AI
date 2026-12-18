from functools import lru_cache
import hashlib
import json
from pathlib import Path

from .config import Settings
from .ids import sha256


@lru_cache
def registry(config_dir: Path) -> dict:
    return json.loads((config_dir / "model_manifest.json").read_text(encoding="utf-8"))


def model_base(settings: Settings, key: str) -> Path:
    return settings.models_dir / registry(settings.config_dir)[key]["directory"]


def expected_file(settings: Settings, key: str, name: str) -> Path:
    if key == "qwen" and settings.model_path:
        return settings.model_path
    return model_base(settings, key) / name


def verify_file(path: Path, file: dict) -> bool:
    if not path.is_file() or path.stat().st_size != file["size"]:
        return False
    if file.get("sha256"):
        return sha256(path) == file["sha256"]
    data = path.read_bytes()
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest() == file["git_blob"]


@lru_cache
def verified_model(settings: Settings, key: str) -> Path:
    manifest = registry(settings.config_dir)[key]
    for file in manifest["files"]:
        path = expected_file(settings, key, file["name"])
        if not verify_file(path, file):
            raise FileNotFoundError(f"{key}: falta {path.name} o no coincide con el manifiesto")
    if key == "qwen":
        return expected_file(settings, key, manifest["files"][0]["name"])
    return model_base(settings, key)
