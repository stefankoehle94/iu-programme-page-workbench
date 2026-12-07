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


from pipeline.build.inputs import load_build_config
from pipeline.build.loop import build_page
from pipeline.build.rationale import build_rationale, check_rationale, write_rationale
from pipeline.checks.text import status, to_report
from pipeline.decisions import append_decision, load_decisions
from pipeline.build.safe_path import segment   # no ../ in file paths (audit 2026-12-05)
from pipeline.util import load_yaml

ROOT = Path(__file__).resolve().parents[2]
INPUT_FILES = ["config/build.yaml", "config/settings.yaml", "config/models.yaml",
               "config/text_rules.yaml", "config/sources.yaml", "config/fact_fields.yaml",
               "docs/glossary.yaml", "prompts/writer.md", "prompts/judge.md",
               "prompts/reviser.md", "templates/programme.html.j2", "templates/page.css"]


def _yaml(path: Path) -> dict:
    return load_yaml(path)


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


def _rationale(slug, report, page, fact_doc, keyword_map, root, settings, out, build_cfg=None) -> None:
    """'Why this page' (rationale.json + .md), also for an exception. Its guard's result goes
    into the rationale's checks and into report["rationale_check"]."""
    decisions = load_decisions(root / "data" / "decisions", slug)
    build_cfg = build_cfg or load_build_config(root / "config/build.yaml")   # the gate's effective set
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
    """sha256 of a source's saved text (text.txt, else snapshot.html); None when missing.
    A glossary term fact (source_id "term:<id>", pipeline/build/terms.py) has no saved source
    folder: None, and no path is built from it (F3 2026-12-07: it crashed every rebuild)."""
    from pipeline.build.terms import PREFIX as TERM_PREFIX
    from pipeline.user_proof import PREFIX as USER_PREFIX, proof_hash
    if isinstance(source_id, str) and source_id.startswith(USER_PREFIX):
        return proof_hash(root, source_id)     # the user's approval: stale once withdrawn
    if isinstance(source_id, str) and source_id.startswith(TERM_PREFIX):
        return None
    d = root / "data" / "sources" / segment(source_id)
    for name in ("text.txt", "snapshot.html"):
        if (d / name).is_file():
            return hashlib.sha256((d / name).read_bytes()).hexdigest()
    return None


def _page_types(root: Path) -> dict:
    from pipeline.build.request import load_page_types
    return load_page_types(root if (root / "config/page_types.yaml").is_file() else ROOT)


def write_progress(path: Path, data: dict) -> None:
    """data/pages/<slug>/progress.json for the Workbench's live line (iu13, 2026-12-03):
    written atomically (tmp file + rename) so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {**data, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _progress_failed(slug: str, root: Path, e: BaseException) -> None:
    """A build that dies mid-run never leaves its page "running" in the Workbench (audit
    2026-12-05, never stuck): an unfinished progress.json is marked done with the error."""
    try:
        path = Path(root) / "data" / "pages" / segment(slug) / "progress.json"
        old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        if isinstance(old, dict) and not old.get("done"):
            # the step and round it died in stay, for the Workbench card (iu13, 2026-12-05)
            write_progress(path, {**{k: old[k] for k in ("step", "round", "max_rounds") if k in old},
                                  "done": True, "status": "error",
                                  "error": f"{type(e).__name__}: {e}"[:300]})
    except (OSError, ValueError):
        pass                       # the original error is what the caller must see


def gate_applies(root: Path, settings: dict) -> bool:
    """The prompt & rule gate runs only for real builds: the real root, and switched on in
    config settings.yaml evals.gate_on_change. A test's own folder never runs it."""
    return Path(root).resolve() == ROOT.resolve() and bool((settings.get("evals") or {}).get("gate_on_change"))


