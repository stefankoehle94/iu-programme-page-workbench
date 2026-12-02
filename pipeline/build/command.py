"""`python -m pipeline.run build --programme X`: load inputs, run the loop, write the page.

Writes data/pages/<slug>/default.html, page.json and report.json. The report records which
inputs (by hash) and which models made the page, so a run can be traced and repeated.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from pipeline.build.inputs import load_build_config
from pipeline.build.loop import build_page
from pipeline.build.rationale import build_rationale, check_rationale, write_rationale
from pipeline.checks.text import status, to_report
from pipeline.decisions import append_decision, load_decisions

ROOT = Path(__file__).resolve().parents[2]
INPUT_FILES = ["config/build.yaml", "config/settings.yaml", "config/models.yaml",
               "config/text_rules.yaml", "config/sources.yaml", "config/fact_fields.yaml",
               "docs/glossary.yaml", "prompts/writer.md", "prompts/judge.md",
               "prompts/reviser.md", "templates/programme.html.j2", "templates/page.css"]


def _yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _sha(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.exists() else None


def source_info(sources_dir: Path) -> dict:
    """source_id → its meta.json (url, fetched_at, …)."""
    return {meta.parent.name: json.loads(meta.read_text(encoding="utf-8"))
            for meta in sorted(sources_dir.glob("*/meta.json"))}


def source_urls(sources_dir: Path) -> dict:
    return {sid: m["url"] for sid, m in source_info(sources_dir).items() if m.get("url")}


def _plain(o):
    return asdict(o) if is_dataclass(o) else str(o)


def _log_diagnoses(slug: str, report: dict, root: Path, request_id: str = "") -> None:
    """One decision per round with a diagnosis (step write, action diagnose, who pipeline):
    what lost points and the targeted fix the reviser got (diagnose loop, 2026-12-02).
    evidence.request_id names the page; the same diagnosis is logged once per page."""
    base = root / "data" / "decisions"
    last = {d["subject"]: d["reason"] for d in load_decisions(base, slug)
            if d.get("action") == "diagnose"
            and (d.get("evidence") or {}).get("request_id", "") == request_id}   # later win
    for rnd in report.get("rounds") or []:
        items = rnd.get("diagnosis") or []
        if not items:
            continue
        reason = " ".join(" | ".join(f"{i['name']}: {i['cause']}" for i in items).split())
        if last.get(f"round {rnd['round']}") == reason:
            continue                     # same diagnosis as the last build logged: no new line
        append_decision(root / "data" / "decisions", slug, step="write",
                        subject=f"round {rnd['round']}", action="diagnose",
                        reason=reason, evidence={"items": items, "request_id": request_id},
                        who="pipeline")


def _rationale(slug, report, page, fact_doc, keyword_map, root, settings, out) -> None:
    """'Why this page' (rationale.json + .md), also for an exception. Its guard's result goes
    into the rationale's checks and into report["rationale_check"]."""
    decisions = load_decisions(root / "data" / "decisions", slug)
    build_cfg = load_build_config(root / "config/build.yaml")
    r = build_rationale(slug, report, page, fact_doc, keyword_map, decisions, build_cfg, settings)
    inputs_text = "\n".join(json.dumps(x, ensure_ascii=False, sort_keys=True, default=str)
                            for x in (report, page, fact_doc, keyword_map, decisions,
                                      build_cfg, settings))
    check = check_rationale(r, inputs_text)
    why = check.checked if check.passed else "; ".join(check.issues)
    r["checks"] = list(r["checks"]) + [{"name": "rationale", "status": status(check), "why": why}]
    write_rationale(out, r)
    report["rationale_check"] = to_report(check)


def _page_types(root: Path) -> dict:
    from pipeline.build.request import load_page_types
    return load_page_types(root if (root / "config/page_types.yaml").is_file() else ROOT)


