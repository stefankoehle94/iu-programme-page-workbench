"""The pages of the Workbench: ONE overview per programme (scope reduced 2026-12-02, the user).

Derived: config/programmes.yaml + data/registry/programmes.yaml (the Workbench's own, registry
split 2026-12-05) + the build report on disk. No switches, no tree (the tree registry is in tag
before-reset-2026-12-02).

  programmes(root) -> [{slug, name, degree, origin, synced, broken}]
  pages(slug, page_type=None, root) -> [entry]   (one overview entry, [] for an unknown slug)
  get(page_id, root) -> entry | None ;  children(page_id, root) -> []
entry = {id, programme, page_type, parent, scope, label, origin {kind, url}, request, switch,
         build (None = not built, else {status, score, path, built_at, rounds, report_path,
         stale, stale_reason, stale_sources}), tracking}
"""
from __future__ import annotations

from pathlib import Path

import yaml
from pipeline.util import load_yaml

ROOT = Path(__file__).resolve().parent.parent


CONFIG_FILE = "config/programmes.yaml"            # the programmes that ship with the code
USER_FILE = "data/registry/programmes.yaml"       # programmes added in the Workbench chat
_SLUG = __import__("re").compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def user_path(root) -> Path:
    """Where the Workbench's own programme list lives (tests/conftest.py redirects the
    checkout's own, so a test run never reads or writes the live list)."""
    return Path(root) / USER_FILE


def _read(path: Path) -> tuple[list[dict], str]:
    """(entries, problem). A missing file is empty; a broken one, or entries left out (no valid
    slug, a slug twice), are reported in the problem, never silently."""
    if not path.is_file():
        return [], ""
    try:
        doc = load_yaml(path)
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        return [], f"{path.name} can't be read: {type(e).__name__}"
    rows = doc.get("programmes") if isinstance(doc, dict) else None
    if rows is None:
        return [], ""
    if not isinstance(rows, list):
        return [], f"{path.name}: 'programmes' is not a list"
    good = [r for r in rows if isinstance(r, dict) and isinstance(r.get("slug"), str)
            and _SLUG.fullmatch(r["slug"])]
    slugs = [r["slug"] for r in good]
    twice = sorted({x for x in slugs if slugs.count(x) > 1})
    notes = ([f"{len(rows) - len(good)} entr{'y' if len(rows) - len(good) == 1 else 'ies'} "
              "without a valid slug left out"] if len(good) < len(rows) else []) + \
        ([f"slug listed twice: {', '.join(twice)}"] if twice else [])
    return good, (f"{path.name}: " + "; ".join(notes)) if notes else ""


def config_programmes(root=ROOT) -> list[dict]:
    """Only the shipped programmes (config/programmes.yaml): for checks about the config
    itself (e.g. source rules naming a programme), never for the list of programmes."""
    rows, problem = _read(Path(root) / CONFIG_FILE)
    if problem and not rows:
        raise ValueError(problem)
    return rows


def programme_list(root=ROOT) -> list[dict]:
    """THE programmes (registry split 2026-12-05): config/programmes.yaml plus the programmes
    added in the Workbench (data/registry/programmes.yaml). For a slug in both, the user
    entry's keys are laid over the config entry's (a short edit never drops hub_url).
    A broken config raises (as before); a broken user file is left out and reported by
    problems(). Every reader goes through here; tests/test_hygiene.py fails on any other."""
    merged: dict[str, dict] = {p["slug"]: dict(p) for p in config_programmes(root)}
    for p in _read(user_path(root))[0]:
        merged[p["slug"]] = {**merged.get(p["slug"], {}), **p}
    return list(merged.values())


def files_version(root=ROOT) -> tuple:
    """Changes whenever either programmes file changes (mtime and size; None = no file).
    A cache of anything read from the programmes keys on this, so a programme added in the
    chat is seen at once, without a restart (Control 2026-12-05)."""
    out = []
    for path in (Path(root) / CONFIG_FILE, user_path(root)):
        try:
            st = path.stat()
            out.append((st.st_mtime_ns, st.st_size))
        except OSError:
            out.append(None)
    return tuple(out)


