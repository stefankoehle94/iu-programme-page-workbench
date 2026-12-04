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
PHOTO_TYPES = ("jpg", "jpeg", "png", "webp")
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
            base = file[len(folder):] if file.startswith(folder) else ""
            if file and (not base or "/" in base or "\\" in base or base.startswith(".")):
                problems.append(f"images: photo {i} must be directly in {folder}")
            elif file and base.rsplit(".", 1)[-1].lower() not in PHOTO_TYPES:
                problems.append(f"images: photo {i} must be a {', '.join(PHOTO_TYPES)} file")
        names = [f.get("file") for f in files]
        if len(names) != len(set(names)):
            problems.append("images: two photos use the same file")
    elif files:
        problems.append("images.files is only for upload")
    return problems


def _saved_shape(brief: dict) -> dict:
    img = brief.get("images") or {"mode": "none"}
    images = {"mode": img.get("mode", "none")}
    if images["mode"] == "pool" and img.get("topics"):
        images["topics"] = list(img["topics"])
    if images["mode"] == "upload":
        images["files"] = [{"slot": f["slot"], "file": f["file"], "source": f["source"],
                            "alt": f["alt"], "rights": f["rights"],
                            "ai_generated": bool(f.get("ai_generated", False))}
                           for f in img.get("files") or []]
    return {"programme": brief["programme"], "name": str(brief.get("name", "")).strip(),
            "degree": str(brief.get("degree", "")).strip(),
            "provided_by": str(brief.get("provided_by", "")).strip(),
            "provided_at": str(brief.get("provided_at", "")).strip(),
            "fields": _clean_fields(brief.get("fields")), "images": images,
            # contracts owned by other screens: kept as they are (intake_pages_contract.md)
            **{k: brief[k] for k in ("pages", "instructions") if k in brief}}


def _write_brief(briefs_dir: Path, brief: dict) -> Path:
    path = Path(briefs_dir) / f"{brief['programme']}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(yaml.safe_dump(_saved_shape(brief), allow_unicode=True, sort_keys=False),
                   encoding="utf-8")
    tmp.replace(path)
    return path


def save_brief(briefs_dir: Path, brief: dict, fact_fields: dict,
               roles: list[str] | None = None) -> Path:
    """Validate and write data/briefs/<slug>.yaml atomically. Raises ValueError and writes
    nothing if invalid. Empty rows are dropped."""
    problems = validate_brief(brief, fact_fields, roles)
    if problems:
        raise ValueError("; ".join(problems))
    return _write_brief(briefs_dir, brief)