def build(slug: str, runner, *, root: Path = ROOT, request: dict | None = None,
          links: list[dict] | None = None, link_targets: list[str] | None = None
          ) -> tuple[int, str]:
    """Returns (exit code, one-line summary). 0 = auto_released, 1 = exception, 2 = bad input.
    request None = today's overview page in data/pages/<slug>/; a page request (pipeline/build/
    request.py) builds that page type from the facts of its scope, with the same gates."""
    from pipeline.build.request import adapt, make_request, output_dir
    programmes = {p["slug"]: p for p in _yaml(root / "config/programmes.yaml")["programmes"]}
    if slug not in programmes:
        return 2, f"Unknown programme: {slug}"
    facts_path = root / "data" / "facts" / f"{slug}.json"
    if not facts_path.exists():
        return 2, f"No fact file {facts_path.relative_to(root)}: run `facts --programme {slug}` first"
    fact_doc = json.loads(facts_path.read_text(encoding="utf-8"))
    settings = _yaml(root / "config/settings.yaml")
    agents = _yaml(root / "config/models.yaml")["agents"]
    models = {k: agents[k] for k in ("writer", "judge", "reviser")}
    kw_path = root / "data" / "keywords" / f"{slug}.json"
    keyword_map = json.loads(kw_path.read_text(encoding="utf-8")) if kw_path.exists() else None
    if not isinstance(keyword_map, dict):        # other files in data/keywords are lists
        keyword_map = None
    decisions = load_decisions(root / "data" / "decisions", slug)
    build_cfg = load_build_config(root / "config/build.yaml")
    page_types = _page_types(root)
    meta, build_doc = None, fact_doc
    if request is not None:
        build_cfg, build_doc, meta = adapt(request, build_cfg, fact_doc, page_types)
        build_cfg["page_meta"] = meta
    if links:
        build_cfg["page_links"] = links
    if link_targets is not None:
        build_cfg["page_link_targets"] = list(link_targets)
    req = request if request is not None else make_request(slug, "overview",
                                                           page_types=page_types)
    result = build_page(programmes[slug], build_doc, runner, settings=settings,
                        decisions=decisions,
                        build_cfg=build_cfg, models=models,
                        source_urls=source_urls(root / "data" / "sources"),
                        source_info=source_info(root / "data" / "sources"),
                        keyword_map=keyword_map,
                        sources_cfg=_yaml(root / "config/sources.yaml"))
    report = {**result["report"], "status": result["status"],
              "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "inputs": {"facts": {"path": str(facts_path.relative_to(root)),
                                   "sha256": _sha(facts_path)},
                         **{p: _sha(root / p) for p in INPUT_FILES}},
              "request": req, **({"meta": meta} if meta else {})}
    out = output_dir(request, root) if request is not None else root / "data" / "pages" / slug
    out.mkdir(parents=True, exist_ok=True)
    for name in ("default.html", "page.json"):
        (out / name).unlink(missing_ok=True)      # never leave an older page next to a new report
    if result["page"] is not None:
        (out / "default.html").write_text(result["html"], encoding="utf-8")
        (out / "page.json").write_text(json.dumps(result["page"], ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    # Plain data, exactly as written to report.json (nothing reads result["report"] after this).
    # A failing rationale check flags the explanation, it doesn't block the page (spec).
    report = json.loads(json.dumps(report, default=_plain))
    from pipeline.build.request import request_id as _request_id
    _log_diagnoses(slug, report, root, _request_id(req))   # before the rationale (it lists them)
    # the rationale explains the page from the facts the page was built from (its scope)
    _rationale(slug, report, result["page"], build_doc, keyword_map, root, settings, out)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                default=_plain), encoding="utf-8")
    rounds = report["rounds"]
    # the round that decided: the released one, else the kept one, else the last
    n = report.get("passed_round") or report.get("kept_round") or len(rounds)
    last = rounds[n - 1] if rounds else None
    summary = (f"{slug}: {result['status']} · round {n} of {len(rounds)} · "
               + (f"score {last['score']['total']} · failed gates {last['failed'] or 'none'} · "
                  if last else "")
               + f"usable facts {report['usable_facts']} · gaps {len(report['gaps'])}"
               + (f" · {report['reason']}" if report.get("reason") else ""))
    return (0 if result["status"] == "auto_released" else 1), summary


NO_TREE = "layer pages not run: no page tree (no layers file and no pages in the brief)"


