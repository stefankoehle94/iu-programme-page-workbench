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


def source_hash(root: Path, source_id: str) -> str | None:
    """sha256 of a source's saved text (text.txt, else snapshot.html); None when missing."""
    d = root / "data" / "sources" / source_id
    for name in ("text.txt", "snapshot.html"):
        if (d / name).is_file():
            return hashlib.sha256((d / name).read_bytes()).hexdigest()
    return None


def _page_types(root: Path) -> dict:
    from pipeline.build.request import load_page_types
    return load_page_types(root if (root / "config/page_types.yaml").is_file() else ROOT)


def build(slug: str, runner, *, root: Path = ROOT, request: dict | None = None,
          links: list[dict] | None = None, link_targets: list[str] | None = None,
          revise_from: dict | None = None, max_rounds: int | None = None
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
    if max_rounds is not None:
        settings = {**settings, "max_rounds": max_rounds}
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
                        sources_cfg=_yaml(root / "config/sources.yaml"),
                        revise_from=revise_from)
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
    # the sources this page's facts cite, as they were at build time (stale check, tree.json)
    cited = sorted({f.get("source_id") for t in report.get("trace") or []
                    for f in t.get("facts") or [] if isinstance(f, dict) and f.get("source_id")})
    report["source_hashes"] = {sid: h for sid in cited if (h := source_hash(root, sid))}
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
    who = slug if request is None else _request_id(req)
    summary = (f"{who}: {result['status']} · round {n} of {len(rounds)} · "
               + (f"score {last['score']['total']} · failed gates {last['failed'] or 'none'} · "
                  if last else "")
               + f"usable facts {report['usable_facts']} · gaps {len(report['gaps'])}"
               + (f" · {report['reason']}" if report.get("reason") else ""))
    return (0 if result["status"] == "auto_released" else 1), summary


NO_TREE = "layer pages not run: no page tree (no layers file and no pages in the brief)"


def _log_built(slug: str, req: dict, rid: str, overview: bool, root: Path) -> None:
    """One decision per tree page and build, naming the page (Workbench agent monitor)."""
    from pipeline.build.request import output_dir
    folder = root / "data" / "pages" / slug if overview else output_dir(req, root)
    rp = folder / "report.json"
    if not rp.is_file():
        return
    rep = json.loads(rp.read_text(encoding="utf-8"))
    rounds = rep.get("rounds") or []
    n = rep.get("passed_round") or rep.get("kept_round") or len(rounds)
    score = rounds[n - 1]["score"]["total"] if rounds else None
    status = rep.get("status")
    dec = rep.get("decision") or {}
    append_decision(root / "data" / "decisions", slug, step="write", subject=f"page:{rid}",
                    action="built",            # not "exception": that opens a user card
                    who="pipeline", reason=dec.get("reason") or status or "",
                    evidence={"request_id": rid, "status": status, "score": score,
                              "blocked_by": dec.get("blocked_by")})
    _page_exception(slug, rid, status, dec, root)


# A page the pipeline could not release after its own fix rounds goes to the user as ONE
# exception of a known kind (Control STEP 7: only EXCEPTION_KINDS reach the user).
PAGE_EXCEPTION_KIND = {"top_fact_gap": "top_fact_gap", "gates": "hard_fail_3x",
                       "near_duplicate": "release_blocked"}