def build(slug: str, runner, *, root: Path = ROOT, revise_from: dict | None = None,
          max_rounds: int | None = None) -> tuple[int, str]:
    """See _build. The prompt gate's active prompts hold for every agent call of this build
    and are reset when it returns, also on an error."""
    from pipeline.build import agents as agent_mod
    try:
        return _build(slug, runner, root=root, revise_from=revise_from, max_rounds=max_rounds)
    except BaseException as e:
        _progress_failed(slug, root, e)
        raise
    finally:
        agent_mod.ACTIVE_PROMPTS = {}


def _build(slug: str, runner, *, root: Path = ROOT, revise_from: dict | None = None,
           max_rounds: int | None = None) -> tuple[int, str]:
    """The programme's overview page in data/pages/<slug>/ (the only page type since the scope
    reduction of 2026-12-02). Returns (exit code, one-line summary): 0 = auto_released,
    1 = exception, 2 = bad input. revise_from: start with the reviser on that page."""
    from pipeline.build.feedback import wishes as page_wishes
    from pipeline import registry
    from pipeline.build.request import make_request, output_dir
    programmes = {p["slug"]: p for p in registry.programme_list(root)}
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
    # fresh_check: the final fresh read before release runs on its own model (Control 2026-12-04)
    models = {k: agents[k] for k in ("writer", "judge", "reviser", "fresh_check")}
    kw_path = root / "data" / "keywords" / f"{slug}.json"
    keyword_map = json.loads(kw_path.read_text(encoding="utf-8")) if kw_path.exists() else None
    if not isinstance(keyword_map, dict):        # other files in data/keywords are lists
        keyword_map = None
    decisions = load_decisions(root / "data" / "decisions", slug)
    build_cfg = load_build_config(root / "config/build.yaml")
    # E1/E2 prompt & rule gate (2026-12-04): a changed prompt or rule set is evaluated before a
    # real build; a rejected change leaves the last passing set in use. Real root only: tests
    # build in their own folders and never run it.
    gate, gate_rules, gate_prompts = None, None, {}
    if gate_applies(root, settings):
        from pipeline.build import prompt_gate
        from pipeline.checks.text import load_rules as _load_rules
        gate = prompt_gate.run_gate(root, runner, models,
                                    min_rate=float(settings["evals"].get("judge_min_pass_rate", 0.9)))
        eff = prompt_gate.effective(root, gate)
        build_cfg = load_build_config(eff["build_yaml"])
        gate_rules, gate_prompts = _load_rules(eff["text_rules"]), eff["prompts"]
    page_types = _page_types(root)
    build_doc = fact_doc
    req = make_request(slug, page_types=page_types)
    # the user's accepted checks count until the content inputs change (pipeline/build/accepted)
    from pipeline.build.accepted import accepted_checks, inputs_fingerprint
    from pipeline.build.request import request_id as _rid
    fingerprint = inputs_fingerprint(facts_path, kw_path)
    prev_path = output_dir(req, root) / "report.json"
    try:
        prev = json.loads(prev_path.read_text(encoding="utf-8")) if prev_path.is_file() else {}
    except ValueError:
        prev = {}
    accepted = accepted_checks(decisions, _rid(req), fingerprint,
                               prev_inputs=prev.get("accept_inputs"),
                               prev_built_at=prev.get("built_at"),
                               prev_text=prev.get("page_text_fp"), build_cfg=build_cfg)
    progress = output_dir(req, root) / "progress.json"
    from pipeline.build import faq
    questions = faq.load_questions(slug, root)
    live: dict = {}            # the round's line plus the step running now (Workbench diagram)

    def on_round(d: dict) -> None:
        live["round"] = dict(d)
        write_progress(progress, {**d, **({"step": live["step"]} if "step" in live else {})})

    def on_step(step: str) -> None:
        live["step"] = step
        # write / revise: on_round follows at once with the new round and carries the step
        if "round" in live and step not in ("write", "revise"):
            write_progress(progress, {**live["round"], "step": step})
    # the glossary of standard terms (config/terms.yaml): only entries on an approved host
    from pipeline.build import terms as glossary_terms
    sources_cfg = _yaml(root / "config/sources.yaml")
    all_terms = glossary_terms.load_all(root)       # config/terms.yaml + researched entries
    usable_terms, term_gaps = glossary_terms.usable_terms(all_terms, sources_cfg)
    # term research during the build (2026-12-04): only with config term_research
    research = None
    if build_cfg.get("term_research"):
        from pipeline.build.term_research import Researcher
        research = Researcher(root, sources_cfg, build_cfg["term_research"],
                              programme_name=programmes[slug].get("name") or "",
                              known_ids=[t.get("id") for t in all_terms])
    from pipeline.build import agents as agent_mod
    # kept until build() returns (the wrapper resets it): every agent call of this build
    agent_mod.ACTIVE_PROMPTS = dict(gate_prompts)
    result = build_page(programmes[slug], build_doc, runner, settings=settings,
                        on_round=on_round, on_step=on_step,
                        decisions=decisions, accepted=accepted, accept_inputs=fingerprint,
                        build_cfg=build_cfg, models=models,
                        source_urls=source_urls(root / "data" / "sources"),
                        source_info=source_info(root / "data" / "sources"),
                        keyword_map=keyword_map,
                        sources_cfg=sources_cfg, terms=usable_terms, research=research,
                        revise_from=revise_from, questions=questions,
                        feedback=page_wishes(root, slug), rules=gate_rules,
                        conflicts_log=Path(root) / "data" / "conflicts.jsonl")
    result["report"]["term_gaps"] = term_gaps
    if gate is not None:
        result["report"]["prompt_gate"] = prompt_gate.summary(gate)
    # every FAQ change since the last build, with its reason (data/questions/<slug>.changes.jsonl)
    fp = result["report"].get("faq_plan") or {}
    if questions is not None:
        prev_plan = (prev.get("faq_plan") or {}).get("picked") if prev.get("faq_plan") else None
        result["report"]["faq_changes"] = faq.changes(prev_plan, fp.get("picked") or [],
                                                      fp.get("skipped") or [])
        faq.log_changes(slug, [{**c, "by": "build"} for c in result["report"]["faq_changes"]], root)
    report = {**result["report"], "status": result["status"], "accept_inputs": fingerprint,
              "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "inputs": {"facts": {"path": str(facts_path.relative_to(root)),
                                   "sha256": _sha(facts_path)},
                         **{p: _sha(root / p) for p in INPUT_FILES}},
              "request": req}
    out = output_dir(req, root)
    out.mkdir(parents=True, exist_ok=True)
    write_progress(progress, {"done": True, "status": result["status"],
                              "rounds": len(result["report"].get("rounds") or [])})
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
    _rationale(slug, report, result["page"], build_doc, keyword_map, root, settings, out, build_cfg)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                default=_plain), encoding="utf-8")
    rounds = report["rounds"]
    # the round that decided: the released one, else the kept one, else the last
    n = report.get("passed_round") or report.get("kept_round") or len(rounds)
    last = rounds[n - 1] if rounds else None
    who = _request_id(req)
    summary = (f"{who}: {result['status']} · round {n} of {len(rounds)} · "
               + (f"score {last['score']['total']} · failed gates {last['failed'] or 'none'} · "
                  if last else "")
               + f"usable facts {report['usable_facts']} · gaps {len(report['gaps'])}"
               + (f" · {report['reason']}" if report.get("reason") else ""))
    return (0 if result["status"] == "auto_released" else 1), summary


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