def programme(slug: str, root=ROOT) -> dict | None:
    return next((p for p in programme_list(root) if p["slug"] == slug), None)


def problems(root=ROOT) -> list[str]:
    """What can't be read in the programme files (the Workbench says it, once)."""
    return [m for path in (Path(root) / CONFIG_FILE, user_path(root)) if (m := _read(path)[1])]


def add_user_programme(root, entry: dict) -> Path:
    """Add a programme created in the Workbench to data/registry/programmes.yaml (never the
    tracked config). Refuses a bad or taken slug and a user file that can't be read."""
    slug = str(entry.get("slug") or "")
    if not _SLUG.fullmatch(slug):
        raise ValueError(f"not a valid slug: {slug!r}")
    if programme(slug, root) is not None:
        raise ValueError(f"'{slug}' already exists")
    path = user_path(root)
    rows, problem = _read(path)
    if problem:
        raise ValueError(f"{problem}; not changed")
    return _write_user(path, [*rows, {k: v for k, v in entry.items() if v is not None}])


def copy_to_user(root, slug: str) -> Path:
    """Move-in-two-steps for a programme the chat once wrote into the tracked config: copy its
    entry into data/registry/programmes.yaml; then revert config/programmes.yaml with git."""
    entry = next((p for p in _read(Path(root) / CONFIG_FILE)[0] if p["slug"] == slug), None)
    if entry is None:
        raise ValueError(f"'{slug}' is not in {CONFIG_FILE}")
    path = user_path(root)
    rows, problem = _read(path)
    if problem:
        raise ValueError(f"{problem}; not changed")
    if any(r["slug"] == slug for r in rows):
        raise ValueError(f"'{slug}' is already in {USER_FILE}")
    return _write_user(path, [*rows, entry])


def _write_user(path: Path, rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        _write_tmp(tmp, rows)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)          # a failed write leaves nothing behind
    return path


def _write_tmp(tmp: Path, rows: list[dict]) -> None:
    tmp.write_text("# Programmes added in the Workbench (registry split 2026-12-05). Read together\n"
                   "# with config/programmes.yaml by pipeline/registry.programme_list. Local state:\n"
                   "# git ignores this file.\n"
                   + yaml.safe_dump({"programmes": rows}, allow_unicode=True, sort_keys=False),
                   encoding="utf-8")


def _programmes_cfg(root) -> list[dict]:
    return programme_list(root)


def _entry(prog: dict, root: Path) -> dict:
    from pipeline.build.command import _build_status
    from pipeline.build.request import load_page_types, make_request, request_id
    req = make_request(prog["slug"], page_types=load_page_types(root))
    rid = request_id(req)
    url = prog.get("hub_url") or None
    return {"id": rid, "programme": prog["slug"], "page_type": "overview", "parent": None,
            "scope": "", "label": prog.get("name", prog["slug"]),
            "origin": {"kind": "iu.de" if url else "request", "url": url}, "request": req,
            "switch": {"build": "on", "who": "pipeline", "at": None,
                       "reason": "the overview is always built"},
            "build": _build_status(root / "data" / "pages" / prog["slug"], root),
            "tracking": {"data-page-type": "overview", "data-request-id": rid}}


def programmes(root=ROOT) -> list[dict]:
    return [{"slug": p["slug"], "name": p.get("name", p["slug"]), "degree": p.get("degree"),
             "origin": "iu.de" if p.get("hub_url") else "request", "synced": True,
             "broken": False} for p in _programmes_cfg(root)]


def pages(slug: str, page_type: str | None = None, root=ROOT) -> list[dict]:
    root = Path(root)
    prog = next((p for p in _programmes_cfg(root) if p.get("slug") == slug), None)
    if prog is None or page_type not in (None, "overview"):
        return []
    return [_entry(prog, root)]


def get(page_id: str, root=ROOT) -> dict | None:
    slug = str(page_id or "").split("__", 1)[0]
    return next((e for e in pages(slug, root=root) if e["id"] == page_id), None)


def children(page_id: str, root=ROOT) -> list[dict]:
    """A derived registry has one overview per programme and no child pages. Kept for the
    page tree (docs: page-tree plan; tests/test_demo_programme.py)."""
    return []
