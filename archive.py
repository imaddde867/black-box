"""Saved run folders."""

import json
from pathlib import Path


def load(path):
    return [
        json.loads(line)
        for line in (Path(path) / "events.jsonl")
        .read_text(encoding="utf8")
        .splitlines()
    ]