def _build_status(folder: Path, root: Path, *, on: bool = True) -> dict | None:
    """What the reports on disk say about one page; None = not built (never a score).
    Used by the page registry and the Workbench."""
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


# ---------- one page (Workbench page workspace, Control 2026-12-02) ----------

def _page_entry(page_id: str, root: Path):
    from pipeline import registry
    slug = segment(str(page_id).split("__", 1)[0])
    entry = registry.get(page_id, root=root)
    if entry is None:
        raise ValueError(f"unknown page '{page_id}' (one overview per programme in "
                         "config/programmes.yaml: <slug>__overview)")
    return slug, entry


def _page_folder(entry: dict, root: Path) -> Path:
    return root / "data" / "pages" / entry["programme"]


def rebuild_page(page_id: str, runner, *, root: Path = ROOT) -> tuple[int, str]:
    """Write, check and render the programme's overview page again (the same build and gates
    as Create page). Returns (exit code, summary) like build()."""
    root = Path(root)
    slug, entry = _page_entry(page_id, root)
    code, summary = build(slug, runner, root=root)
    _log_built(slug, entry["request"], page_id, True, root)
    return code, summary


def recheck_page(page_id: str, *, root: Path = ROOT, lighthouse: bool = True,
                 audit=None) -> dict:
    """Run every check on ONE built page again WITHOUT rewriting it: no model call; the page,
    its HTML and report.json stay as they are. The judge's verdict is the one stored for the
    shown round (same text). Lighthouse is audited again when asked. The result is written to
    <page folder>/recheck.json and logged (step write, action "recheck", with request_id)."""
    import hashlib
    from pipeline.build.gates import check_keyword_fit
    from pipeline.personalise.view_checks import run_view_gates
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
    kw_path = root / "data" / "keywords" / f"{slug}.json"
    keyword_map = json.loads(kw_path.read_text(encoding="utf-8")) if kw_path.exists() else None
    if not isinstance(keyword_map, dict):
        keyword_map = None
    shown = rep.get("passed_round") or rep.get("kept_round") or len(rep.get("rounds") or [])
    judge = rep["rounds"][shown - 1].get("judge") if shown else None
    skipped = [k["keyword"] for k in rep.get("keywords_skipped") or []]
    kw_cfg = build_cfg.get("keywords") or {}
    facts_by_id = {f["id"]: f for f in fact_doc.get("facts") or []}
    from pipeline import registry
    programmes = {p["slug"]: p for p in registry.programme_list(root)}
    fit = check_keyword_fit(page, html, keyword_map, skipped)
    checks = run_view_gates(page, html, facts_by_id, set(build_cfg["allowed_statuses"]),
                       source_urls(root / "data" / "sources"), _yaml(root / "config/sources.yaml"),
                       judge=judge, keyword_map=keyword_map,
                       stuffing_max=kw_cfg.get("stuffing_max"), skipped=skipped,
                       min_fit=kw_cfg.get("min_fit"), fit=fit, build_cfg=build_cfg,
                       programme_name=programmes[slug]["name"]) + [fit]
    lh_note = "not asked"
    from pipeline.lighthouse import lighthouse_enabled, load_lighthouse_config
    cfg = load_lighthouse_config()
    if lighthouse and not lighthouse_enabled(cfg):     # switched off (the user 2026-12-07): no audit,
        lh_note = "switched off"                       # no row, no gate; never "not run"
    elif lighthouse:
        from pipeline.checks.lighthouse import (check_lighthouse, check_no_layout_shift,
                                                load_result)
        from pipeline.lighthouse import audit_built_page
        base = root / "data" / "pages" / slug
        rel = "" if folder == base else str(folder.relative_to(base))
        try:
            (audit or audit_built_page)(root, slug, rel, cfg)
            lh_note = "audited now"
        except Exception as e:     # noqa: BLE001 - a missing Chrome is "not run", never a pass
            lh_note = f"audit failed: {type(e).__name__}: {e}"[:200]
        lh_result = load_result(folder)
        checks.append(check_lighthouse(lh_result, cfg))
        if "variants" in page:     # the layout-shift gate on every resolved view
            shift = check_no_layout_shift(lh_result, cfg)
            checks.append(shift)
            rp = folder / "report.json"
            try:
                rep = json.loads(rp.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                rep = None
            if isinstance(rep, dict) and apply_layout_shift_gate(
                    rep, shift, slug, page_id, str(rp.relative_to(root)),
                    root / "data" / "decisions", build_cfg):
                rp.write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=_plain),
                              encoding="utf-8")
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


