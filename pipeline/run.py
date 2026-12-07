"""Command line entry: python -m pipeline.run <command> [options] (Handover §9)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from pipeline.browser import playwright_renderer
from pipeline.fetch import DEFAULT_USER_AGENT, fetch_all, import_hand_saved, verify_snapshot
from pipeline.snapshot_quality import load_quality
from pipeline.util import load_yaml, read_yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
SOURCES_DIR = ROOT / "data" / "sources"


def _load(name: str) -> dict:
    cfg = load_yaml(CONFIG / name)
    if name == "sources.yaml":            # + hosts approved by the source evals (2026-12-04)
        from pipeline.source_evals import with_approved_hosts
        cfg = with_approved_hosts(cfg)
    return cfg


def _log_hub_search(slug: str, search: dict) -> None:
    """The pick (or no pick) of the programme's iu.de page, with every candidate, logged once
    per change (decision log, step research)."""
    from pipeline.decisions import DECISIONS_DIR, append_decision, latest, load_decisions
    action = "pick" if search["url"] else "none"
    reason = (f"iu.de page {search['url']}: " if search["url"] else "") + search["reason"] + "."
    print(f"  hub search: {reason} Candidates: "
          + (", ".join(c["url"] for c in search["candidates"]) or "none"))
    prev = latest(load_decisions(DECISIONS_DIR, slug)).get("source:hub")
    if prev and prev["action"] == action and prev["reason"] == reason:
        return
    append_decision(DECISIONS_DIR, slug, step="research", subject="source:hub", action=action,
                    reason=reason, evidence={"url": search["url"],
                                             "candidates": search["candidates"]})


def _programmes() -> list[dict]:
    """config/programmes.yaml + the Workbench's own (pipeline/registry.programme_list)."""
    from pipeline import registry
    return registry.programme_list(ROOT)


def cmd_fetch(args) -> int:
    programmes = _programmes()
    if args.programme and args.programme not in {p["slug"] for p in programmes}:
        print(f"Unknown programme: {args.programme}")
        return 2
    iu_wide = _load("iu_wide_pages.yaml").get("pages", [])
    settings = _load("settings.yaml").get("fetch", {})
    sources_cfg = _load("sources.yaml")
    if args.independent_only:             # leave the iu.de snapshots as they are
        programmes, iu_wide = [], []
    manifest = fetch_all(programmes, iu_wide, sources_cfg, SOURCES_DIR,
                         manifest_name="manifest_independent.json" if args.independent_only
                         else None,
                         only=args.programme,
                         independent=sources_cfg.get("independent_pages") or [],
                         renderer=playwright_renderer(),
                         retries=settings.get("retries", 2),
                         backoff_seconds=settings.get("backoff_seconds", 2.0),
                         user_agent=settings.get("user_agent", DEFAULT_USER_AGENT),
                         pause_seconds=settings.get("pause_seconds", 1.0),
                         reuse=args.reuse, quality=load_quality())
    for slug, entry in manifest["programmes"].items():
        search = entry.get("hub_search")
        if search:
            _log_hub_search(slug, search)
        hub = "ok" if entry["hub"] else ("none on iu.de (IU-wide pages and brief only)"
                                         if search and search["url"] is None else "FAILED")
        print(f"{slug}: hub={hub} models={sorted(entry['models']) or 'none found'}")
    print(f"IU-wide pages: {sum(1 for p in manifest['iu_wide'] if p['id'])}"
          f"/{len(manifest['iu_wide'])}")
    print(f"Independent pages: {sum(1 for p in manifest['independent'] if p['id'])}"
          f"/{len(manifest['independent'])}")
    if manifest["reused"]:
        print(f"Reused saved snapshots: {len(manifest['reused'])}")
    for sid in manifest["changed"]:
        print(f"CHANGED {sid}: the page differs from the saved snapshot (needs update)")
    for f in manifest["failures"]:
        print(f"FAILED {f['url']}: {f['reason']}")
    bad = {d.name: verify_snapshot(d) for d in SOURCES_DIR.iterdir() if d.is_dir()}
    bad = {k: v for k, v in bad.items() if v}
    for k, v in bad.items():
        print(f"BROKEN SNAPSHOT {k}: {v}")
    return 1 if (manifest["failures"] or bad) else 0


