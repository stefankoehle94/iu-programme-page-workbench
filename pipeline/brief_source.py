"""Programme brief as a source (the user approved 2026-12-02).

data/briefs/<slug>.yaml (written by the workbench form, app/briefs.py, or by hand) becomes the
snapshot data/sources/src_brief-<slug>: one paragraph per sentence, hash and date like any page,
meta role "brief" with provided_by (a role, never a person) and provided_at. Each sentence is one
proposal, made by rule (no LLM), and then passes every fact gate. A brief is IU's own statement:
it proves only fields with authority "iu" (config/sources.yaml brief_sources = tier 1), never a
claim about the outside world. The images block is never rendered and never proof.
"""
from __future__ import annotations

import html as htmllib
import shutil
from datetime import date
from pathlib import Path

import yaml

from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
BRIEFS_DIR = ROOT / "data" / "briefs"


def _roles() -> list[str]:
    cfg = yaml.safe_load((ROOT / "config" / "briefs.yaml").read_text(encoding="utf-8")) or {}
    return list(cfg.get("provided_by_roles") or [])


def _load(slug: str, briefs_dir: Path):
    """The brief as a dict, None if there is no file, or a problem string if it is broken."""
    from pipeline.decisions import safe_slug
    path = Path(briefs_dir) / f"{safe_slug(slug)}.yaml"
    if not path.exists():
        return None
    try:
        brief = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        return f"brief: data/briefs/{slug}.yaml is not valid YAML ({str(e).splitlines()[0]})"
    if not isinstance(brief, dict):
        return "brief: the file must be a mapping (programme, provided_by, fields, ...)"
    fields = brief.get("fields") or {}
    if not isinstance(fields, dict) or any(
            not isinstance(rows or [], list) or any(not isinstance(r, dict) for r in rows or [])
            for rows in fields.values()):
        return "brief: fields must map each field to a list of {model, text} rows"
    return brief


def _sentences(brief: dict) -> list[tuple[str, str | None, str]]:
    """(field, model, text) in file order; blank rows dropped."""
    out = []
    for key, rows in (brief.get("fields") or {}).items():
        for row in rows or []:
            text = " ".join(str((row or {}).get("text") or "").split())
            if text:
                out.append((key, (row or {}).get("model") or None, text))
    return out


def brief_problems(slug: str, brief: dict, roles: list[str] | None = None) -> list[str]:
    roles = _roles() if roles is None else roles
    problems = []
    if brief.get("programme") != slug:
        problems.append(f"brief: programme {brief.get('programme')!r} is not {slug!r}")
    by = str(brief.get("provided_by") or "").strip()
    if not by:
        problems.append("brief: provided_by is missing (who at IU gave it, as a role)")
    elif by not in roles:
        problems.append(f"brief: provided_by must be a role from config/briefs.yaml, never a "
                        f"person's name ({by!r})")
    try:
        date.fromisoformat(str(brief.get("provided_at") or ""))
    except ValueError:
        problems.append("brief: provided_at must be a date like 2026-12-02")
    if not _sentences(brief):
        problems.append("brief: no sentence to quote")
    return problems


def snapshot_brief(slug: str, briefs_dir: Path = BRIEFS_DIR, sources_dir: Path | None = None,
                   roles: list[str] | None = None) -> tuple[str | None, list[str]]:
    """Write src_brief-<slug> from the brief; (None, problems) and nothing written if invalid;
    (None, []) when the programme has no brief."""
    base = Path(sources_dir or ROOT / "data" / "sources")
    old = base / f"src_brief-{slug}"
    brief = _load(slug, briefs_dir)
    if isinstance(brief, dict) and not brief.get("fields"):
        # only `instructions:` / `pages:` (an improve wish for an iu.de programme): it gives
        # no fact, so it is no brief source at all, not a refused one (Control, 2026-12-02)
        brief = None
    problems = [] if brief is None else [brief] if isinstance(brief, str) else \
        brief_problems(slug, brief, roles)
    if brief is None or problems:
        # an old snapshot of a brief that is gone or now refused must not keep proving facts
        if old.is_dir() and (old / "meta.json").exists():
            shutil.rmtree(old)
        return None, problems
    # field, model and provider are part of the page, so any change to them changes the hash
    esc = htmllib.escape
    body = "".join(f'<p data-field="{esc(k)}" data-model="{esc(m or "")}">{esc(t)}</p>'
                   for k, m, t in _sentences(brief))
    page = (f'<html><head><title>Programme brief</title><meta name="provided_by" '
            f'content="{esc(str(brief["provided_by"]).strip())}"></head><body>{body}</body></html>')
    at = str(brief["provided_at"])
    d = write_snapshot(base, f"brief://brief-{slug}", page,
                       f"{at}T00:00:00Z", 1,
                       {"role": "brief", "programme": slug,
                        "provided_by": str(brief["provided_by"]).strip(), "provided_at": at,
                        "brief_file": f"data/briefs/{slug}.yaml"})
    return d.name, []


def brief_raws(slug: str, briefs_dir: Path, source_id: str) -> list[dict]:
    """One proposal per brief sentence (value = quote = the sentence)."""
    brief = _load(slug, briefs_dir)
    if not isinstance(brief, dict):
        return []
    return [{"field": key, "value": text, "quote": text, "model": model,
             "source_id": source_id, "proposed_by": "rule:brief"}
            for key, model, text in _sentences(brief)]