def _page_exception(slug: str, rid: str, status: str | None, dec: dict, root: Path) -> None:
    """Open one exception for a page that ends as an exception (deduped: the same kind and
    reason already open is kept); a page that is released again resolves its open ones."""
    from pipeline.decisions import EXCEPTION_KINDS, open_exceptions
    base = root / "data" / "decisions"
    mine = [e for e in open_exceptions(load_decisions(base, slug))
            if e.get("subject") == f"page:{rid}"]
    if status != "exception":
        for e in mine:
            append_decision(base, slug, step="write", subject=f"page:{rid}", action="resolve",
                            who="pipeline", overrules=e["id"],
                            reason=f"page rebuilt: {status}", evidence={"request_id": rid})
        return
    kind = PAGE_EXCEPTION_KIND.get(dec.get("blocked_by"), "release_blocked")
    assert kind in EXCEPTION_KINDS, kind
    reason = dec.get("reason") or "the page could not be released"
    if any(e.get("exception_kind") == kind and e.get("reason") == reason for e in mine):
        return
    log = load_decisions(base, slug)
    by_id = {d["id"]: d for d in log}
    user_closed = {(by_id[d["overrules"]].get("exception_kind"), by_id[d["overrules"]]["reason"])
                   for d in log if d.get("who") == "user" and d.get("overrules") in by_id
                   and by_id[d["overrules"]].get("subject") == f"page:{rid}"}
    if (kind, reason) in user_closed:
        return              # the user already decided on this exact outcome: no new card
    for e in mine:                               # an older outcome of this page is replaced
        append_decision(base, slug, step="write", subject=f"page:{rid}", action="resolve",
                        who="pipeline", overrules=e["id"], reason="replaced by a newer build",
                        evidence={"request_id": rid})
    append_decision(base, slug, step="write", subject=f"page:{rid}", action="exception",
                    exception_kind=kind, who="pipeline", reason=reason,
                    evidence={"request_id": rid, "blocked_by": dec.get("blocked_by")})


def build_tree(slug: str, runner, *, root: Path = ROOT, lighthouse: bool = False,
               audit=None) -> list[dict]:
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
    from pipeline import page_selection, registry
    layers = load_layers(slug, root)
    # the page registry (pipeline/registry.py) is the page list: discovery + pages added by
    # request, with the user's switches (today's pages start "on", new ones wait)
    entries = registry.sync(slug, root)["pages"]
    reqs = [e["request"] for e in entries if registry.buildable(e)]
    skipped = {"off": [], "waits": []}
    for e in entries:
        if e["switch"]["build"] != "on" and e.get("in_discovery") is not False:
            skipped["off" if e["switch"]["build"] == "off" else "waits"].append(
                page_selection.key(e["page_type"], e["scope"]))
    if skipped["off"] or skipped["waits"]:     # not an error: the user's choice / not chosen yet
        keys = skipped["off"] + skipped["waits"]
        append_decision(root / "data" / "decisions", slug, step="write", subject="pages",
                        action="skip", who="pipeline",
                        evidence={**skipped, "request_ids": [
                            e["id"] for e in entries if e["switch"]["build"] != "on"
                            and e.get("in_discovery") is not False]},
                        reason=f"skipped: {', '.join(keys)} (switched off / waits for the "
                               "user's switch)")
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
            _log_built(slug, req, rid, overview, root)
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
    try:
        flagged = check_distinct(slug, root) if layers is not None else []
    except Exception as e:     # noqa: BLE001 - the pages are built; report, don't crash
        flagged = []
        out.append({"request_id": None, "page_type": None, "scope": None, "code": 1,
                    "summary": "distinct_pages: not run (crashed)",
                    "error": f"{type(e).__name__}: {e}"[:300]})
    flagged = [d for d in flagged if d["request_id"] in by_id]
    if flagged:
        rows = {r["request_id"]: r for r in out}
        for d in flagged:
            _mark_near_duplicate(d, by_id[d["request_id"]], root)
            row = rows.get(d["request_id"])
            if row is not None:
                row.update(near_duplicate_of=d["near_duplicate_of"], code=1)
        write_tree_index(slug, root=root)
    if lighthouse:      # once per built page, after the tree (about 40 s a page)
        for e in registry.pages(slug, root=root):
            row = next((r for r in out if r["request_id"] == e["id"]), None)
            # only pages built AND released in this run: an exception page waits for its
            # own fix first (no audit time or model spend on a blocked page)
            if row is None or row.get("error") or row.get("code") != 0 \
                    or not registry.buildable(e) or not e.get("build"):
                continue
            try:
                lh = lighthouse_fix(e["id"], runner, root=root, audit=audit)
                if row is not None:
                    row["lighthouse"] = lh["status"]
            except Exception as ex:     # noqa: BLE001 - a score; never stops the tree
                if row is not None:
                    row["lighthouse"] = f"not run: {type(ex).__name__}: {ex}"[:200]
        write_tree_index(slug, root=root)
    return out