def _sources_for(slug: str, selected: set[str] | None = None) -> list[str]:
    """This programme's own snapshots, all IU-wide ones and the independent pages for this
    programme or for all programmes (ok snapshots only). With `selected` (the URLs this run's
    discovery chose), an older independent snapshot no rule picks any more is left out;
    hand-saved pages always count."""
    import json
    out = []
    for d in sorted(SOURCES_DIR.iterdir()):
        meta = d / "meta.json"
        if d.is_dir() and meta.exists() and not verify_snapshot(d):
            m = json.loads(meta.read_text(encoding="utf-8"))
            if m.get("role") in ("search", "baseline"):   # never extracted, never proof
                continue
            if (m.get("role") == "independent" and selected is not None
                    and m.get("fetch_method") != "hand-saved" and m.get("url") not in selected):
                continue
            if (m.get("programme") == slug or m.get("role") == "iu_wide"
                    or (m.get("role") == "independent"
                        and m.get("for_programme") in (None, slug))):
                out.append(d.name)
    return out


def cmd_facts(args) -> int:
    """One programme (--programme) or all (--all). --fetch also takes fresh snapshots of the
    IU pages first; independent sources are always found by config/source_rules.yaml."""
    programmes = _programmes()
    slugs = [p["slug"] for p in programmes] if args.all else [args.programme]
    if not args.all and args.programme not in {p["slug"] for p in programmes}:
        print(f"Unknown programme: {args.programme}")
        return 2
    if args.fetch:
        sources_cfg, settings = _load("sources.yaml"), _load("settings.yaml").get("fetch", {})
        m = fetch_all([p for p in programmes if p["slug"] in slugs],
                      _load("iu_wide_pages.yaml").get("pages", []), sources_cfg, SOURCES_DIR,
                      only=None if args.all else args.programme,
                      user_agent=settings.get("user_agent", DEFAULT_USER_AGENT),
                      pause_seconds=settings.get("pause_seconds", 1.0))
        for f in m["failures"]:
            print(f"FETCH FAILED {f['url']}: {f['reason']}")
    worst = 0
    for slug in slugs:
        print(f"=== {slug}")
        worst = max(worst, _facts_one(slug, args))
    if args.all and not args.dry_run:
        from pipeline.facts import render_summary
        out = ROOT / "data" / "facts" / "summary.md"
        out.write_text(render_summary(slugs, ROOT / "data" / "facts"), encoding="utf-8")
        print(f"summary: {out}")
    return worst


def _discover_sources(slug: str) -> tuple[list[dict], set[str]]:
    """Find, fetch and check the independent pages for one programme by rule; log why."""
    from pipeline.decisions import DECISIONS_DIR, append_decision, latest, load_decisions
    from pipeline.discover import discover, load_rules
    prog = next(p for p in _programmes() if p["slug"] == slug)
    settings = _load("settings.yaml").get("fetch", {})
    res = discover(prog, load_rules(), _load("sources.yaml"), SOURCES_DIR,
                   renderer=playwright_renderer(),
                   pause_seconds=settings.get("pause_seconds", 1.0),
                   backoff_seconds=settings.get("backoff_seconds", 2.0),
                   user_agent=settings.get("user_agent", DEFAULT_USER_AGENT),
                   quality=load_quality())             # E5 for discovered pages too (2026-12-05)
    now = latest(load_decisions(DECISIONS_DIR, slug))
    for d in res["decisions"]:
        subject = f"source:{d['rule']}:{d['field']}"
        prev, reason = now.get(subject), d["reason"] + "."
        if prev and prev["action"] == d["action"] and prev["reason"] == reason:
            continue
        append_decision(DECISIONS_DIR, slug, step="research", subject=subject,
                        action=d["action"], reason=reason,
                        evidence={"rule": d["rule"], "fields": d["fields"],
                                  "url": d.get("url")})
        print(f"  source rule {d['rule']}: {d['action']} — {d['reason']}")
    return res["decisions"], {p["url"] for p in res["pages"]}


