import csv
import os
from pathlib import Path
from functools import lru_cache

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_size: int = Field(ge=200, le=1200)
    chunk_overlap: int = Field(ge=0, le=199)
    max_query_chars: int = Field(ge=1, le=2000)
    document_k: int = Field(ge=1, le=50)
    fused_k: int = Field(ge=1, le=10)
    rrf_k: int = Field(ge=1)
    max_retries: int = Field(ge=0, le=2)
    time_budget_seconds: int = Field(ge=10, le=600)
    e5_batch: int = Field(ge=1, le=64)
    llm_context: int = Field(ge=2048, le=8192)
    llm_threads: int = Field(ge=1, le=32)
    guard_threshold: float = Field(gt=0, lt=1)
    guard_mode: str
    config_dir: Path
    data_dir: Path
    models_dir: Path
    output_dir: Path
    model_path: Path | None

    @model_validator(mode="after")
    def validate_guard(self):
        if self.guard_mode not in ("strict", "rules"):
            raise ValueError("MVP_GUARD_MODE debe ser strict o rules")
        return self


def read_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_settings(config: str | Path | None = None) -> Settings:
    path = Path(config or os.environ.get("MVP_CONFIG", "config/settings.yaml")).resolve()
    root = path.parent.parent

    def directory(var: str, default: str) -> Path:
        return (root / os.environ.get(var, default)).resolve()

    raw = read_yaml(path)
    override = os.environ.get("MVP_MODEL_PATH")
    local_env = root / ".env"
    local_guard = next((line.split("=", 1)[1].strip() for line in local_env.read_text(encoding="utf-8").splitlines()
                        if line.startswith("MVP_GUARD_MODE=")), None) if local_env.is_file() else None
    return Settings.model_validate({
        **raw,
        "guard_mode": os.environ.get("MVP_GUARD_MODE", local_guard or raw["guard_mode"]),
        "config_dir": path.parent,
        "data_dir": directory("MVP_DATA_DIR", "data"),
        "models_dir": directory("MVP_MODELS_DIR", "models"),
        "output_dir": directory("MVP_OUTPUT_DIR", "evaluation/results"),
        "model_path": (root / override).resolve() if override else None,
    })


@lru_cache
def definitions(folder: Path) -> dict:
    routes = read_yaml(folder / "routes.yaml")
    dictionary = folder.parent / "resources" / "dictionaries"
    for package, field in (("asfis", "species"), ("agrovoc", "products")):
        path = dictionary / (package + ".csv")
        if not path.is_file():
            continue
        with path.open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                if row["route"] not in routes:
                    continue
                values = routes[row["route"]][field]
                for label in (row["name_en"], row["name_es"]):
                    if label and (field == "products" or len(label.split()) >= 2) and label.casefold() not in {v.casefold() for v in values}:
                        values.append(label)
    return routes
