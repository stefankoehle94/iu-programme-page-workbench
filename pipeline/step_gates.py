"""Step gates (the user 2026-12-04): after each create step before Write, one coded check
"is this good enough?". Each gate returns {ok, missing, reason, retry}:
  missing  what is not good enough (source ids, fact fields, ...): a re-run targets only these
  retry    whether running the step again can change the result (a fetch, a research), or not
           (the same inputs give the same keyword plan): then there is no re-run.
pipeline/create.py runs the gates; config/settings.yaml step_gates.tries says how often.
NO GATE STOPS THE RUN (the user 2026-12-07: every build reaches Write and the check loop): a
gate that is still not ok after its re-runs becomes an issue card (the page's one issue list:
resolve it or accept it with a reason). The checks that need the missing input show "not run".

research  the hub page is saved intact, or the programme has brief facts. Recorded only
          (config step_gates.record_only): a programme needs no iu.de page (the user
          2026-12-04); what is then missing, Facts asks for
facts     every top fact (config/settings.yaml top_facts, per degree, plus top_facts_if_present
          when the programme has such a fact) has a usable fact or a gap the user accepted
images    the picture manifest was written. Slots are not listed here: an empty slot with a
          logged reason is allowed (spec §5), and the slot list belongs to pipeline/images
seo       the keyword plan exists and has a primary keyword
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml
from pipeline.util import load_yaml, read_yaml

ROOT = Path(__file__).resolve().parent.parent


def _result(missing: list, reason: str, retry: bool, warnings: list | None = None) -> dict:
    return {"ok": not missing and not reason, "missing": list(missing), "reason": reason,
            "retry": retry, "warnings": list(warnings or [])}


def _yaml(root: Path, name: str) -> dict:
    return load_yaml(Path(root) / "config" / name)


def research_gate(slug: str, root: Path = ROOT) -> dict:
    """The programme's hub page (by its hub_url in config/programmes.yaml, or role hub) must be
    saved intact: the facts come from it. Other broken pages of the programme are warnings."""
    from pipeline import registry
    from pipeline.fetch import verify_snapshot
    prog = registry.programme(slug, root) or {}
    hub_url = prog.get("hub_url")
    broken_hub, broken_other, hub = [], [], False
    base = Path(root) / "data" / "sources"
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        meta = d / "meta.json"
        try:
            m = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else None
        except ValueError:
            m = None
        if not isinstance(m, dict):
            continue
        is_hub = bool(hub_url) and m.get("url") == hub_url or \
            (m.get("programme") == slug and m.get("role") == "hub")
        if not is_hub and m.get("programme") != slug:
            continue
        if verify_snapshot(d):
            (broken_hub if is_hub else broken_other).append(d.name)
        elif is_hub:
            hub = True
    if hub or _brief_fields(slug, root):
        return _result([], "", False, broken_other)
    # never a reason to stop on its own (the user 2026-12-04: "We should not need an existing
    # page to create a new one"): Facts then asks for what is missing
    return _result(broken_hub, "no iu.de page and no brief facts yet", False, broken_other)


def _brief_fields(slug: str, root: Path) -> list[str]:
    """Fields the programme's brief (data/briefs/<slug>.yaml) states, in the user's words."""
    try:
        b = read_yaml(Path(root) / "data" / "briefs" / f"{slug}.yaml")
    except (OSError, yaml.YAMLError):
        return []
    fields = b.get("fields") if isinstance(b, dict) else None
    return [k for k, v in (fields or {}).items() if v] if isinstance(fields, dict) else []


def facts_gate(slug: str, root: Path = ROOT) -> dict:
    from pipeline.build.inputs import usable_facts
    from pipeline.build.loop import accepted_gaps, with_present     # the loop's own rule
    from pipeline.decisions import load_decisions
    from pipeline.facts import load_fields, top_facts_for
    root = Path(root)
    try:
        doc = json.loads((root / "data" / "facts" / f"{slug}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}                 # no facts at all (no page, no brief): every top fact is missing
    from pipeline import registry
    prog = registry.programme(slug, root) or {}
    top = top_facts_for(_yaml(root, "settings.yaml").get("top_facts") or [],
                        prog.get("degree") or "", load_fields())
    doc = doc if isinstance(doc, dict) else {}
    # top_facts_if_present (Build B1, 2026-12-04): a top fact only when the programme's facts
    # contain that field at all (any status); a programme without it isn't failed for it
    seen = {f.get("field") for f in doc.get("facts") or [] if isinstance(f, dict)}
    top = with_present(top, _yaml(root, "settings.yaml").get("top_facts_if_present"), seen) or []
    allowed = set(_yaml(root, "build.yaml").get("allowed_statuses") or [])
    have = {f.get("field") for f in usable_facts(doc, allowed)}
    gaps = [k for k in top if k not in have]
    decisions = load_decisions(root / "data" / "decisions", slug) if gaps else []
    accepted = {a["field"] for a in accepted_gaps(decisions, slug, gaps)}
    missing = [k for k in gaps if k not in accepted]
    return _result(missing, f"top fact(s) missing: {', '.join(missing)}" if missing else "", True)


def images_gate(slug: str, root: Path = ROOT) -> dict:
    from pipeline.images.reuse import images_dir
    f = images_dir(root) / slug / "manifest.json"
    try:
        ok = isinstance(json.loads(f.read_text(encoding="utf-8")), dict)
    except (OSError, ValueError):
        ok = False
    return _result([], "" if ok else "no picture manifest was written", False)


def keywords_gate(slug: str, root: Path = ROOT) -> dict:
    f = Path(root) / "data" / "keywords" / f"{slug}.json"
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _result([], "no keyword plan was written", False)
    kws = doc.get("keywords") if isinstance(doc, dict) else None
    if not isinstance(kws, list) or not kws:
        return _result([], "the keyword plan is empty", False)
    if not any(isinstance(k, dict) and k.get("priority") == "primary" for k in kws):
        return _result([], "the keyword plan has no primary keyword", False)
    return _result([], "", False)


CHECKS = {"research": research_gate, "facts": facts_gate, "images": images_gate,
          "seo": keywords_gate}


def gates_for(root: Path = ROOT) -> dict:
    """{step: {"check": fn(slug, root), "tries": n, "issue": bool}} from config/settings.yaml
    step_gates. No gate stops the run. issue: a gate still not ok raises an issue card; a
    record_only gate (research) is only recorded."""
    cfg = _yaml(root, "settings.yaml").get("step_gates") or {}
    tries, quiet = cfg.get("tries") or {}, set(cfg.get("record_only") or [])
    return {step: {"check": (lambda fn: lambda slug, r=Path(root): fn(slug, r))(fn),
                   "tries": int(tries.get(step, 0)), "issue": step not in quiet}
            for step, fn in CHECKS.items()}


def missing_fact_fields(keys: list[str], root: Path = ROOT) -> list[dict]:
    """The missing-facts card's rows: key, label, authority and the question to ask
    (config/briefs.yaml questions; else the field's label as a question)."""
    from pipeline.facts import load_fields
    by_key = {f["key"]: f for f in load_fields()}
    asks = _yaml(root, "briefs.yaml").get("questions") or {}
    out = []
    for k in keys:
        f = by_key.get(k) or {}
        label = str(f.get("label") or k)
        out.append({"key": k, "label": label, "authority": f.get("authority") or "iu",
                    "question": str(asks.get(k) or f"{label}?")})
    return out
