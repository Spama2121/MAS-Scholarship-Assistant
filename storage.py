"""
storage.py
Penyimpanan sederhana berbasis file JSON (menggantikan database untuk prototype ini).
"""
import json
import os
from typing import Any


def ensure_dirs(*dirs):
    for d in dirs:
        os.makedirs(d, exist_ok=True)


def load_json(path: str, default: Any = None):
    if not os.path.exists(path):
        return default if default is not None else []
    with open(path, "r", encoding="utf-8") as f:
        content = f.read().strip()
        if not content:
            return default if default is not None else []
        return json.loads(content)


def save_json(path: str, data: Any):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