def build_tree(slug: str, runner, *, root: Path = ROOT) -> list[dict]:
    """The whole page tree of a programme (the user 2026-12-02): one page per page of the tree
    (data/sources/layers_<slug>.json, else the brief's `pages:`), cross-linked, each built with
    the same gates. The overview goes to data/pages/<slug>/. No tree → the overview only, and
    the result says the layer pages were not run. An invalid entry or a crash on one page is an
    error row; the other pages are still built. Afterwards every page's links are checked
    against the pages that exist (row "broken_links")."""
    from pipeline.build.request import (links_for, load_layers, output_dir, request_id,
                                        requests_for, validate)
    programmes = _yaml(root / "config/programmes.yaml")["programmes"]
    name = next((p.get("name", slug) for p in programmes if p["slug"] == slug), slug)
    page_types = _page_types(root)
    layers = load_layers(slug, root)
    reqs = requests_for(slug, layers, page_types)
    links = links_for(reqs, name)
    targets = [request_id(r) for r in reqs]
    out = []
    for req in reqs:
        rid = request_id(req)
        row = {"request_id": rid, "page_type": req["page_type"], "scope": req["scope"],
               "code": None, "summary": ""}
        errors = validate(req, page_types, programmes)
        if errors:
            row.update(summary=f"{rid}: not built (invalid page request)", error="; ".join(errors))
            out.append(row)
            continue
        overview = req["page_type"] == "overview" and req.get("shape", "layered") == "layered"
        try:
            code, summary = build(slug, runner, root=root, request=None if overview else req,
                                  links=links.get(rid), link_targets=targets)
            row.update(code=code, summary=summary)
        except Exception as e:     # noqa: BLE001 - one page must not stop the others
            row.update(summary=f"{rid}: crashed", error=f"{type(e).__name__}: {e}"[:300])
        out.append(row)
    by_id = {request_id(r): r for r in reqs}
    for row in out:                # a link to a page that wasn't written is reported
        req = by_id.get(row["request_id"])
        if req is None or row.get("error"):
            continue
        base = output_dir(req, root)
        dead = [l["href"] for l in links.get(row["request_id"]) or []
                if not (base / l["href"]).resolve().is_file()]
        if dead:
            row["broken_links"] = dead
    if layers is None:
        out.append({"request_id": None, "page_type": None, "scope": None, "code": None,
                    "summary": NO_TREE})
    write_tree_index(slug, root=root)
    return out


def write_tree_index(slug: str, *, root: Path = ROOT) -> dict:
    """data/pages/<slug>/tree.json: every page of the programme's tree in order, for the
    Workbench (request_id, page_type, scope, model, label, path, status, score, built).
    Read from the reports on disk; a page without a report is "not built", never a score."""
    from pipeline.build.request import load_layers, output_dir, request_id, requests_for
    programmes = _yaml(root / "config/programmes.yaml")["programmes"]
    name = next((p.get("name", slug) for p in programmes if p["slug"] == slug), slug)
    layers = load_layers(slug, root)
    labels = {"/".join(x for x in str(e.get("scope") or "").split("/") if x): e.get("label")
              for e in layers or []}
    pages = []
    for req in requests_for(slug, layers, _page_types(root)):
        overview = req["page_type"] == "overview" and req.get("shape", "layered") == "layered"
        folder = root / "data" / "pages" / slug if overview else output_dir(req, root)
        rep_path, html = folder / "report.json", folder / "default.html"
        rep = json.loads(rep_path.read_text(encoding="utf-8")) if rep_path.is_file() else None
        built = rep is not None and html.is_file()
        score = None
        if built and rep.get("rounds"):
            n = rep.get("passed_round") or rep.get("kept_round") or len(rep["rounds"])
            score = rep["rounds"][n - 1]["score"]["total"]
        scope = req["scope"]
        label = labels.get(scope) or (name if overview else (req.get("model") or scope))
        pages.append({"request_id": request_id(req), "page_type": req["page_type"],
                      "scope": scope, "model": req.get("model"), "label": label,
                      "path": str(html.relative_to(root)), "built": built,
                      "status": rep.get("status") if built else "not built", "score": score})
    index = {"programme": slug, "pages": pages,
             "layer_pages": NO_TREE.replace("layer pages not run", "not run") if layers is None
             else "built from " + ("the layers file" if (root / f"data/sources/layers_{slug}.json")
                                   .is_file() else "the brief's pages")}
    out = root / "data" / "pages" / slug
    out.mkdir(parents=True, exist_ok=True)
    (out / "tree.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
    return index