# ---------- the layout-shift gate on a page's release (personalisation B3) ----------

def _shift_cards(decisions_dir: Path, slug: str) -> list[dict]:
    """Open release_blocked cards this gate opened (tolerant of entries without fields)."""
    from pipeline.decisions import load_decisions, open_exceptions
    out = []
    for e in open_exceptions(load_decisions(decisions_dir, slug)):
        ev = e.get("evidence") if isinstance(e.get("evidence"), dict) else {}
        # only a card that names this gate as what failed (another gate's card stays open)
        if e.get("exception_kind") == "release_blocked" and e.get("subject") == "run:write" \
                and "no_layout_shift" in (ev.get("failed") or []):
            out.append(e)
    return out


def _not_checked_cards(decisions_dir: Path, slug: str) -> list[dict]:
    """Open "Layout not checked" cards (the layout gate did not run on a page with variations)."""
    from pipeline.decisions import load_decisions, open_exceptions
    return [e for e in open_exceptions(load_decisions(decisions_dir, slug))
            if e.get("exception_kind") == "layout_not_checked" and e.get("subject") == "run:write"]


def _resolve_not_checked(decisions_dir: Path, slug: str, why: str) -> bool:
    """Close the open "Layout not checked" cards (a later audit ran). True when there were any."""
    cards = _not_checked_cards(decisions_dir, slug)
    for e in cards:
        append_decision(decisions_dir, slug, step="write", subject="run:write",
                        action="resolve", reason=why, evidence={}, overrules=e["id"])
    return bool(cards)


