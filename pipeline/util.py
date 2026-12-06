"""Small helpers many modules share: one way to read a YAML file and to stamp the time."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import yaml

# libyaml's safe loader: the same safe constructor, about 10x faster than the pure-Python
# parser (the suite spent most of its time parsing config/build.yaml). Falls back to
# yaml.safe_load when PyYAML was built without libyaml.
_FAST = hasattr(yaml, "CSafeLoader")


def parse_yaml(text):
    """yaml.safe_load, faster: safe tags only, never Python objects."""
    if _FAST:
        return yaml.load(text, Loader=yaml.CSafeLoader)
    return yaml.safe_load(text)


def read_yaml(path):
    """The parsed file as it is (None for an empty file)."""
    return parse_yaml(Path(path).read_text(encoding="utf-8"))


def load_yaml(path) -> dict:
    """The YAML file as a dict; an empty file is {}."""
    return read_yaml(path) or {}


def utc_now() -> str:
    """Now in UTC, to the second: 2026-12-06T10:00:00Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
