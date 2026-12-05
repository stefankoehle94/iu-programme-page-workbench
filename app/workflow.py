"""The page journey: the steps, and adding a new programme to the config."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from pipeline.fetch import tier_for

ROOT = Path(__file__).resolve().parent.parent
STEPS_PATH = ROOT / "config" / "workflow.yaml"
SLUG = re.compile(r"^[a-z0-9-]+$")


def load_steps(path: Path | None = None) -> list[dict]:
    data = yaml.safe_load(Path(path or STEPS_PATH).read_text(encoding="utf-8"))
    return sorted(data["steps"], key=lambda s: s["id"])


def add_programme(root: Path, slug: str, name: str, degree: str, hub_url: str,
                  sources_cfg: dict) -> dict:
    """Add a new programme from the Workbench. It goes to data/registry/programmes.yaml, never
    the tracked config/programmes.yaml (registry split 2026-12-05)."""
    from pipeline import registry
    if not SLUG.fullmatch(slug or ""):
        raise ValueError("slug: only a-z, 0-9 and '-'")
    if registry.programme(slug, root) is not None:
        raise ValueError(f"slug '{slug}' already exists")
    if not (name or "").strip():
        raise ValueError("name is empty")
    if hub_url:
        if not hub_url.startswith("https://"):
            raise ValueError("hub URL must start with https://")
        if tier_for(hub_url, sources_cfg) == "blocked":
            raise ValueError("hub URL host is not allowed in config/sources.yaml")
    rec = {"slug": slug, "name": name.strip(), "degree": degree or "", "hub_url": hub_url or ""}
    registry.add_user_programme(root, rec)
    return rec


