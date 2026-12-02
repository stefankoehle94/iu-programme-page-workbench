"""Programme brief (format agreed with Control and IU · 2, 2026-12-02).

data/briefs/<slug>.yaml:
  programme: <slug>
  provided_by: <role from config/briefs.yaml, never a personal name>
  provided_at: YYYY-MM-DD
  fields:
    <field key>:        # only fields with authority: iu in config/fact_fields.yaml
      - {model: <study model or null>, text: "<statement as IU states it>"}
  images:
    mode: none | upload | generate | pool       # form default: none
    files: [{path, source, alt}]                 # only for upload

IU · 2 Fact checking reads it as an IU-internal source the pipeline quotes like a page.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BRIEFS_DIR = ROOT / "data" / "briefs"
IMAGE_MODES = ("none", "upload", "generate", "pool")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def load_roles(path: Path | None = None) -> list[str]:
    cfg = yaml.safe_load(Path(path or ROOT / "config" / "briefs.yaml").read_text(encoding="utf-8"))
    return list((cfg or {}).get("provided_by_roles") or [])


def brief_fields(fact_fields: dict) -> list[dict]:
    """The fields the form offers: authority iu only, with label, hint and scope."""
    return [{"key": f["key"], "label": f.get("label", f["key"]), "hint": f.get("hint", ""),
             "scope": f.get("scope", "")}
            for f in fact_fields.get("fields") or [] if f.get("authority") == "iu"]


def _clean_fields(fields: dict) -> dict:
    out = {}
    for key, rows in (fields or {}).items():
        kept = [{"model": r.get("model") or None, "text": str(r.get("text") or "").strip()}
                for r in rows or [] if str(r.get("text") or "").strip()]
        if kept:
            out[key] = kept
    return out


def validate_brief(brief: dict, fact_fields: dict, roles: list[str] | None = None) -> list[str]:
    """Plain-words problems; [] = the brief can be saved."""
    roles = load_roles() if roles is None else roles
    allowed = {f["key"] for f in brief_fields(fact_fields)}
    problems = []
    if not SLUG.fullmatch(str(brief.get("programme") or "")):
        problems.append("programme: only a-z, 0-9 and '-'")
    by = str(brief.get("provided_by") or "").strip()
    if not by:
        problems.append("provided_by is required (who at IU gave this brief)")
    elif by not in roles:
        problems.append(f"provided_by must be a role from config/briefs.yaml ({', '.join(roles)}), "
                        "never a person's name")
    at = str(brief.get("provided_at") or "").strip()
    try:
        date.fromisoformat(at)
    except ValueError:
        problems.append("provided_at must be a date like 2026-12-02")
    raw = brief.get("fields") or {}
    for key, rows in raw.items():
        if key not in allowed:
            problems.append(f"{key}: not an IU field; outside-world claims need an independent "
                            "official source, not a brief")
    if not _clean_fields(raw):
        problems.append("no field filled in: a brief needs at least one statement")
    img = brief.get("images") or {"mode": "none"}
    mode = img.get("mode")
    if mode not in IMAGE_MODES:
        problems.append(f"images.mode must be one of {', '.join(IMAGE_MODES)}")
    files = img.get("files") or []
    if mode == "upload":
        if not files:
            problems.append("images: upload needs at least one photo")
        for i, f in enumerate(files, 1):
            if not str(f.get("source") or "").strip():
                problems.append(f"images: photo {i} needs its source")
            if not str(f.get("alt") or "").strip():
                problems.append(f"images: photo {i} needs an alt text")
    elif files:
        problems.append("images.files is only for upload")
    paths = [f.get("path") for f in files]
    if len(paths) != len(set(paths)):
        problems.append("images: two photos have the same file name")
    return problems


def save_brief(briefs_dir: Path, brief: dict, fact_fields: dict,
               roles: list[str] | None = None) -> Path:
    """Validate and write data/briefs/<slug>.yaml. Raises ValueError and writes nothing if
    invalid. Empty rows are dropped."""
    problems = validate_brief(brief, fact_fields, roles)
    if problems:
        raise ValueError("; ".join(problems))
    img = brief.get("images") or {"mode": "none"}
    out = {"programme": brief["programme"], "provided_by": brief["provided_by"].strip(),
           "provided_at": str(brief["provided_at"]).strip(),
           "fields": _clean_fields(brief.get("fields")),
           "images": {"mode": img["mode"], **({"files": img["files"]}
                                              if img["mode"] == "upload" else {})}}
    path = Path(briefs_dir) / f"{brief['programme']}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(yaml.safe_dump(out, allow_unicode=True, sort_keys=False), encoding="utf-8")
    tmp.replace(path)
    return path
