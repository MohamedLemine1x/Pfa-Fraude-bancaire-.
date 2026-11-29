from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib


def save_model(
    model,
    path: str | Path,
    metadata: dict[str, Any] | None = None,
) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, path)

    if metadata:
        meta_path = path.with_suffix(".json")
        with open(meta_path, "w") as f:
            json.dump(metadata, f, indent=2, default=str)

    return path


def load_model(path: str | Path) -> tuple[Any, dict | None]:
    path = Path(path)
    model = joblib.load(path)

    meta_path = path.with_suffix(".json")
    metadata = None
    if meta_path.exists():
        with open(meta_path) as f:
            metadata = json.load(f)

    return model, metadata