def layout_gate_without_audit(page_id: str, root: Path | None = None) -> bool:
    """Lighthouse did not run (it raised, or it was switched off): apply the layout gate to what
    is on disk (a result of another page or live set is "not run"), so a page with variations
    gets the "Layout not checked" card instead of silence. True when report.json changed."""
    from pipeline.checks.lighthouse import check_no_layout_shift, load_result
    from pipeline.lighthouse import lighthouse_enabled, load_lighthouse_config
    if not lighthouse_enabled():        # switched off: nothing was meant to run, no card opens
        return False
    root = Path(root or ROOT)
    slug, entry = _page_entry(page_id, root)
    folder = _page_folder(entry, root)
    try:
        page = json.loads((folder / "page.json").read_text(encoding="utf-8"))
        rep_path = folder / "report.json"
        rep = json.loads(rep_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not (isinstance(page, dict) and "variants" in page and isinstance(rep, dict)):
        return False
    shift = check_no_layout_shift(load_result(folder), load_lighthouse_config())
    if not apply_layout_shift_gate(rep, shift, slug, page_id, str(rep_path.relative_to(root)),
                                   root / "data" / "decisions",
                                   load_build_config(root / "config/build.yaml")):
        return False
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=_plain),
                        encoding="utf-8")
    return True