def _sibling_group(page: dict) -> tuple | None:
    """Pages are compared only with siblings: all study-model pages; variants with the same
    first scope segment. The overview has none."""
    seg = [x for x in str(page.get("scope") or "").split("/") if x]
    if page["page_type"] == "study_model":
        return ("study_model",)
    if page["page_type"] == "variant" and seg:
        return ("variant", seg[0])
    return None


def _snapshot_by_url(root: Path) -> dict:
    out = {}
    for meta in (root / "data" / "sources").glob("*/meta.json"):
        try:
            url = json.loads(meta.read_text(encoding="utf-8")).get("url")
        except (OSError, ValueError):
            continue
        text = meta.parent / "text.txt"
        if url:
            out[url] = text.read_text(encoding="utf-8") if text.is_file() else None
    return out


def check_distinct(slug: str, root: Path = ROOT, threshold: float | None = None) -> list[dict]:
    """Near-duplicate sibling pages (real tree run 2026-12-02: 8 variants 90-99 % the same).
    Reads the built pages (tree.json order) and writes nothing. A pair is flagged when its
    text similarity (difflib ratio over the sentence WORDS; quick_ratio only compares letter
    counts and puts unrelated German paragraphs at ~0.8, code review 2026-12-02) is above the
    threshold (config/build.yaml distinct_pages.max_similarity) AND its inputs differ: the
    iu.de snapshot of the layer url, or the own-scope facts. Both pages of a pair come back as
    {request_id, near_duplicate_of, similarity, own_facts}."""
    import difflib
    from pipeline.build.request import load_layers
    if threshold is None:
        threshold = float(((_yaml(root / "config/build.yaml") or {}).get("distinct_pages") or {})
                          .get("max_similarity", 0.9))
    index_path = root / "data" / "pages" / slug / "tree.json"
    if not index_path.is_file():
        return []
    pages = [p for p in json.loads(index_path.read_text(encoding="utf-8"))["pages"]
             if p.get("built") and _sibling_group(p)]
    urls = {"/".join(x for x in str(e.get("scope") or "").split("/") if x): e.get("url")
            for e in load_layers(slug, root) or []}
    snapshots = _snapshot_by_url(root)
    fact_doc = json.loads((root / "data/facts" / f"{slug}.json").read_text(encoding="utf-8"))
    allowed = set(load_build_config(root / "config/build.yaml").get("allowed_statuses") or [])

    def own(scope):
        return sorted((f.get("field"), str(f.get("value"))) for f in fact_doc.get("facts") or []
                      if (f.get("scope") or "") == scope and (not allowed or f.get("status") in allowed))

    def prose(p):
        page = json.loads((root / Path(p["path"]).parent / "page.json").read_text(encoding="utf-8"))
        return " ".join(s["text"] for sec in page["sections"] for s in sec["sentences"])

    texts = {p["request_id"]: prose(p).lower().split() for p in pages}
    out, seen = [], set()
    for i, a in enumerate(pages):
        for b in pages[i + 1:]:
            if _sibling_group(a) != _sibling_group(b):
                continue
            sim = difflib.SequenceMatcher(None, texts[a["request_id"]], texts[b["request_id"]],
                                          autojunk=False).ratio()
            if sim <= threshold:
                continue
            differ = (snapshots.get(urls.get(a["scope"])) != snapshots.get(urls.get(b["scope"]))
                      or own(a["scope"]) != own(b["scope"]))
            if not differ:
                continue
            for x, y in ((a, b), (b, a)):
                if x["request_id"] in seen:
                    continue
                seen.add(x["request_id"])
                out.append({"request_id": x["request_id"], "near_duplicate_of": y["request_id"],
                            "similarity": round(sim, 4), "own_facts": len(own(x["scope"]))})
    return out


