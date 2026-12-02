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
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
REQUEST_INPUTS = ("programme", "page_type", "shape", "scope", "goal", "study_models", "market",
                  "language", "audience_intent", "journey_stage", "entry_channel",
                  "deciding_questions", "sections", "length", "personalisation", "images",
                  "seo_target_queries")
SEGMENTS = {"programme": 0, "study_model": 1, "variant": 2}
SEGMENT = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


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


EXTRA_KEYS = ("model", "label")    # besides REQUEST_INPUTS; never part of the request id


def validate(req: dict, page_types: dict, programmes: list[dict],
             build_cfg: dict | None = None) -> list[str]:
    build_cfg = build_cfg if build_cfg is not None else _build_cfg()
    errors = [f"{k}: missing" for k in REQUEST_INPUTS if k not in req]
    errors += [f"{k}: unknown input (allowed: {', '.join(REQUEST_INPUTS)}, model, label)"
               for k in req if k not in REQUEST_INPUTS and k not in EXTRA_KEYS]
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
    if ptype and ptype.get("scope_level") in ("study_model", "variant"):
        m = req.get("model")
        if not isinstance(m, str) or not m.strip():
            errors.append(f"model: a {req.get('page_type')} page needs its study model's name")
    raw_scope = str(req.get("scope") or "")
    if raw_scope and not all(SEGMENT.fullmatch(seg) for seg in raw_scope.split("/")):
        errors.append(f"scope: '{raw_scope}' must be lowercase URL slugs (a-z, 0-9, single "
                      "hyphens) joined by '/'")
    if req.get("shape") == "dynamic" and (req.get("page_type") != "overview" or raw_scope):
        errors.append("shape: a dynamic page is one overview page per programme (scope '')")
    if ptype and "scope" in req:
        want = SEGMENTS.get(ptype.get("scope_level"), 0)
        got = _segments(req["scope"])
        raw = str(req["scope"] or "")
        # a variant is any sub-page below a study model, at any depth (the user: "its a page
        # tree"; Control STEP 2 2026-12-02: add a sub-page under ANY page)
        deep = ptype.get("scope_level") == "variant"
        if (len(got) < want if deep else len(got) != want) or (want == 0 and raw.strip()):
            errors.append(f"scope: '{raw}' needs {'at least ' if deep else ''}{want} slug "
                          f"segment(s) for a {req.get('page_type')} page "
                          f"({ptype.get('scope_level')})")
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
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: a page request must be a mapping of inputs, "
                         f"got {type(raw).__name__}")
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
BRIEF_FILE = "data/briefs/{slug}.yaml"         # `pages:` = the tree for a programme without iu.de pages
FACT_SCOPE = "scope"      # slash path of URL slugs: "" | "fernstudium" | "fernstudium/180-ects-de"
FACT_MODEL = "model"      # display name of the study model, e.g. "Fernstudium" (may be None)
LAYER_PAGE_TYPES = ("study_model", "variant")


def load_layers(slug: str, root: Path = ROOT) -> list[dict] | None:
    """The layers Fact checking discovered for a programme; None = discovery not run (never an
    empty list that looks like "no layers")."""
    import json
    path = Path(root) / LAYERS_FILE.format(slug=slug)
    if path.is_file():                      # iu.de pages exist: the discovered tree wins
        return json.loads(path.read_text(encoding="utf-8"))
    brief = Path(root) / BRIEF_FILE.format(slug=slug)
    if not brief.is_file():
        return None
    pages = (_yaml(brief) or {}).get("pages")
    if pages is None:                       # no tree in the intake: not run, never guessed
        return None
    if not isinstance(pages, list) or not all(isinstance(p, dict) for p in pages):
        raise ValueError(f"{brief}: `pages` must be a list of {{layer, scope, model}} entries "
                         "(docs/intake_pages_contract.md)")
    return pages


def requests_for(slug: str, layers: list[dict] | None, page_types: dict | None = None, *,
                 shape: str = "layered", selection: dict | None = None) -> list[dict]:
    """layered: overview, one request per study_model/variant layer (file order, each scope
    once), sea_landing. Without layers: overview + sea_landing. dynamic: one overview request."""
    pt = page_types or load_page_types()
    if shape == "dynamic":
        return [make_request(slug, "overview", page_types=pt, shape="dynamic")]
    out = [make_request(slug, "overview", page_types=pt)]
    # a variant without a model takes its parent study model's (same first scope segment)
    parent_model = {_segments(e.get("scope"))[0]: e.get("model") for e in layers or []
                    if e.get("layer") == "study_model" and _segments(e.get("scope"))}
    seen = set()
    for entry in layers or []:
        layer, scope = entry.get("layer"), "/".join(_segments(entry.get("scope")))
        if layer not in _layer_pages(pt) or scope in seen:
            continue
        seen.add(scope)
        req = make_request(slug, layer, scope=scope, page_types=pt)
        req["model"] = entry.get("model") or (parent_model.get(_segments(scope)[0])
                                               if layer == "variant" and scope else None)
        if layer == "variant":     # the H1 names the variant (real tree run 2026-12-02)
            label = str(entry.get("label") or "").strip()
            req["label"] = label or (_segments(scope)[-1].replace("-", " ") if scope else "")
        out.append(req)
    for extra in pt.get("extra_pages") or []:       # e.g. sea_landing (deferred)
        out.append(make_request(slug, extra, page_types=pt))
    if selection is not None:      # the user's per-page switches: only pages switched on
        from pipeline.page_selection import state
        out = [r for r in out if state(selection, r["page_type"], r["scope"]) == "on"]
    return out