def add_programme_with_brief(root: Path, *, slug: str, name: str, degree: str, hub: str,
                             brief: dict | None, photos: dict[str, bytes], fact_fields: dict,
                             sources_cfg: dict, roles: list[str] | None = None,
                             who: str = "user") -> dict:
    """Add a programme (Workbench form and CLI share this): an existing iu.de page, a
    programme brief, or both. Everything or nothing: brief and photos are written first, the
    programmes.yaml entry last; on any error the written files are removed. Logged in the
    decision log (step define). Raises ValueError with the reason."""
    from app.workflow import add_programme
    from pipeline.decisions import append_decision
    root = Path(root)
    config = root / "config" / "programmes.yaml"
    if not hub and not brief:
        raise ValueError("Give the existing iu.de page or a programme brief.")
    existing = {p["slug"] for p in (yaml.safe_load(config.read_text(encoding="utf-8")) or {})
                .get("programmes", [])}
    if slug in existing:
        raise ValueError(f"slug '{slug}' already exists")
    briefs_dir = root / "data" / "briefs"
    if (briefs_dir / f"{slug}.yaml").exists() or (briefs_dir / slug).exists():
        raise ValueError(f"data/briefs/{slug} already exists without a programme entry; "
                         "remove it or pick another slug")
    if brief:
        if brief.get("programme") != slug:
            raise ValueError("the brief's programme must be the same slug")
        problems = validate_brief(brief, fact_fields, roles)
        if problems:
            raise ValueError("Brief not saved: " + "; ".join(problems))
        if (brief.get("images") or {}).get("mode") == "upload":
            missing = [f["file"].rsplit("/", 1)[-1] for f in brief["images"]["files"]
                       if f["file"].rsplit("/", 1)[-1] not in photos]
            if missing:
                raise ValueError(f"photo listed but not uploaded: {', '.join(missing)}")
    folder = briefs_dir / slug
    try:
        if brief:
            for f in (brief.get("images") or {}).get("files") or []:
                fname = f["file"].rsplit("/", 1)[-1]
                folder.mkdir(parents=True, exist_ok=True)
                (folder / fname).write_bytes(photos[fname])
            save_brief(briefs_dir, brief, fact_fields, roles)
        rec = add_programme(config, slug, name, degree, hub, sources_cfg)
    except Exception:
        # nothing of this new programme stays behind (nothing older existed: checked above)
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
        (briefs_dir / f"{slug}.yaml").unlink(missing_ok=True)
        (briefs_dir / f".{slug}.yaml.tmp").unlink(missing_ok=True)
        raise
    append_decision(root / "data" / "decisions", slug, step="define", subject="programme",
                    action="add", who=who,
                    reason=f"The user added {name} ({'IU page' if hub else 'no IU page'}"
                           f"{', with a programme brief' if brief else ''}).",
                    evidence={"hub_url": hub or None,
                              "brief": f"data/briefs/{slug}.yaml" if brief else None})
    return rec


def load_brief(root: Path, slug: str) -> dict | None:
    path = Path(root) / "data" / "briefs" / f"{slug}.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    return data if isinstance(data, dict) else None


def edit_brief(root: Path, brief: dict, *, photos: dict[str, bytes], fact_fields: dict,
               roles: list[str] | None = None, who: str = "user") -> Path:
    """Add or edit the brief of an existing programme (supplements its IU page). The old file
    stays if the new one is invalid. Logged with the fields added, changed and removed."""
    from pipeline.decisions import append_decision
    root, slug = Path(root), brief.get("programme")
    config = yaml.safe_load((root / "config" / "programmes.yaml").read_text(encoding="utf-8"))
    if slug not in {p["slug"] for p in (config or {}).get("programmes", [])}:
        raise ValueError(f"unknown programme '{slug}'")
    previous = load_brief(root, slug) or {}
    old = previous.get("fields") or {}
    offered = {f["key"] for f in brief_fields(fact_fields)}
    # fields the form doesn't offer (e.g. no longer in fact_fields) are kept as they were
    kept = {k: v for k, v in old.items() if k not in offered}
    brief = {**brief, "fields": {**kept, **_clean_fields(brief.get("fields"))}}
    problems = validate_brief({**brief, "fields": {k: v for k, v in brief["fields"].items()
                                                   if k in offered} or brief["fields"]},
                              fact_fields, roles)
    if problems:
        raise ValueError("Brief not saved: " + "; ".join(problems))
    folder = root / "data" / "briefs" / slug
    staged: list[tuple[Path, Path]] = []
    for f in (brief.get("images") or {}).get("files") or []:
        fname = f["file"].rsplit("/", 1)[-1]
        if fname in photos:
            folder.mkdir(parents=True, exist_ok=True)
            tmp = folder / f".{fname}.new"
            tmp.write_bytes(photos[fname])
            staged.append((tmp, folder / fname))
        elif not (folder / fname).exists():
            for tmp, _ in staged:
                tmp.unlink(missing_ok=True)
            raise ValueError(f"photo listed but not uploaded: {fname}")
    new = brief["fields"]
    other = sorted(k for k in ("provided_by", "provided_at", "images", "name", "degree")
                   if str(previous.get(k)) != str(_saved_shape(brief).get(k)))
    evidence = {"added": sorted(set(new) - set(old)),
                "changed": sorted(k for k in set(new) & set(old) if new[k] != old[k]),
                "removed": sorted(set(old) - set(new)), "other_changes": other,
                "brief": f"data/briefs/{slug}.yaml"}
    try:
        path = _write_brief(root / "data" / "briefs", brief)
    except Exception:
        for tmp, _ in staged:
            tmp.unlink(missing_ok=True)
        raise
    for tmp, target in staged:
        tmp.replace(target)
    if previous and not (evidence["added"] or evidence["changed"] or evidence["removed"]
                         or other or staged):
        return path                                   # saved unchanged: nothing to log
    append_decision(root / "data" / "decisions", slug, step="define", subject="brief",
                    action="edit_brief", who=who, evidence=evidence,
                    reason="The user " + ("edited" if old else "added") + " the programme brief. "
                           "Run Create page to use it.")
    return path