def apply_layout_shift_gate(rep: dict, shift, slug: str, page_id: str, report_rel: str,
                            decisions_dir: Path, build_cfg: dict) -> bool:
    """Make no_layout_shift (a gate) decide the release of a page with variations, after a
    Lighthouse audit. A failing gate turns the page into an exception: an open check naming the
    view and form factor with its action (check_fixes), and ONE open exception card
    (release_blocked; replaced when the finding changes) that publish refuses like any other.
    A page that is already an exception for another reason keeps that status, blocked_by and
    reason. The earlier status and decision are saved in rep["layout_shift_block"]; a pass puts
    exactly those back. Not run never passes and never blocks: the page keeps its status, and ONE
    "Layout not checked" card (layout_not_checked, not blocking) with the action "Run Lighthouse
    again" stays open until a later audit runs (pass or fail is then handled as above).
    Returns True when `rep` changed."""
    import copy
    from pipeline.build.gates import status as _status_of
    st = _status_of(shift)
    dec = rep.get("decision") if isinstance(rep.get("decision"), dict) else {}
    saved = rep.get("layout_shift_block") if isinstance(rep.get("layout_shift_block"), dict) else None
    blocked = saved is not None
    items = [i for i in rep.get("open_checks") or []
             if not (isinstance(i, dict) and i.get("name") == "no_layout_shift")]
    if st == "fail":
        fix = (build_cfg.get("check_fixes") or {}).get("no_layout_shift") or {}
        why = "; ".join(shift.issues[:3])
        item = {"name": "no_layout_shift", "group": "Variations", "status": "fail",
                "owner": fix.get("owner", "measure"), "tried": [], "changed": "audited on its views",
                "why_not_fixed": f"a variation shifts the layout while it loads: {why}",
                "user_action": dict(fix.get("action") or {"label": "Run Lighthouse again",
                                                           "button": "run_lighthouse"}),
                "also": []}
        if not blocked:
            rep["layout_shift_block"] = {"status": rep.get("status"),
                                         "decision": copy.deepcopy(rep.get("decision"))}
            if rep.get("status") != "exception":        # another reason keeps its own words
                rep["status"] = "exception"
                rep["decision"] = {**dec, "status": "exception", "blocked_by": "no_layout_shift",
                                   "reason": f"layout shift in a variation: {why}"}
        elif (rep.get("decision") or {}).get("blocked_by") == "no_layout_shift":
            rep["decision"] = {**dec, "reason": f"layout shift in a variation: {why}"}
        rep["open_checks"] = items + [item]
        reason = f"Not released: layout shift in a variation ({why})"
        _resolve_not_checked(decisions_dir, slug, "The layout was audited: it shifts.")
        cards = _shift_cards(decisions_dir, slug)
        if not any(e.get("reason") == reason for e in cards):
            for e in cards:                              # one card per page, never a pile
                append_decision(decisions_dir, slug, step="write", subject="run:write",
                                action="resolve", reason="The layout-shift finding changed.",
                                evidence={}, overrules=e["id"])
            append_decision(decisions_dir, slug, step="write", subject="run:write",
                            action="exception", exception_kind="release_blocked", reason=reason,
                            evidence={"report": report_rel, "open_checks": [item],
                                      "request_id": page_id, "failed": ["no_layout_shift"]})
        return True
    if st == "pass":
        # a rebuild writes a fresh report without the saved block: open cards of this gate are
        # still resolved, or publish stays refused by an orphan release_blocked card
        cards = _shift_cards(decisions_dir, slug)
        pending = _resolve_not_checked(decisions_dir, slug, "The layout was audited: no shift.")
        listed = len(items) != len(rep.get("open_checks") or [])
        if not blocked and not cards and not pending and not listed:
            return False
        if blocked:
            rep.pop("layout_shift_block", None)
            if "decision" in saved:                      # put back exactly what was there
                for key, old in (("status", saved.get("status")), ("decision", saved.get("decision"))):
                    if old is None:
                        rep.pop(key, None)
                    else:
                        rep[key] = old
            rep["open_checks"] = items
        elif listed:
            rep["open_checks"] = items          # the "not checked" line goes with its card
        for e in cards:
            append_decision(decisions_dir, slug, step="write", subject="run:write",
                            action="resolve", reason="No layout shift in any view any more.",
                            evidence={}, overrules=e["id"])
        return True
    if st == "not_run" and not blocked:
        fix = (build_cfg.get("check_fixes") or {}).get("no_layout_shift") or {}
        why = "; ".join(shift.issues[:3]) or "no result"
        item = {"name": "no_layout_shift", "group": "Variations", "status": "not_run",
                "owner": fix.get("owner", "measure"), "tried": [], "changed": "not audited",
                "why_not_fixed": f"the layout shift of the views was not checked: {why}",
                "user_action": dict(fix.get("action") or {"label": "Run Lighthouse again",
                                                           "button": "run_lighthouse"}),
                "also": []}
        reason = f"Layout not checked: {why}"
        cards = _not_checked_cards(decisions_dir, slug)
        if items + [item] != (rep.get("open_checks") or []):
            rep["open_checks"] = items + [item]
            changed = True
        else:
            changed = False
        if not any(e.get("reason") == reason for e in cards):
            for e in cards:                              # one card per page, never a pile
                append_decision(decisions_dir, slug, step="write", subject="run:write",
                                action="resolve", reason="The layout finding changed.",
                                evidence={}, overrules=e["id"])
            append_decision(decisions_dir, slug, step="write", subject="run:write",
                            action="exception", exception_kind="layout_not_checked", reason=reason,
                            evidence={"report": report_rel, "open_checks": [item],
                                      "request_id": page_id})
        return changed
    return False


