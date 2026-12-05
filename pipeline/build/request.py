"""Page request: the inputs of a programme's overview page (docs/HANDOVER_UPDATE_01.md §2.1).
Scope reduced 2026-12-02 (the user): ONE page per programme, the overview (Übersicht). Study
model / variant pages, SEA landing pages and the dynamic shape are gone (tag
before-reset-2026-12-02 has them). Rules live in config/page_types.yaml.

  load_page_types(root) -> dict
  make_request(programme, page_type="overview", *, page_types=None, **overrides) -> dict
  validate(req, page_types, programmes) -> [error, …]   (empty = valid)
  next_step(req, page_types) -> {key, label, href}
  blueprint(req, page_types, build_cfg) -> [section dict, …]
  load_request(path, page_types=None, programmes=None) -> dict   (ValueError when invalid)
  request_id(req) -> str ; output_dir(req, root) -> Path
"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PAGE_TYPE = "overview"
REQUEST_INPUTS = ("programme", "page_type", "goal", "study_models", "market",
                  "language", "audience_intent", "journey_stage", "entry_channel",
                  "deciding_questions", "sections", "length", "personalisation", "images",
                  "seo_target_queries")


def _yaml(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def load_page_types(root: Path = ROOT) -> dict:
    p = Path(root) / "config/page_types.yaml"
    return _yaml(p if p.is_file() else ROOT / "config/page_types.yaml")


def _build_cfg(root: Path = ROOT) -> dict:
    return _yaml(Path(root) / "config/build.yaml")


def make_request(programme: str, page_type: str = PAGE_TYPE, *,
                 page_types: dict | None = None, **overrides) -> dict:
    pt = page_types or load_page_types()
    req = copy.deepcopy(pt.get("request_defaults") or {})
    req.update(programme=programme, page_type=page_type,
               goal=((pt.get("page_types") or {}).get(page_type) or {}).get("goal"))
    req.update(copy.deepcopy(overrides))
    return req


def validate(req: dict, page_types: dict, programmes: list[dict],
             build_cfg: dict | None = None) -> list[str]:
    build_cfg = build_cfg if build_cfg is not None else _build_cfg()
    errors = [f"{k}: missing" for k in REQUEST_INPUTS if k not in req]
    errors += [f"{k}: unknown input (allowed: {', '.join(REQUEST_INPUTS)})"
               for k in req if k not in REQUEST_INPUTS]
    slugs = {p.get("slug") for p in programmes or []}
    if "programme" in req and req["programme"] not in slugs:
        errors.append(f"programme: '{req['programme']}' is not in config/programmes.yaml")
    if "page_type" in req and req["page_type"] not in (page_types.get("page_types") or {}):
        errors.append(f"page_type: '{req['page_type']}' is not one of "
                      f"{sorted(page_types.get('page_types') or {})}")
    for key, allowed in (page_types.get("inputs") or {}).items():
        if key in req and req[key] not in allowed:
            errors.append(f"{key}: '{req[key]}' is not one of {allowed}")
    known = {s["key"] for s in build_cfg.get("sections") or []}
    secs = req.get("sections") or {}
    if "sections" in req:
        if not isinstance(secs, dict):
            errors.append("sections: must be {include: [...], exclude: [...]}")
        else:
            for part in ("include", "exclude"):
                for key in secs.get(part) or []:
                    if key not in known:
                        errors.append(f"sections.{part}: unknown section '{key}'")
    questions = {s["key"] for s in build_cfg.get("sections") or [] if s.get("question")}
    for q in req.get("deciding_questions") or []:
        if q not in questions:
            errors.append(f"deciding_questions: '{q}' is not a deciding-question section")
    return errors


# kept for docs/HANDOVER_UPDATE_01.md §2.1: the page-request API (CTA per journey stage)
def next_step(req: dict, page_types: dict) -> dict:
    key = page_types["page_types"][req["page_type"]]["next_step"][req["journey_stage"]]
    step = page_types["next_steps"][key]
    return {"key": key, "label": step["label"], "href": step.get("href", "#")}


# kept for docs/HANDOVER_UPDATE_01.md §2.1 / docs/page_blueprint.md: the page-type blueprint
def blueprint(req: dict, page_types: dict, build_cfg: dict) -> list[dict]:
    """Sections in page-type order, minus sections.exclude, plus sections.include appended."""
    by_key = {s["key"]: s for s in build_cfg.get("sections") or []}
    secs = req.get("sections") or {}
    keys = list(page_types["page_types"][req["page_type"]]["sections"])
    keys += [k for k in secs.get("include") or [] if k not in keys]
    keys = [k for k in keys if k not in set(secs.get("exclude") or [])]
    return [by_key[k] for k in keys]


# kept for docs/HANDOVER_UPDATE_01.md §2.1: a saved page request, validated
def load_request(path, page_types: dict | None = None,
                 programmes: list[dict] | None = None) -> dict:
    pt = page_types or load_page_types()
    progs = programmes if programmes is not None else \
        _yaml(ROOT / "config/programmes.yaml").get("programmes") or []
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: a page request must be a mapping of inputs, "
                         f"got {type(raw).__name__}")
    given = {k: v for k, v in raw.items() if k not in ("programme", "page_type")}
    req = make_request(raw.get("programme"), raw.get("page_type") or PAGE_TYPE,
                       page_types=pt, **given)
    errors = validate(req, pt, progs)
    if errors:
        raise ValueError(f"{path}: invalid page request: " + "; ".join(errors))
    return req


def request_id(req: dict) -> str:
    return f"{req['programme']}__{req['page_type']}"


def output_dir(req: dict, root: Path = ROOT) -> Path:
    return Path(root) / "data/pages" / req["programme"]