def _cell(v) -> str:
    """A data-editor cell as text: blank (None, NaN) is "", never the word 'nan'."""
    if v is None:
        return ""
    try:
        if v != v:                    # NaN
            return ""
    except TypeError:
        pass
    return str(v).strip()


def safe_name(filename: str) -> str:
    """An uploaded file's name, reduced to letters, digits, '-', '_' and '.' (no folders)."""
    base = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name).lstrip(".")
    return base or "photo"


def collect_brief(slug: str, name: str, degree: str, raw: dict,
                  existing_files: set = frozenset()):
    """(brief or None, photos {file name: bytes}, error or None) from the form's inputs.
    raw["photos"]: {file name: bytes} (already safe names). existing_files: photos already
    stored next to the brief (when editing)."""
    model_set = {m.strip() for m in (raw.get("models") or "").split(",") if m.strip()}
    fields: dict[str, list] = {}
    bad = set()
    for r in raw["rows"].to_dict("records"):
        text, field = _cell(r.get("statement")), _cell(r.get("field"))
        if not text or not field or field not in raw["label_to_key"]:
            continue
        model = _cell(r.get("study model")) or None
        if model and model not in model_set:
            bad.add(model)
        fields.setdefault(raw["label_to_key"][field], []).append({"model": model, "text": text})
    if bad:
        return None, {}, f"Study model not in the list: {', '.join(sorted(bad))}"
    if not fields:
        return None, {}, None
    uploaded = dict(raw.get("photos") or {})
    files = []
    for r in raw["photo_rows"].to_dict("records"):
        if not _cell(r.get("file name")):
            continue
        fname = safe_name(_cell(r["file name"]))
        if fname not in uploaded and fname not in existing_files:
            return None, {}, f"Photo row '{_cell(r['file name'])}': no uploaded file with that name"
        files.append({"slot": _cell(r.get("slot")), "file": f"data/briefs/{slug}/{fname}",
                      "source": _cell(r.get("source")), "alt": _cell(r.get("alt")),
                      "rights": _cell(r.get("rights")), "ai_generated": False})
    if raw["mode"] == "upload" and set(uploaded) - {f["file"].rsplit("/", 1)[1] for f in files}:
        return None, {}, "Every uploaded photo needs a row (slot, source, alt, rights)."
    topics = [t.strip() for t in (raw.get("topics") or "").split(",") if t.strip()]
    at = raw.get("provided_at")
    brief = {"programme": slug, "name": name, "degree": degree,
             "provided_by": raw.get("provided_by") or "",
             "provided_at": at.isoformat() if hasattr(at, "isoformat") else str(at or ""),
             "fields": fields,
             "images": {"mode": raw["mode"],
                        **({"files": files} if raw["mode"] == "upload" else {}),
                        **({"topics": topics} if raw["mode"] == "pool" and topics else {})}}
    return brief, uploaded, None


# ---------- request chat 'improve': the user's wish as a writer instruction ----------

import re as _re  # noqa: E402

