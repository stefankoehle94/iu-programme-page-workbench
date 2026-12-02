"""Programme brief (format settled by Control with IU · 2 and Design system, 2026-12-02).

data/briefs/<slug>.yaml:
  programme: <slug>
  name: <programme name>
  degree: <e.g. B.Sc.>
  provided_by: <role from config/briefs.yaml, never a personal name>
  provided_at: YYYY-MM-DD
  fields:
    <field key>:        # only fields with authority: iu in config/fact_fields.yaml
      - {model: <study model or null>, text: "<full sentence IU states>"}
  images:
    mode: none | upload | pool | generate        # form default: none; generate not built yet
    topics: [..]                                 # pool only
    files:                                       # upload only; files in data/briefs/<slug>/
      - {slot: hero|content|time_model|career, file, source: "who/when",
         alt: "German, describes the picture only", rights, ai_generated: false}

The form writes only this file (plus the programmes.yaml entry). IU · 2's facts step turns it
into the source snapshot src_brief-<slug>; a brief edited as a file works the same.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BRIEFS_DIR = ROOT / "data" / "briefs"
IMAGE_MODES = ("none", "upload", "pool", "generate")
SLOTS = ("hero", "content", "time_model", "career")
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
    for key in ("name", "degree"):
        if not str(brief.get(key) or "").strip():
            problems.append(f"{key} is required")
    img = brief.get("images") or {"mode": "none"}
    mode = img.get("mode")
    if mode not in IMAGE_MODES:
        problems.append(f"images.mode must be one of {', '.join(IMAGE_MODES)}")
    files = img.get("files") or []
    if img.get("topics") and mode != "pool":
        problems.append("images.topics is only for pool")
    if mode == "upload":
        if not files:
            problems.append("images: upload needs at least one photo")
        folder = f"data/briefs/{brief.get('programme')}/"
        for i, f in enumerate(files, 1):
            if f.get("slot") not in SLOTS:
                problems.append(f"images: photo {i} needs a slot ({', '.join(SLOTS)})")
            for key, what in (("file", "its file"), ("source", "its source (who/when)"),
                              ("alt", "an alt text"), ("rights", "its rights")):
                if not str(f.get(key) or "").strip():
                    problems.append(f"images: photo {i} needs {what} ({key})")
            file = str(f.get("file") or "")
            if file and (not file.startswith(folder) or ".." in file):
                problems.append(f"images: photo {i} must be in {folder}")
        names = [f.get("file") for f in files]
        if len(names) != len(set(names)):
            problems.append("images: two photos use the same file")
    elif files:
        problems.append("images.files is only for upload")
    return problems


def save_brief(briefs_dir: Path, brief: dict, fact_fields: dict,
               roles: list[str] | None = None) -> Path:
    """Validate and write data/briefs/<slug>.yaml. Raises ValueError and writes nothing if
    invalid. Empty rows are dropped."""
    problems = validate_brief(brief, fact_fields, roles)
    if problems:
        raise ValueError("; ".join(problems))
    img = brief.get("images") or {"mode": "none"}
    images = {"mode": img["mode"]}
    if img["mode"] == "pool" and img.get("topics"):
        images["topics"] = list(img["topics"])
    if img["mode"] == "upload":
        images["files"] = [{"slot": f["slot"], "file": f["file"], "source": f["source"],
                            "alt": f["alt"], "rights": f["rights"],
                            "ai_generated": bool(f.get("ai_generated", False))}
                           for f in img["files"]]
    out = {"programme": brief["programme"], "name": brief["name"].strip(),
           "degree": brief["degree"].strip(), "provided_by": brief["provided_by"].strip(),
           "provided_at": str(brief["provided_at"]).strip(),
           "fields": _clean_fields(brief.get("fields")), "images": images}
    path = Path(briefs_dir) / f"{brief['programme']}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(yaml.safe_dump(out, allow_unicode=True, sort_keys=False), encoding="utf-8")
    tmp.replace(path)
    return path