def links_for(requests: list[dict], programme_name: str) -> dict[str, list[dict]]:
    """Links between the pages of one tree: overview → study models; study model → overview,
    its variants, its sibling study models; variant → its study model, the overview. href is
    the relative path between the pages' folders."""
    import os
    by_type: dict[str, list[dict]] = {}
    for r in requests:
        by_type.setdefault(r["page_type"], []).append(r)
    overview = next(iter(by_type.get("overview") or []), None)
    models = by_type.get("study_model") or []
    variants = by_type.get("variant") or []

    def label(r):
        if r["page_type"] == "overview":
            return programme_name
        if r["page_type"] == "study_model":
            return r.get("model") or r["scope"]
        return f"{r.get('model')}: " + _segments(r["scope"])[-1].replace("-", " ")

    def first(r):
        return (_segments(r.get("scope")) or [""])[0]

    out = {}
    for r in requests:
        if r["page_type"] == "overview":
            targets = list(models)
        elif r["page_type"] == "study_model":
            targets = ([overview] if overview else []) \
                + [v for v in variants if first(v) == first(r)] \
                + [m for m in models if m is not r]
        elif r["page_type"] == "variant":
            targets = [m for m in models if first(m) == first(r)] + ([overview] if overview else [])
        else:
            targets = [overview] if overview else []
        src = output_dir(r, Path("/"))
        links = []
        for t in targets:
            if t is r or request_id(t) == request_id(r):
                continue
            href = os.path.relpath(output_dir(t, Path("/")) / "default.html", src)
            links.append({"target": request_id(t), "label": label(t),
                          "href": Path(href).as_posix()})
        out[request_id(r)] = links
    return out


def _layer_pages(page_types: dict) -> list[str]:
    """Page types that get one page per layer; a missing key = study models only (the user's
    decision 2026-12-02)."""
    return [t for t in page_types.get("layer_pages", ["study_model"]) if t in LAYER_PAGE_TYPES]


def _is_parent_or_same(parent, child) -> bool:
    p, c = _segments(parent), _segments(child)
    return c[:len(p)] == p


def facts_for_scope(facts: list[dict], scope: str, model: str | None = None, *,
                    children: bool = False) -> list[dict]:
    """Facts at this scope or a parent scope (whole slug segments; with children=True also
    child scopes). The scope decides: the model filter applies only to programme-wide facts
    (scope ""), so a variant keeps its own facts even when their model names a time model
    ("Fernstudium Vollzeit" on a "Fernstudium" page; real tree run 2026-12-02). Siblings never.
    Never adds or alters a fact. The overview (scope "", no model) keeps every fact."""
    if not _segments(scope) and model is None:
        return list(facts)
    if model is None:     # only the overview may take every model's facts
        raise ValueError(f"facts_for_scope: a layer page (scope '{scope}') needs its model")
    def keep(f):
        fs = f.get(FACT_SCOPE) or ""
        if not _segments(fs):          # programme-wide: only this page's model (or none)
            return f.get(FACT_MODEL) is None or f.get(FACT_MODEL) == model
        return _is_parent_or_same(fs, scope) or (children and _is_parent_or_same(scope, fs))
    return [f for f in facts if keep(f)]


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
    # variants without their own page show on their study-model page (the user 2026-12-02)
    children = req["page_type"] == "study_model" and "variant" not in _layer_pages(page_types)
    doc["facts"] = facts_for_scope(fact_doc.get("facts") or [], req.get("scope") or "",
                                   req.get("model"), children=children)
    if req.get("model") and doc.get("model_gaps"):      # this page's model only
        doc["model_gaps"] = [g for g in doc["model_gaps"]
                             if not g.get("model") or g.get("model") == req["model"]]
    meta = {"page_type": req["page_type"], "shape": req.get("shape", "layered"),
            "scope": req.get("scope") or "", "model": req.get("model"),
            "request_id": request_id(req), "next_step": step["key"],
            **({"label": req["label"]} if req.get("label") else {})}
    return cfg, doc, meta
