"""Page request: one page = one request (docs/HANDOVER_UPDATE_01.md §2.1; the user 2026-12-02:
one page per layer, `shape: layered | dynamic`). Rules live in config/page_types.yaml.

  load_page_types(root) -> dict
  make_request(programme, page_type, *, scope="", page_types=None, **overrides) -> dict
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
REQUEST_INPUTS = ("programme", "page_type", "shape", "scope", "goal", "study_models", "market",
                  "language", "audience_intent", "journey_stage", "entry_channel",
                  "deciding_questions", "sections", "length", "personalisation", "images",
                  "seo_target_queries")
SEGMENTS = {"programme": 0, "study_model": 1, "variant": 2}


def _yaml(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def load_page_types(root: Path = ROOT) -> dict:
    return _yaml(Path(root) / "config/page_types.yaml")


def _build_cfg(root: Path = ROOT) -> dict:
    return _yaml(Path(root) / "config/build.yaml")


def make_request(programme: str, page_type: str, *, scope: str = "",
                 page_types: dict | None = None, **overrides) -> dict:
    pt = page_types or load_page_types()
    req = copy.deepcopy(pt.get("request_defaults") or {})
    req.update(programme=programme, page_type=page_type, scope=scope,
               goal=((pt.get("page_types") or {}).get(page_type) or {}).get("goal"))
    req.update(copy.deepcopy(overrides))
    return req


def _segments(scope) -> list[str]:
    return [s for s in str(scope or "").split("/") if s]


def validate(req: dict, page_types: dict, programmes: list[dict],
             build_cfg: dict | None = None) -> list[str]:
    build_cfg = build_cfg if build_cfg is not None else _build_cfg()
    errors = [f"{k}: missing" for k in REQUEST_INPUTS if k not in req]
    slugs = {p.get("slug") for p in programmes or []}
    if "programme" in req and req["programme"] not in slugs:
        errors.append(f"programme: '{req['programme']}' is not in config/programmes.yaml")
    shapes = page_types.get("shapes") or []
    if "shape" in req and req["shape"] not in shapes:
        errors.append(f"shape: '{req['shape']}' is not one of {shapes}")
    for key, allowed in (page_types.get("inputs") or {}).items():
        if key in req and req[key] not in allowed:
            errors.append(f"{key}: '{req[key]}' is not one of {allowed}")
    ptype = (page_types.get("page_types") or {}).get(req.get("page_type"))
    if ptype and "scope" in req:
        want = SEGMENTS.get(ptype.get("scope_level"), 0)
        got = _segments(req["scope"])
        raw = str(req["scope"] or "")
        if len(got) != want or (want == 0 and raw.strip()):
            errors.append(f"scope: '{raw}' needs {want} slug segment(s) for a "
                          f"{req.get('page_type')} page ({ptype.get('scope_level')})")
    known = ({s["key"] for s in build_cfg.get("sections") or []}
             | set(page_types.get("extra_sections") or {}))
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


def next_step(req: dict, page_types: dict) -> dict:
    key = page_types["page_types"][req["page_type"]]["next_step"][req["journey_stage"]]
    step = page_types["next_steps"][key]
    return {"key": key, "label": step["label"], "href": step.get("href", "#")}


def blueprint(req: dict, page_types: dict, build_cfg: dict) -> list[dict]:
    """Sections in page-type order, minus sections.exclude, plus sections.include appended."""
    by_key = {s["key"]: s for s in build_cfg.get("sections") or []}
    extra = {k: {"key": k, **v} for k, v in (page_types.get("extra_sections") or {}).items()}
    secs = req.get("sections") or {}
    keys = list(page_types["page_types"][req["page_type"]]["sections"])
    keys += [k for k in secs.get("include") or [] if k not in keys]
    keys = [k for k in keys if k not in set(secs.get("exclude") or [])]
    return [by_key.get(k) or extra[k] for k in keys]


def load_request(path, page_types: dict | None = None,
                 programmes: list[dict] | None = None) -> dict:
    pt = page_types or load_page_types()
    progs = programmes if programmes is not None else \
        _yaml(ROOT / "config/programmes.yaml").get("programmes") or []
    raw = _yaml(Path(path))
    given = {k: v for k, v in raw.items() if k not in ("programme", "page_type", "scope")}
    req = make_request(raw.get("programme"), raw.get("page_type"), scope=raw.get("scope") or "",
                       page_types=pt, **given)
    errors = validate(req, pt, progs)
    if errors:
        raise ValueError(f"{path}: invalid page request: " + "; ".join(errors))
    return req


def _scope_slug(scope) -> str:
    return "--".join(_segments(scope))


def request_id(req: dict) -> str:
    out = f"{req['programme']}__{req['page_type']}"
    if _scope_slug(req.get("scope")):
        out += f"__{_scope_slug(req['scope'])}"
    if req.get("shape", "layered") != "layered":
        out += f"__{req['shape']}"
    return out


def output_dir(req: dict, root: Path = ROOT) -> Path:
    base = Path(root) / "data/pages" / req["programme"]
    if req.get("shape") == "dynamic":
        return base / "dynamic"
    if req["page_type"] == "overview":
        return base                                  # today's place, unchanged
    scope = _scope_slug(req.get("scope"))
    return base / req["page_type"] / scope if scope else base / req["page_type"]


# ---------- layers (steps 2–3): one request per layer, facts per scope ----------
# Field names agreed with Fact checking live here only, so a rename is one line.
LAYERS_FILE = "data/sources/layers_{slug}.json"
FACT_SCOPE = "scope"      # slash path of URL slugs: "" | "fernstudium" | "fernstudium/180-ects-de"
FACT_MODEL = "model"      # display name of the study model, e.g. "Fernstudium" (may be None)
LAYER_PAGE_TYPES = ("study_model", "variant")


def load_layers(slug: str, root: Path = ROOT) -> list[dict] | None:
    """The layers Fact checking discovered for a programme; None = discovery not run (never an
    empty list that looks like "no layers")."""
    import json
    path = Path(root) / LAYERS_FILE.format(slug=slug)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def requests_for(slug: str, layers: list[dict] | None, page_types: dict | None = None, *,
                 shape: str = "layered") -> list[dict]:
    """layered: overview, one request per study_model/variant layer (file order, each scope
    once), sea_landing. Without layers: overview + sea_landing. dynamic: one overview request."""
    pt = page_types or load_page_types()
    if shape == "dynamic":
        return [make_request(slug, "overview", page_types=pt, shape="dynamic")]
    out = [make_request(slug, "overview", page_types=pt)]
    seen = set()
    for entry in layers or []:
        layer, scope = entry.get("layer"), "/".join(_segments(entry.get("scope")))
        if layer not in LAYER_PAGE_TYPES or scope in seen:
            continue
        seen.add(scope)
        req = make_request(slug, layer, scope=scope, page_types=pt)
        req["model"] = entry.get("model")
        out.append(req)
    out.append(make_request(slug, "sea_landing", page_types=pt))
    return out


def _is_parent_or_same(parent, child) -> bool:
    p, c = _segments(parent), _segments(child)
    return c[:len(p)] == p


def facts_for_scope(facts: list[dict], scope: str, model: str | None = None) -> list[dict]:
    """Facts at this scope or a parent scope (whole slug segments), and of this study model
    (a fact or page without a model matches any). Never adds or alters a fact. The overview
    (scope "", no model) keeps every fact: it shows the facts of every study model, as today."""
    if not _segments(scope) and model is None:
        return list(facts)
    return [f for f in facts
            if _is_parent_or_same(f.get(FACT_SCOPE) or "", scope)
            and (f.get(FACT_MODEL) is None or model is None or f.get(FACT_MODEL) == model)]


# ---------- step 4: build any page type from a request with the same build and gates ----------
H1_KEYS = ("h1", "h1_with_degree", "h1_short", "h1_short_no_degree")


def adapt(req: dict, build_cfg: dict, fact_doc: dict, page_types: dict) -> tuple[dict, dict, dict]:
    """The page type's blueprint, next step and H1 templates on a copy of the build config, and
    the facts filtered to the request's scope. The build and every gate then run unchanged
    (the same gates for every page type and shape). Inputs are never changed."""
    cfg = copy.deepcopy(build_cfg)
    cfg["sections"] = copy.deepcopy(blueprint(req, page_types, build_cfg))
    step = next_step(req, page_types)
    cfg["cta"] = {"label": step["label"], "href": step["href"]}
    ptype = page_types["page_types"][req["page_type"]]
    for key in H1_KEYS:          # {model} is filled by the build from meta["model"]
        if ptype.get(key):
            cfg[key] = ptype[key]
    doc = copy.deepcopy(fact_doc)
    doc["facts"] = facts_for_scope(fact_doc.get("facts") or [], req.get("scope") or "",
                                   req.get("model"))
    meta = {"page_type": req["page_type"], "shape": req.get("shape", "layered"),
            "scope": req.get("scope") or "", "model": req.get("model"),
            "request_id": request_id(req), "next_step": step["key"]}
    return cfg, doc, meta
