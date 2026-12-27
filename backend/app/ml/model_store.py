from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, Optional

import joblib

MODEL_DIR = Path(__file__).resolve().parents[2] / "models"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

_MODEL_CACHE: dict[str, Any] = {}
_META_CACHE: dict[str, Dict[str, Any]] = {}


def model_path(name: str) -> Path:
    return MODEL_DIR / f"{name}.joblib"


def meta_path(name: str) -> Path:
    return MODEL_DIR / f"{name}.json"


def clear_cache(name: Optional[str] = None) -> None:
    if name is None:
        _MODEL_CACHE.clear()
        _META_CACHE.clear()
    else:
        _MODEL_CACHE.pop(name, None)
        _META_CACHE.pop(name, None)


def save_model(name: str, model: Any, metadata: Dict[str, Any]) -> None:
    joblib.dump(model, model_path(name))
    meta_path(name).write_text(json.dumps(metadata, indent=2, default=str))
    _MODEL_CACHE[name] = model
    _META_CACHE[name] = metadata


def load_model(name: str) -> Optional[Any]:
    if name in _MODEL_CACHE:
        return _MODEL_CACHE[name]
    path = model_path(name)
    if not path.exists():
        return None
    model = joblib.load(path)
    _MODEL_CACHE[name] = model
    return model


def load_metadata(name: str) -> Optional[Dict[str, Any]]:
    if name in _META_CACHE:
        return _META_CACHE[name]
    path = meta_path(name)
    if not path.exists():
        return None
    metadata = json.loads(path.read_text())
    _META_CACHE[name] = metadata
    return metadata


def model_status(name: str) -> Dict[str, Any]:
    return {
        "name": name,
        "available": model_path(name).exists(),
        "metadata": load_metadata(name),
    }