# ---------- Lighthouse on the built page (agreed with IU · 7; Control STEP 7) ----------

FIX_FILES = ("page.json", "default.html", "report.json", "rationale.json", "rationale.md")


def _lost_alternatives(before_page: dict, folder: Path) -> list[str]:
    """Interests whose hero-hook alternative the page had before a fix and the new page lost."""
    from pipeline.build.basics_checks import hook_entries
    try:
        after = json.loads((folder / "page.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return sorted(set(hook_entries(before_page)) - set(hook_entries(after)))


def lighthouse_fix(page_id: str, runner, *, root: Path = ROOT, audit=None) -> dict:
    """Audit ONE built page with Lighthouse (score, not a gate). When it fails on audits the
    writer can fix (config/lighthouse.yaml fixable_audits), the existing reviser gets
    config/build.yaml lighthouse_fix.rounds round(s) from this page with those audits as its
    failures; a revised page that is no longer released is thrown away (the earlier page is
    kept). The result goes into report.json["lighthouse"]; logged with request_id."""
    from pipeline.checks.lighthouse import check_lighthouse, check_no_layout_shift, load_result
    from pipeline.lighthouse import audit_built_page, lighthouse_enabled, load_lighthouse_config
    root = Path(root)
    slug, entry = _page_entry(page_id, root)
    folder = _page_folder(entry, root)
    if not (folder / "report.json").is_file():
        raise ValueError(f"{page_id} is not built")
    cfg = load_lighthouse_config()
    if not lighthouse_enabled(cfg):     # switched off (the user 2026-12-07): no audit, no fix round,
        return {"request_id": page_id, "status": "switched_off", "audit": "switched off",  # no log
                "fixable": [], "revised": None}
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
        try:
            build(slug, runner, root=root,
                  revise_from={"page": page, "failures": {"lighthouse": list(fixable.values())}},
                  max_rounds=rounds)
        except BaseException:          # a model error mid-fix never leaves the page broken
            restore()
            raise
        new = json.loads((folder / "report.json").read_text(encoding="utf-8")).get("status")
        lost = _lost_alternatives(page, folder)
        worse = (old == "auto_released" and new != "auto_released") \
            or not (folder / "default.html").is_file() or bool(lost)
        if worse:
            restore()
            outcome["revised"] = (f"thrown away ({new}"
                                  + (f"; lost the hook alternative for {', '.join(lost)}" if lost else "")
                                  + "); kept the earlier page")
        else:
            outcome["revised"] = f"kept ({new})"
            _log_built(slug, entry["request"], page_id, True, root)
            chk, res, note = run_audit()          # only a changed page is audited again
            outcome.update(status=status(chk), audit=note)
    rep_path = folder / "report.json"
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    rep["lighthouse"] = {"status": status(chk), "score": chk.score, "issues": list(chk.issues)[:5],
                         "fixable": outcome["fixable"], "revised": outcome["revised"],
                         "audit": outcome["audit"],
                         "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    try:
        has_variants = "variants" in json.loads((folder / "page.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        has_variants = False
    if has_variants:        # the layout-shift gate on every resolved view (not run when unaudited)
        shift = check_no_layout_shift(res, cfg)
        rep["lighthouse"]["no_layout_shift"] = {"status": status(shift),
                                                "issues": list(shift.issues)[:5]}
        apply_layout_shift_gate(rep, shift, slug, page_id, str(rep_path.relative_to(root)),
                                root / "data" / "decisions",
                                load_build_config(root / "config/build.yaml"))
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
