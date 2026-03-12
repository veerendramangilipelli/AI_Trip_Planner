"""Utility helpers for the AI Trip Generator backend."""

import json
import os
from typing import Any, Dict, List

from . import config


def _ensure_data_folder_exists() -> None:
    os.makedirs(config.DATA_FOLDER, exist_ok=True)


def save_trip_record(record: Dict[str, Any]) -> None:
    """Save a trip record to disk (JSON file)."""
    _ensure_data_folder_exists()

    try:
        if os.path.exists(config.SAVE_FILE):
            with open(config.SAVE_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
        else:
            saved = []
    except Exception:
        saved = []

    saved.append(record)
    with open(config.SAVE_FILE, "w", encoding="utf-8") as f:
        json.dump(saved, f, indent=2)


def load_saved_trips() -> List[Dict[str, Any]]:
    try:
        if os.path.exists(config.SAVE_FILE):
            with open(config.SAVE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return []