def _facts_one(slug: str, args) -> int:
    import json

    from pipeline.extract import Extractor
    from pipeline.facts import (build_fact_file, fields_for_source, load_fields,
                                merge_with_previous, render_report, visible_text)
    from pipeline.llm import ClaudeUnavailable, cached_runner, claude_code_runner

    from pipeline.brief_source import brief_raws, snapshot_brief
    brief_id, brief_problems = snapshot_brief(slug, sources_dir=SOURCES_DIR)
    for p in brief_problems:                   # refused brief: nothing of it is used
        print(f"BRIEF REFUSED for {slug}: {p}")
    discovery, selected = ([], None) if args.dry_run else _discover_sources(slug)
    hand = import_hand_saved(_load("sources.yaml").get("hand_saved_pages") or [],
                             _load("sources.yaml"), SOURCES_DIR, ROOT)
    for w in hand["waiting"]:
        print(f"WAITING for hand-saved page: save {w['url']} as {w['file']} ({', '.join(w['fields'])})")
    sources = _sources_for(slug, selected)
    from pipeline.facts import layers_for          # page layers for the page builder
    (SOURCES_DIR / f"layers_{slug}.json").write_text(
        json.dumps(layers_for(slug, SOURCES_DIR), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(sources)} sources for {slug}")
    if args.dry_run:
        print("\n".join(sources))
        return 0
    from pipeline.facts import fields_for_degree, top_facts_for
    programme = next(p for p in _programmes() if p["slug"] == slug)
    all_fields = load_fields()
    fields = fields_for_degree(all_fields, programme.get("degree", ""))   # option A
    model = _load("models.yaml")["agents"]["extractor"]
    extractor = Extractor(cached_runner(claude_code_runner), model, ROOT / "data" / "facts" / "raw")
    ind_extractor = Extractor(cached_runner(claude_code_runner), model, ROOT / "data" / "facts" / "raw",
                              prompt_path=ROOT / "prompts" / "extractor_independent.md")
    sources_cfg = _load("sources.yaml")
    raws, failed = [], []
    for sid in sources:
        text = (visible_text(sid, SOURCES_DIR) or "").strip()
        if not text:
            failed.append(sid)
            print(f"  {sid}: SKIPPED (no visible text)")
            continue
        try:
            meta = json.loads((SOURCES_DIR / sid / "meta.json").read_text(encoding="utf-8"))
            own = fields_for_source(meta, fields, sources_cfg)
            if not own:
                print(f"  {sid}: no field to look for")
                continue
            from pipeline.facts import page_kind
            ex = ind_extractor if page_kind(meta) == "independent" else extractor
            found = ex.extract(sid, text, own)
            raws += found
            print(f"  {sid}: {len(found)} proposed")
        except ClaudeUnavailable as e:     # not installed / not logged in: stop, nothing saved
            print(f"STOPPED: {e}\nLog in with `claude`, then /login, and run again.")
            return 2
        except Exception as e:  # noqa: BLE001 - report and continue with the other sources
            failed.append(sid)
            print(f"  {sid}: FAILED ({e})")
    from pipeline.facts import model_offer_raws    # one "model offered" fact per model page
    raws += model_offer_raws(slug, SOURCES_DIR, set(sources))
    if brief_id:                               # one proposal per brief sentence (by rule)
        from pipeline.brief_source import BRIEFS_DIR
        raws += brief_raws(slug, BRIEFS_DIR, brief_id)
    from pipeline.basics import basics_raws        # overview basics read by rule (2026-12-04)
    raws += basics_raws(slug, SOURCES_DIR, source_ids=set(sources))
    from pipeline.facts import rule_extract_raws   # list items read by rule (source_rules)
    raws += rule_extract_raws(slug, SOURCES_DIR, source_ids=set(sources),
                              programme_name=programme.get("name"),
                              degree=programme.get("degree", ""))
    doc = build_fact_file(slug, raws, fields, SOURCES_DIR, _load("sources.yaml"),
                          selected=selected)
    doc["failed_sources"] = failed
    doc["degree"] = programme.get("degree", "")
    doc["brief"] = {"source_id": brief_id, "problems": brief_problems}
    doc["source_rules"] = discovery
    doc["discovery_none"] = {}
    for d in discovery:
        if d["action"] == "none":
            for key in d["fields"]:
                doc["discovery_none"].setdefault(key, []).append(f"{d['rule']}: {d['reason']}")
    out = ROOT / "data" / "facts" / f"{slug}.json"
    previous = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    doc = merge_with_previous(doc, previous, fields, failed, _load("sources.yaml"),
                              SOURCES_DIR)
    # the pipeline decides every fact itself and logs why (docs/decision_log.md)
    from pipeline.decisions import DECISIONS_DIR, load_decisions as _load_dec
    from pipeline.fact_decide import auto_decide, log_new_decisions
    from pipeline.user_proof import add_to_doc     # links the user approved as proof (F24)
    doc = add_to_doc(doc, _load_dec(DECISIONS_DIR, slug), fields, slug)
    prog = next(p for p in _programmes() if p["slug"] == slug)
    doc, decisions = auto_decide(doc, fields, SOURCES_DIR, prog.get("degree", ""),
                                 top_facts_for(_load("settings.yaml").get("top_facts") or [],
                                               prog.get("degree", ""), all_fields))
    logged = log_new_decisions(DECISIONS_DIR, slug, decisions)
    reasons = {d["subject"]: d for d in decisions}
    for f in doc["facts"]:                 # the report shows why, next to each fact
        if f["id"] in reasons:
            f["decision"], f["decision_reason"] = (reasons[f["id"]]["action"],
                                                   reasons[f["id"]]["reason"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    from pipeline.decisions import load_decisions, open_exceptions
    still_open = [e for e in open_exceptions(load_decisions(DECISIONS_DIR, slug))
                  if e["step"] == "facts"]
    doc["open_exceptions"] = len(still_open)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    out.with_suffix(".report.md").write_text(render_report(doc, still_open), encoding="utf-8")
    status = {}
    for f in doc["facts"]:
        status[f["status"]] = status.get(f["status"], 0) + 1
    print(f"decisions logged: {logged} · open exceptions: "
          f"{sum(1 for d in decisions if d['action'] == 'exception')}")
    print(f"facts: {len(doc['facts'])} {status} · rejected: {len(doc['rejected'])} · "
          f"conflicts: {len(doc['conflicts'])} · gaps: {[g['field'] for g in doc['gaps']]}")
    return 1 if failed else 0


def cmd_import_source(args) -> int:
    """The user saved an official page by hand (e.g. a register that blocks robots)."""
    from pipeline.fetch import import_source
    try:
        d = import_source(args.url, args.file, _load("sources.yaml"), SOURCES_DIR,
                          programme=args.programme)
    except ValueError as e:
        print(f"REFUSED: {e}")
        return 2
    print(f"saved {d.name} (hand-saved by the user, {args.url})")
    return 0


def _layout_not_checked(slug: str) -> None:
    """Lighthouse did not run on a page with variations: open the "Layout not checked" card."""
    from pipeline.build import command
    try:
        command.layout_gate_without_audit(f"{slug}__overview")
    except Exception as e:     # noqa: BLE001 - the build stands; the missing card is said
        print(f"layout gate not applied: {type(e).__name__}: {e}")


def cmd_build(args) -> int:
    from pipeline.build import command
    from pipeline.llm import ClaudeUnavailable, cached_runner, claude_code_runner

    try:
        if not getattr(args, "page", None) and not args.programme:
            print("FAILED: give --programme <slug> or --page <slug>__overview")
            return 2
        from pipeline.create import PAGES_DIR, page_lock
        runner = cached_runner(claude_code_runner)
        slug = (args.page.split("__", 1)[0] if getattr(args, "page", None) else args.programme)
        known = {p["slug"] for p in _programmes()}
        with page_lock(PAGES_DIR, slug if slug in known else ""):   # running vs stopped; an
            #                                   unknown slug gets no lock (and fails in build)
            if getattr(args, "page", None):     # the overview page, by its id
                code, summary = command.rebuild_page(args.page, runner)
            else:
                code, summary = command.build(args.programme, runner)
        from pipeline.lighthouse import lighthouse_enabled
        if code == 0 and not lighthouse_enabled():
            summary += " · lighthouse switched off"     # no audit, no "Layout not checked" card
        elif code == 0 and not getattr(args, "no_lighthouse", False):
            # Lighthouse on the released page (a score); fixable audits get one reviser round
            try:
                lh = command.lighthouse_fix(f"{slug}__overview", runner)
                summary += f" · lighthouse {lh['status']}"
            except Exception as e:     # noqa: BLE001 - a score, never a gate: the build stands
                summary += f" · lighthouse not run: {type(e).__name__}: {e}"
                _layout_not_checked(slug)
        elif code == 0:
            _layout_not_checked(slug)
    except ClaudeUnavailable as e:
        print(f"STOPPED: {e}")
        return 3
    except (ValueError, RuntimeError) as e:
        print(f"FAILED: {e}")
        return 1
    print(summary)
    return code


def cmd_recheck(a) -> int:
    from pipeline.build import command
    try:
        out = command.recheck_page(a.page, lighthouse=not a.no_lighthouse)
    except ValueError as e:
        print(f"FAILED: {e}")
        return 1
    print(f"{a.page}: {len(out['checks'])} checks · failed {out['failed'] or 'none'} · "
          f"not run {out['not_run'] or 'none'} · lighthouse {out['lighthouse']}")
    return 1 if out["failed"] else 0


def cmd_add(a) -> int:
    """Add a programme: an existing iu.de page and/or a programme brief (yaml file)."""
    from app.briefs import add_programme_with_brief
    brief, photos = None, {}
    try:
        if a.brief:
            path = Path(a.brief)
            brief = read_yaml(path)
            if not isinstance(brief, dict):
                raise ValueError(f"{path} is not a brief (expected a yaml mapping)")
            files = (brief.get("images") or {}).get("files") or []
            if not isinstance(files, list) or not all(isinstance(f, dict) for f in files):
                raise ValueError("images.files must be a list of entries")
            for f in files:
                name = Path(str(f.get("file", ""))).name
                if name and (path.parent / name).is_file():
                    photos[name] = (path.parent / name).read_bytes()
        add_programme_with_brief(ROOT, slug=a.slug, name=a.name, degree=a.degree,
                                 hub=a.hub_url or "", brief=brief, photos=photos,
                                 fact_fields=_load("fact_fields.yaml"),
                                 sources_cfg=_load("sources.yaml"))
    except (ValueError, OSError, yaml.YAMLError, AttributeError, TypeError, KeyError) as e:
        print(f"Not added: {e}")
        return 2
    print(f"Added {a.slug}. Next: python -m pipeline.run create --programme {a.slug}")
    return 0


def cmd_research(a) -> int:
    from pipeline.research import exit_code, research
    try:
        res = research(a.programme, [k.strip() for k in a.fields.split(",") if k.strip()])
    except (ValueError, RuntimeError) as e:     # unknown field, failed facts step, busy lock
        print(e)
        return 2
    for key, r in res.items():
        print(f"  {key}: {r['status']}" + (f" — {r['reason']}" if r.get("reason") else ""))
    return exit_code(res)


def cmd_questions(a) -> int:
    from pipeline.questions import build_questions, write_questions
    from pipeline.research import research
    prog = next((p for p in _programmes()
                 if p["slug"] == a.programme), None)
    if prog is None:
        print(f"Unknown programme: {a.programme}")
        return 2
    path = ROOT / "data" / "facts" / f"{a.programme}.json"
    facts_doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"facts": []}
    doc = build_questions(a.programme, SOURCES_DIR, facts_doc,
                          research=None if a.no_research else research,
                          programme_name=prog.get("name"))
    out = write_questions(doc)
    gaps = sum(q["status"] == "gap" for q in doc["questions"])
    print(f"{len(doc['questions'])} questions ({gaps} gaps) by topic {doc['topics']} -> {out}")
    return 0


def cmd_create(a) -> int:
    from pipeline import create
    if a.all:
        return create.main_all(volume=a.volume, approve_usd=a.approve_usd, refresh=a.refresh)
    slug, entry = a.programme, None
    if a.page:
        # "Rebuild this page" = the Create-page path for that page (Control 2026-12-03):
        # sources reused, facts from the cache, research for gaps, keyword plan from the
        # volume cache (no spend); then logged as a build of that page
        from pipeline.build import command
        try:
            slug, entry = command._page_entry(a.page, ROOT)
        except ValueError as e:
            print(e)
            return 2
    from pipeline.step_gates import gates_for
    out = create.create_page(slug, log=print, volume=a.volume, approve_usd=a.approve_usd,
                             research_fn=create.default_research,
                             questions_fn=create.default_question_research,
                             refresh=a.refresh, gates=gates_for(ROOT))
    if a.page:
        from pipeline.build import command
        command._log_built(slug, entry["request"], a.page, True, ROOT)
    print(f"Create page {slug}: {out['status']}"
          + (f" (stopped at {out['stopped_at']})" if out["stopped_at"] else "")
          + (" (held back: open issues)" if out.get("held") else ""))
    # a stop before Write means no new page: never ok (Control 2026-12-03)
    return 1 if out["stopped_at"] not in (None, "write") else 0


def cmd_programmes(a) -> int:
    """Registry split 2026-12-05: programmes added in the Workbench live in
    data/registry/programmes.yaml. --to-user moves one that was written into the tracked config
    (copy here, then revert config/programmes.yaml with git)."""
    from pipeline import registry
    if a.to_user:
        try:
            path = registry.copy_to_user(ROOT, a.to_user)
        except ValueError as e:
            print(f"Not copied: {e}")
            return 2
        print(f"Copied {a.to_user} to {path.relative_to(ROOT)}. Now revert config/programmes.yaml "
              "(git checkout config/programmes.yaml).")
        return 0
    for p in registry.programme_list(ROOT):
        print(f"{p['slug']}: {p.get('name') or ''} {p.get('degree') or ''}".rstrip())
    for m in registry.problems(ROOT):
        print(f"PROBLEM: {m}")
    return 0


def cmd_serve(a) -> int:
    """The local test server for the mock lead form (127.0.0.1 only; plan W1)."""
    from pipeline.serve.server import make_server
    port = a.port if a.port is not None else int((_load("settings.yaml").get("leads") or {})
                                                  .get("port", 8520))
    try:
        srv = make_server(root=ROOT, port=port)
    except OSError as e:                        # the port is taken: say so, never a traceback
        print(f"Local test server: port {port} is taken ({e.strerror or e}). Stop the program "
              "that uses it, or set another port in config/settings.yaml (leads.port).",
              file=sys.stderr)
        return 2
    print(f"Local test server: http://127.0.0.1:{port}/p/<slug>/ (Ctrl+C stops it). "
          "Nothing leaves this computer; test entries only.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def cmd_source_evals(args) -> int:
    """Source evals (the user 2026-12-04): evaluate one new host, list results, refresh, or
    record the user's overrule. Exit 0 = approved / done, 3 = rejected."""
    from pipeline import source_evals as se
    if args.list:
        print(json.dumps(se.results(), ensure_ascii=False, indent=2))
        return 0
    if args.refresh:
        redone = se.refresh_all(sources_cfg=_load("sources.yaml"))
        print("re-evaluated (Impressum changed): " + (", ".join(redone) or "none"))
        return 0
    if args.overrule:
        e = se.overrule(args.overrule, args.approve, args.reason or "the user's call")
        print(f"{args.overrule}: {'approved' if args.approve else 'rejected'} by the user")
        return 0 if e else 1
    if not args.page or not (args.field or args.term):
        print("source-evals needs --page and --field or --term (or --list / --refresh)")
        return 2
    need = ({"kind": "field", "key": args.field} if args.field else
            {"kind": "term", "key": args.term})
    need["quote"] = args.quote or ""
    entry = se.evaluate_new_host(args.page, need, args.referrer or [],
                                 sources_cfg=_load("sources.yaml"))
    for e in entry["evals"]:
        print(f"  {'pass' if e['passed'] else 'FAIL'}  {e['eval']}: "
              f"{json.dumps(e['evidence'], ensure_ascii=False)}")
    print(f"{entry['host']}: {entry['status']}"
          + (f" (failed: {', '.join(entry['failed'])})" if entry["failed"] else ""))
    return 0 if entry["status"] == "approved" else 3


def cmd_extractor_evals(args) -> int:
    """E4: run the real extractor on the labelled fixture pages and record the run (the test
    suite re-scores it offline). Exit 0 = the prompt is cleared, 3 = below the thresholds."""
    from pipeline import extractor_evals as ee
    from pipeline.extract import Extractor
    from pipeline.llm import ClaudeUnavailable, cached_runner, claude_code_runner
    cfg = ee.load_config()
    model = _load("models.yaml")["agents"]["extractor"]
    ex = Extractor(cached_runner(claude_code_runner), model,
                   ROOT / "data" / "cache" / "extractor_evals")
    try:
        record = ee.run_evals(ex, cfg, sources_cfg=_load("sources.yaml"))
    except ClaudeUnavailable as e:
        print(f"STOPPED: {e}")
        return 2
    path = ROOT / cfg["record"]
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    s = record["scores"]
    for cid, c in s["cases"].items():
        print(f"  {cid}: precision {c['precision']}, recall {c['recall']}"
              + (f", wrong {c['wrong']}" if c["wrong"] else "")
              + (f", missed {[m['field'] for m in c['missed']]}" if c["missed"] else ""))
    problems = ee.gate(record, cfg)
    print(f"overall: precision {s['precision']}, recall {s['recall']} -> "
          + ("cleared" if not problems else "BLOCKED: " + "; ".join(problems)))
    return 0 if not problems else 3


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.run")
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch", help="snapshot hub, model and IU-wide pages")
    f.add_argument("--programme", help="only this programme slug")
    f.add_argument("--reuse", action="store_true",
                   help="keep intact saved snapshots; only fetch missing or broken ones")
    f.add_argument("--independent-only", action="store_true",
                   help="only the independent official pages in config/sources.yaml")
    f.set_defaults(func=cmd_fetch)
    x = sub.add_parser("facts", help="extract and gate facts for one programme")
    x.add_argument("--programme", help="one programme slug")
    x.add_argument("--all", action="store_true", help="every programme in config/programmes.yaml")
    x.add_argument("--fetch", action="store_true", help="take fresh snapshots of the IU pages first")
    x.add_argument("--dry-run", action="store_true", help="only list the sources")
    x.set_defaults(func=cmd_facts)
    i = sub.add_parser("import-source", help="store an official page the user saved by hand")
    i.add_argument("--url", required=True, help="the page's original address")
    i.add_argument("--file", required=True, help="the saved .html file")
    i.add_argument("--programme", help="programme slug, or leave out for all programmes")
    i.set_defaults(func=cmd_import_source)
    ad = sub.add_parser("add", help="add a programme: an iu.de page and/or a programme brief")
    ad.add_argument("--slug", required=True)
    ad.add_argument("--name", required=True)
    ad.add_argument("--degree", required=True)
    ad.add_argument("--hub-url", help="the programme's existing iu.de page")
    ad.add_argument("--brief", help="a brief yaml (format: app/briefs.py); photos next to it")
    ad.set_defaults(func=cmd_add)
    sv = sub.add_parser("serve", help="local test server for built pages and the mock lead form "
                        "(127.0.0.1 only)")
    sv.add_argument("--port", type=int, default=None, help="default: settings.yaml leads.port")
    sv.set_defaults(func=cmd_serve)
    pg = sub.add_parser("programmes", help="list the programmes, or copy one the chat once wrote "
                        "into config/programmes.yaml to data/registry/programmes.yaml")
    pg.add_argument("--to-user", metavar="SLUG", help="copy this config entry to the user file")
    pg.set_defaults(func=cmd_programmes)
    c = sub.add_parser("create", help="the whole process for one page: research, facts, "
                       "keywords, write + checks, release decision (stops only for exceptions)")
    target = c.add_mutually_exclusive_group(required=True)
    target.add_argument("--programme", help="one programme slug")
    target.add_argument("--page", help="a page id (<slug>__overview): the Workbench's "
                        "'Rebuild this page' (same path as create, cached inputs, no spend)")
    target.add_argument("--all", action="store_true",
                        help="every programme in config/programmes.yaml (Phase 10)")
    c.add_argument("--volume", choices=("none", "dry-run", "live"), default=None,
                   help="keyword search volume; default: cached volumes only, no paid call")
    c.add_argument("--approve-usd", type=float, default=None,
                   help="the user's spend cap for --volume live")
    c.add_argument("--refresh", action="store_true",
                   help="fetch every page again (default: reuse intact saved snapshots)")
    c.set_defaults(func=cmd_create)
    rs = sub.add_parser("research", help="research missing facts for some fields (Build pages' "
                        "loop): exit 0 all found, 3 some gaps, 4 needs the user")
    rs.add_argument("--programme", required=True)
    rs.add_argument("--fields", required=True, help="comma-separated keys from fact_fields.yaml")
    rs.set_defaults(func=cmd_research)
    qu = sub.add_parser("questions", help="collect FAQ questions (IU FAQ + question-only "
                        "forums), match them to facts, research missing ones")
    qu.add_argument("--programme", required=True)
    qu.add_argument("--no-research", action="store_true",
                    help="only match existing facts; unanswered questions say 'not researched'")
    qu.set_defaults(func=cmd_questions)
    b = sub.add_parser("build", help="write, check and render one programme page")
    b.add_argument("--programme")
    b.add_argument("--page", help="rebuild ONE page by its registry id (request_id)")
    b.add_argument("--no-lighthouse", action="store_true",
                   help="build without the Lighthouse audit and its fix round")
    b.set_defaults(func=cmd_build)
    rc = sub.add_parser("recheck", help="re-run every check on ONE built page without "
                        "rewriting it (no model call); Lighthouse unless --no-lighthouse")
    rc.add_argument("--page", required=True, help="the page's registry id (request_id)")
    rc.add_argument("--no-lighthouse", action="store_true")
    rc.set_defaults(func=cmd_recheck)
    xe = sub.add_parser("extractor-evals", help="E4: score the extractor on labelled pages "
                        "(run after every extractor prompt change)")
    xe.set_defaults(func=cmd_extractor_evals)
    se_ = sub.add_parser("source-evals", help="approve a new source host by the six source "
                         "evals; --list shows the results, --refresh re-runs changed ones")
    se_.add_argument("--page", help="the page on the new host that would be used")
    se_.add_argument("--field", help="the outside-world field it should prove")
    se_.add_argument("--term", help="or: the term it should define")
    se_.add_argument("--quote", help="the sentence on the page (word for word)")
    se_.add_argument("--referrer", action="append",
                     help="a page on an approved host that links or names it (repeatable)")
    se_.add_argument("--list", action="store_true")
    se_.add_argument("--refresh", action="store_true")
    se_.add_argument("--overrule", metavar="HOST")
    se_.add_argument("--approve", action="store_true", help="with --overrule: approve")
    se_.add_argument("--reason")
    se_.set_defaults(func=cmd_source_evals)
    args = parser.parse_args(argv)
    if args.command == "facts" and not (args.all or args.programme):
        parser.error("facts needs --programme <slug> or --all")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