def _mark_near_duplicate(d: dict, req: dict, root: Path) -> None:
    """A flagged page becomes an exception (blocked_by near_duplicate) in its report."""
    from pipeline.build.request import output_dir
    path = output_dir(req, root) / "report.json"
    rep = json.loads(path.read_text(encoding="utf-8"))
    reason = (f"near-duplicate of {d['near_duplicate_of']} ({d['similarity'] * 100:.1f} % same "
              f"text); own facts: {d['own_facts']}")
    rep["status"] = "exception"
    rep["decision"] = {**(rep.get("decision") or {}), "status": "exception",
                       "blocked_by": "near_duplicate", "reason": reason}
    rep["reason"] = reason
    path.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _page_exception(req["programme"], d["request_id"], "exception", rep["decision"], root)


def _build_status(folder: Path, root: Path, *, on: bool = True) -> dict | None:
    """What the reports on disk say about one page; None = not built (never a score).
    Shared by tree.json and the page registry."""
    rep_path, html = folder / "report.json", folder / "default.html"
    if not on or not rep_path.is_file() or not html.is_file():
        return None
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    score = None
    if rep.get("rounds"):
        n = rep.get("passed_round") or rep.get("kept_round") or len(rep["rounds"])
        score = rep["rounds"][n - 1]["score"]["total"]
    stale, stale_reason, stale_sources = None, None, []
    recorded = rep.get("source_hashes")
    if recorded is None:
        stale_reason = "not run: this page was built before source hashes were recorded"
    else:
        stale_sources = sorted(sid for sid, h in recorded.items() if source_hash(root, sid) != h)
        stale = bool(stale_sources)
        stale_reason = (", ".join(stale_sources) + " changed since build ("
                        + str(rep.get("built_at", ""))[:10] + ")") if stale else None
    return {"status": rep.get("status"), "score": score,
            "path": str(html.relative_to(root)), "built_at": rep.get("built_at"),
            "rounds": len(rep.get("rounds") or []),
            "report_path": str(rep_path.relative_to(root)),
            "stale": stale, "stale_reason": stale_reason, "stale_sources": stale_sources}