_FACTLIKE = _re.compile(r"\d|€|\beuro\b|%", _re.I)
# Number and price words a wish can't carry either (the review 2026-12-02): facts only from sources.
_FACT_WORDS = _re.compile(
    r"(?<!\w)(eins|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|hundert|tausend|"
    r"one|two|three|four|five|six|seven|eight|nine|ten|twelve|hundred|thousand|"
    r"kostenlos|gratis|free|günstig\w*|billig\w*|"
    r"cheap\w*)(?!\w)", _re.I)


def add_instruction(root: Path, slug: str, text: str, scope: str, role: str,
                    roles: list[str], fact_fields: dict, today: str | None = None,
                    request_id: str | None = None, feedback_id: str | None = None) -> dict:
    """Append {text, scope?, provided_by, provided_at} to data/briefs/<slug>.yaml `instructions:`
    (contract agreed 2026-12-02), keeping every other key. A wish is never a fact: a number,
    price, date or outside-world word is refused (ValueError), and nothing is written."""
    from datetime import date as _date
    text = (text or "").strip()
    if not text or len(text) > 300:
        raise ValueError("a wish needs 1 to 300 characters")
    if role not in roles:
        raise ValueError("provided_by must be a role from config/briefs.yaml, never a name")
    words = (fact_fields.get("rules") or {}).get("external_claim_words") or []
    hit = [w for w in words if _re.search(rf"(?<!\w){_re.escape(w)}(?!\w)", text, _re.I)]
    if not hit and _FACT_WORDS.search(text):
        hit = [_FACT_WORDS.search(text).group(0)]
    if _FACTLIKE.search(text) or hit:
        raise ValueError("this reads like a fact (a number, price, date or "
                         + (f"the word '{hit[0]}'" if hit else "amount")
                         + "). Facts come only from sources; say the wish without it")
    path = Path(root) / "data" / "briefs" / f"{slug}.yaml"
    brief = load_brief(root, slug) if path.exists() else {"programme": slug}
    if brief is None:
        raise ValueError(f"{path.name} can't be read; not changed")
    entry = {"text": text, **({"scope": scope} if scope else {}),
             "provided_by": role, "provided_at": today or _date.today().isoformat(),
             # the chat line it came from (Improve with the agent): the rationale names it
             **({"feedback_id": feedback_id} if feedback_id else {})}
    brief["instructions"] = list(brief.get("instructions") or []) + [entry]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(yaml.safe_dump(brief, allow_unicode=True, sort_keys=False), encoding="utf-8")
    tmp.replace(path)
    from pipeline.decisions import append_decision
    append_decision(Path(root) / "data" / "decisions", slug, step="write",
                    subject=f"page:{request_id}" if request_id else "brief:instructions",
                    action="add_wish", reason=text, who="user",
                    evidence={"request_id": request_id, "scope": scope, "provided_by": role})
    return entry


# ---------- the default role (the user 2026-12-04: set once under System) ----------

SETTINGS_FILE = Path("data") / "workbench_settings.json"


def default_role(root: Path = ROOT) -> str:
    """The role brief facts typed in the Workbench are saved under: the user's choice under
    System, else config/briefs.yaml default_provided_by, else the first role."""
    import json
    root = Path(root)
    roles = load_roles(root / "config" / "briefs.yaml")
    try:
        chosen = json.loads((root / SETTINGS_FILE).read_text(encoding="utf-8")).get("provided_by")
    except (OSError, ValueError, AttributeError):
        chosen = None
    if chosen in roles:
        return chosen
    cfg = yaml.safe_load((root / "config" / "briefs.yaml").read_text(encoding="utf-8")) or {}
    return cfg.get("default_provided_by") if cfg.get("default_provided_by") in roles else roles[0]


def set_default_role(root: Path, role: str) -> None:
    """Under System: one of config/briefs.yaml provided_by_roles, never a person's name."""
    import json
    root = Path(root)
    if role not in load_roles(root / "config" / "briefs.yaml"):
        raise ValueError(f"{role!r} is not a role in config/briefs.yaml")
    f = root / SETTINGS_FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    try:
        cur = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cur = {}
    cur = cur if isinstance(cur, dict) else {}
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps({**cur, "provided_by": role}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)
