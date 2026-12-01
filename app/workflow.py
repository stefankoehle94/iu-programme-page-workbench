"""The page journey: steps, progress per page, adding a new page."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from pipeline.fetch import tier_for, verify_snapshot

ROOT = Path(__file__).resolve().parent.parent
STEPS_PATH = ROOT / "config" / "workflow.yaml"
SLUG = re.compile(r"^[a-z0-9-]+$")


def load_steps(path: Path | None = None) -> list[dict]:
    data = yaml.safe_load(Path(path or STEPS_PATH).read_text(encoding="utf-8"))
    return sorted(data["steps"], key=lambda s: s["id"])


def _research_status(slug: str, sources_dir: Path) -> str:
    sources_dir = Path(sources_dir)
    if not sources_dir.is_dir():
        return "todo"
    own = []
    for d in sources_dir.iterdir():
        meta = d / "meta.json"
        if not d.is_dir() or not meta.exists():
            continue
        try:
            if yaml.safe_load(meta.read_text(encoding="utf-8")).get("programme") == slug:
                own.append(d)
        except yaml.YAMLError:
            continue
    if not own:
        return "todo"
    return "failed" if any(verify_snapshot(d) for d in own) else "done"


def page_progress(programme: dict, steps: list[dict], sources_dir: Path, facts_dir: Path,
                  pages_dir: Path) -> dict:
    """Status of every step for one page: done, todo, failed or not_built."""
    slug, built = programme.get("slug", ""), {s["key"]: s["built"] for s in steps}
    fallback = lambda key: "todo" if built.get(key) else "not_built"
    status = {}
    for s in steps:
        key = s["key"]
        if key == "define":
            status[key] = "done" if slug and programme.get("name") else "todo"
        elif key == "research":
            status[key] = _research_status(slug, sources_dir)
        elif key == "facts":
            status[key] = "done" if (Path(facts_dir) / f"{slug}.json").exists() else fallback(key)
        elif key == "write":
            status[key] = ("done" if (Path(pages_dir) / slug / "default.html").exists()
                           else fallback(key))
        else:
            status[key] = fallback(key)
    return {"slug": slug, "name": programme.get("name", ""), "steps": status}


def add_programme(config_path: Path, slug: str, name: str, degree: str, hub_url: str,
                  sources_cfg: dict) -> dict:
    """Append a new page to programmes.yaml as text, so comments survive."""
    config_path = Path(config_path)
    text = config_path.read_text(encoding="utf-8")
    existing = {p["slug"] for p in (yaml.safe_load(text) or {}).get("programmes", [])}
    if not SLUG.fullmatch(slug or ""):
        raise ValueError("slug: only a-z, 0-9 and '-'")
    if slug in existing:
        raise ValueError(f"slug '{slug}' already exists")
    if not (name or "").strip():
        raise ValueError("name is empty")
    if hub_url:
        if not hub_url.startswith("https://"):
            raise ValueError("hub URL must start with https://")
        if tier_for(hub_url, sources_cfg) == "blocked":
            raise ValueError("hub URL host is not allowed in config/sources.yaml")
    rec = {"slug": slug, "name": name.strip(), "degree": degree or "", "hub_url": hub_url or ""}
    block = "".join(f"\n    {k}: {yaml.safe_dump(v, allow_unicode=True).strip().removesuffix('...').strip()}"
                    for k, v in rec.items() if k != "slug")
    entry = f"  - slug: {slug}{block}\n"
    new_text = text.rstrip("\n") + "\n" + entry
    before, after = yaml.safe_load(text) or {}, yaml.safe_load(new_text) or {}
    expected = before.get("programmes", []) + [{**rec, "slug": slug}]
    if after.get("programmes") != expected or {k: v for k, v in after.items()
                                               if k != "programmes"} != {
            k: v for k, v in before.items() if k != "programmes"}:
        raise ValueError("programmes.yaml layout is unexpected; add the page in the file")
    config_path.write_text(new_text, encoding="utf-8")
    return rec