def write_tree_index(slug: str, *, root: Path = ROOT) -> dict:
    """data/pages/<slug>/tree.json: every page of the programme's tree in order, for the
    Workbench (request_id, page_type, scope, model, label, path, status, score, built).
    A derived view of the page registry (pipeline/registry.py) during the transition; read
    from the reports on disk; a page without a report is "not built", never a score."""
    from pipeline import registry
    from pipeline.build.request import load_layers, output_dir
    load_layers(slug, root)               # a bad brief `pages:` still raises here, as before
    entries = registry.sync(slug, root)["pages"]      # fresh switches and discovery
    pages = []
    for e in entries:
        req = e["request"]
        overview = req["page_type"] == "overview" and req.get("shape", "layered") == "layered"
        folder = root / "data" / "pages" / slug if overview else output_dir(req, root)
        switch = e["switch"]["build"]
        b = _build_status(folder, root, on=registry.buildable(e))
        if e.get("in_discovery") is False:
            switch = "gone"                  # kept in the registry, no longer built
        pages.append({"request_id": e["id"], "page_type": e["page_type"],
                      "scope": e["scope"], "model": req.get("model"), "label": e["label"],
                      "path": str((folder / "default.html").relative_to(root)),
                      "built": b is not None,
                      "status": b["status"] if b else
                      {"off": "switched off", "waits": "waits for the user's switch",
                       "gone": "no longer on iu.de (kept, not built)"}
                      .get(switch, "not built"),
                      "score": b["score"] if b else None,
                      "stale": b["stale"] if b else None,
                      "stale_reason": b["stale_reason"] if b else None,
                      "stale_sources": b["stale_sources"] if b else []})
    layers_file = (root / f"data/sources/layers_{slug}.json").is_file()
    layers = load_layers(slug, root)
    index = {"programme": slug, "pages": pages,
             "layer_pages": NO_TREE.replace("layer pages not run", "not run") if layers is None
             else "built from " + ("the layers file" if layers_file else "the brief's pages")}
    out = root / "data" / "pages" / slug
    out.mkdir(parents=True, exist_ok=True)
    (out / "tree.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
    return index


# ---------- one page (Workbench page workspace, Control 2026-12-02) ----------

def _page_entry(page_id: str, root: Path):
    from pipeline import registry
    slug = str(page_id).split("__", 1)[0]
    registry.sync(slug, root)
    entry = registry.get(page_id, root=root)
    if entry is None:
        raise ValueError(f"unknown page '{page_id}' (not in data/registry/{slug}.json)")
    return slug, entry


def _page_folder(entry: dict, root: Path) -> Path:
    from pipeline.build.request import output_dir
    req = entry["request"]
    overview = req["page_type"] == "overview" and req.get("shape", "layered") == "layered"
    return root / "data" / "pages" / entry["programme"] if overview else output_dir(req, root)


def rebuild_page(page_id: str, runner, *, root: Path = ROOT) -> tuple[int, str]:
    """Write, check and render ONE page of the registry again (same build and gates as the
    tree run, links to the tree's pages). Returns (exit code, summary) like build()."""
    from pipeline import registry
    from pipeline.build.request import links_for, request_id, validate
    root = Path(root)
    slug, entry = _page_entry(page_id, root)
    if not registry.buildable(entry):
        raise ValueError(f"{page_id} is not built: switch '{entry['switch']['build']}'"
                         + (", no longer on iu.de" if entry.get("in_discovery") is False else ""))
    programmes = _yaml(root / "config/programmes.yaml")["programmes"]
    errors = validate(entry["request"], _page_types(root), programmes)
    if errors:
        raise ValueError("invalid page request: " + "; ".join(errors))
    name = next((p.get("name", slug) for p in programmes if p["slug"] == slug), slug)
    reqs = registry.requests(slug, root=root)
    overview = entry["page_type"] == "overview" and \
        entry["request"].get("shape", "layered") == "layered"
    code, summary = build(slug, runner, root=root,
                          request=None if overview else entry["request"],
                          links=links_for(reqs, name).get(page_id),
                          link_targets=[request_id(r) for r in reqs])
    _log_built(slug, entry["request"], page_id, overview, root)
    write_tree_index(slug, root=root)               # also refreshes the registry's build
    return code, summary


def recheck_page(page_id: str, *, root: Path = ROOT, lighthouse: bool = True,
                 audit=None) -> dict:
    """Run every check on ONE built page again WITHOUT rewriting it: no model call; the page,
    its HTML and report.json stay as they are. The judge's verdict is the one stored for the
    shown round (same text). Lighthouse is audited again when asked. The result is written to
    <page folder>/recheck.json and logged (step write, action "recheck", with request_id)."""
    import hashlib
    from pipeline.build.gates import check_keyword_fit, run_gates
    from pipeline.build.request import adapt
    root = Path(root)
    slug, entry = _page_entry(page_id, root)
    folder = _page_folder(entry, root)
    paths = {k: folder / f for k, f in (("page", "page.json"), ("html", "default.html"),
                                         ("report", "report.json"))}
    missing = [f.name for f in paths.values() if not f.is_file()]
    if missing:
        raise ValueError(f"{page_id} is not built ({', '.join(missing)} missing): rebuild it")
    page = json.loads(paths["page"].read_text(encoding="utf-8"))
    html = paths["html"].read_text(encoding="utf-8")
    rep = json.loads(paths["report"].read_text(encoding="utf-8"))
    fact_doc = json.loads((root / "data/facts" / f"{slug}.json").read_text(encoding="utf-8"))
    build_cfg = load_build_config(root / "config/build.yaml")
    overview = entry["page_type"] == "overview" and \
        entry["request"].get("shape", "layered") == "layered"
    from pipeline import registry
    reqs = registry.requests(slug, root=root)
    from pipeline.build.request import request_id
    if not overview:
        build_cfg, fact_doc, meta = adapt(entry["request"], build_cfg, fact_doc, _page_types(root))
        build_cfg["page_meta"] = meta
    build_cfg["page_link_targets"] = [request_id(r) for r in reqs]
    kw_path = root / "data" / "keywords" / f"{slug}.json"
    keyword_map = json.loads(kw_path.read_text(encoding="utf-8")) if kw_path.exists() else None
    if not isinstance(keyword_map, dict):
        keyword_map = None
    shown = rep.get("passed_round") or rep.get("kept_round") or len(rep.get("rounds") or [])
    judge = rep["rounds"][shown - 1].get("judge") if shown else None
    skipped = [k["keyword"] for k in rep.get("keywords_skipped") or []]
    kw_cfg = build_cfg.get("keywords") or {}
    facts_by_id = {f["id"]: f for f in fact_doc.get("facts") or []}
    programmes = {p["slug"]: p for p in _yaml(root / "config/programmes.yaml")["programmes"]}
    fit = check_keyword_fit(page, html, keyword_map, skipped)
    checks = run_gates(page, html, facts_by_id, set(build_cfg["allowed_statuses"]),
                       source_urls(root / "data" / "sources"), _yaml(root / "config/sources.yaml"),
                       judge=judge, keyword_map=keyword_map,
                       stuffing_max=kw_cfg.get("stuffing_max"), skipped=skipped,
                       min_fit=kw_cfg.get("min_fit"), fit=fit, build_cfg=build_cfg,
                       programme_name=programmes[slug]["name"]) + [fit]
    lh_note = "not asked"
    if lighthouse:
        from pipeline.checks.lighthouse import check_lighthouse, load_result
        from pipeline.lighthouse import audit_built_page, load_lighthouse_config
        cfg = load_lighthouse_config()
        base = root / "data" / "pages" / slug
        rel = "" if folder == base else str(folder.relative_to(base))
        try:
            (audit or audit_built_page)(root, slug, rel, cfg)
            lh_note = "audited now"
        except Exception as e:     # noqa: BLE001 - a missing Chrome is "not run", never a pass
            lh_note = f"audit failed: {type(e).__name__}: {e}"[:200]
        checks.append(check_lighthouse(load_result(folder), cfg))
    rows = [{"name": c.name, "kind": c.kind, "status": status(c), "score": c.score,
             "issues": list(c.issues)} for c in checks]
    out = {"request_id": page_id, "checked_at": datetime.now(timezone.utc)
           .isoformat(timespec="seconds"),
           "page_sha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
           "judge_from_round": shown or None, "lighthouse": lh_note,
           "failed": [r["name"] for r in rows if r["status"] == "fail"],
           "not_run": [r["name"] for r in rows if r["status"] == "not_run"], "checks": rows}
    (folder / "recheck.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
    append_decision(root / "data" / "decisions", slug, step="write", subject=f"page:{page_id}",
                    action="recheck", who="pipeline",
                    reason=f"checks re-run without rewriting: {len(out['failed'])} failed, "
                           f"{len(out['not_run'])} not run",
                    evidence={"request_id": page_id, "failed": out["failed"],
                              "lighthouse": lh_note})
    return out


# ---------- Lighthouse after the tree (agreed with IU · 7; Control STEP 7) ----------

FIX_FILES = ("page.json", "default.html", "report.json", "rationale.json", "rationale.md")


def lighthouse_fix(page_id: str, runner, *, root: Path = ROOT, audit=None) -> dict:
    """Audit ONE built page with Lighthouse (score, not a gate). When it fails on audits the
    writer can fix (config/lighthouse.yaml fixable_audits), the existing reviser gets
    config/build.yaml lighthouse_fix.rounds round(s) from this page with those audits as its
    failures; a revised page that is no longer released is thrown away (the earlier page is
    kept). The result goes into report.json["lighthouse"]; logged with request_id."""
    from pipeline import registry
    from pipeline.build.request import links_for, request_id
    from pipeline.checks.lighthouse import check_lighthouse, load_result
    from pipeline.lighthouse import audit_built_page, load_lighthouse_config
    root = Path(root)
    slug, entry = _page_entry(page_id, root)
    folder = _page_folder(entry, root)
    if not registry.buildable(entry) or not (folder / "report.json").is_file():
        raise ValueError(f"{page_id} is not built")
    cfg = load_lighthouse_config()
    base = root / "data" / "pages" / slug
    rel = "" if folder == base else str(folder.relative_to(base))

    def run_audit():
        from pipeline.build.gates import not_run as _not_run
        try:
            (audit or audit_built_page)(root, slug, rel, cfg)
        except Exception as e:     # noqa: BLE001 - no Chrome = not run, never a pass
            note = f"audit failed: {type(e).__name__}: {e}"[:200]
            # an older lighthouse.json must not stand in for this run
            return _not_run("lighthouse", cfg.get("check_kind", "score"), note), None, note
        res = load_result(folder)
        return check_lighthouse(res, cfg), res, "audited"

    chk, res, note = run_audit()
    fixable = {}
    for r in ((res or {}).get("results") or {}).values():
        for a in (r or {}).get("failing") or []:
            if a.get("fixable"):
                fixable.setdefault(a["id"], {"id": a["id"], "plain": a.get("plain") or a["id"]})
    rounds = int(((load_build_config(root / "config/build.yaml").get("lighthouse_fix") or {})
                  .get("rounds", 1)))
    outcome = {"request_id": page_id, "status": status(chk), "audit": note,
               "fixable": sorted(fixable), "revised": None}
    if status(chk) == "fail" and fixable and rounds > 0 and (folder / "page.json").is_file():
        before = {n: (folder / n).read_bytes() for n in FIX_FILES if (folder / n).is_file()}
        old = json.loads(before["report.json"]).get("status")
        page = json.loads(before["page.json"])

        def restore():
            for n in FIX_FILES:
                (folder / n).unlink(missing_ok=True)
            for n, data in before.items():
                (folder / n).write_bytes(data)
        reqs = registry.requests(slug, root=root)
        name = next((p.get("name", slug) for p in _yaml(root / "config/programmes.yaml")
                     ["programmes"] if p["slug"] == slug), slug)
        overview = entry["page_type"] == "overview" and \
            entry["request"].get("shape", "layered") == "layered"
        try:
            build(slug, runner, root=root, request=None if overview else entry["request"],
                  links=links_for(reqs, name).get(page_id),
                  link_targets=[request_id(r) for r in reqs],
                  revise_from={"page": page, "failures": {"lighthouse": list(fixable.values())}},
                  max_rounds=rounds)
        except BaseException:          # a model error mid-fix never leaves the page broken
            restore()
            raise
        new = json.loads((folder / "report.json").read_text(encoding="utf-8")).get("status")
        worse = (old == "auto_released" and new != "auto_released") \
            or not (folder / "default.html").is_file()
        if worse:
            restore()
            outcome["revised"] = f"thrown away ({new}); kept the earlier page"
        else:
            outcome["revised"] = f"kept ({new})"
            _log_built(slug, entry["request"], page_id, overview, root)
            chk, res, note = run_audit()          # only a changed page is audited again
            outcome.update(status=status(chk), audit=note)
    rep_path = folder / "report.json"
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    rep["lighthouse"] = {"status": status(chk), "score": chk.score, "issues": list(chk.issues)[:5],
                         "fixable": outcome["fixable"], "revised": outcome["revised"],
                         "audit": outcome["audit"],
                         "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=_plain),
                        encoding="utf-8")
    append_decision(root / "data" / "decisions", slug, step="write", subject=f"page:{page_id}",
                    action="lighthouse", who="pipeline",
                    reason=f"Lighthouse {outcome['status']}"
                           + (f"; fixable {', '.join(outcome['fixable'])}: revised "
                              f"{outcome['revised']}" if outcome["revised"] else "")
                           + f" ({outcome['audit']})",
                    evidence=outcome)
    return outcome
