"""Command line entry: python -m pipeline.run <command> [options] (Handover §9)."""
from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from pipeline.browser import playwright_renderer
from pipeline.fetch import DEFAULT_USER_AGENT, fetch_all, import_hand_saved, verify_snapshot

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
SOURCES_DIR = ROOT / "data" / "sources"


def _load(name: str) -> dict:
    return yaml.safe_load((CONFIG / name).read_text(encoding="utf-8")) or {}


def cmd_fetch(args) -> int:
    programmes = _load("programmes.yaml")["programmes"]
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
                         reuse=args.reuse)
    for slug, entry in manifest["programmes"].items():
        print(f"{slug}: hub={'ok' if entry['hub'] else 'FAILED'} "
              f"models={sorted(entry['models']) or 'none found'}")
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


def _sources_for(slug: str) -> list[str]:
    """This programme's own snapshots, all IU-wide ones and the independent pages for this
    programme or for all programmes (ok snapshots only)."""
    import json
    out = []
    for d in sorted(SOURCES_DIR.iterdir()):
        meta = d / "meta.json"
        if d.is_dir() and meta.exists() and not verify_snapshot(d):
            m = json.loads(meta.read_text(encoding="utf-8"))
            if (m.get("programme") == slug or m.get("role") == "iu_wide"
                    or (m.get("role") == "independent"
                        and m.get("for_programme") in (None, slug))):
                out.append(d.name)
    return out


def cmd_facts(args) -> int:
    import json

    from pipeline.extract import Extractor
    from pipeline.facts import (build_fact_file, fields_for_source, load_fields,
                                merge_with_previous, render_report, visible_text)
    from pipeline.llm import ClaudeUnavailable, cached_runner, claude_code_runner

    slugs = {p["slug"] for p in _load("programmes.yaml")["programmes"]}
    if args.programme not in slugs:
        print(f"Unknown programme: {args.programme}")
        return 2
    hand = import_hand_saved(_load("sources.yaml").get("hand_saved_pages") or [],
                             _load("sources.yaml"), SOURCES_DIR, ROOT)
    for w in hand["waiting"]:
        print(f"WAITING for hand-saved page: save {w['url']} as {w['file']} ({', '.join(w['fields'])})")
    sources = _sources_for(args.programme)
    print(f"{len(sources)} sources for {args.programme}")
    if args.dry_run:
        print("\n".join(sources))
        return 0
    fields = load_fields()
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
            ex = ind_extractor if own is not fields else extractor
            found = ex.extract(sid, text, own)
            raws += found
            print(f"  {sid}: {len(found)} proposed")
        except ClaudeUnavailable as e:     # not installed / not logged in: stop, nothing saved
            print(f"STOPPED: {e}\nLog in with `claude`, then /login, and run again.")
            return 2
        except Exception as e:  # noqa: BLE001 - report and continue with the other sources
            failed.append(sid)
            print(f"  {sid}: FAILED ({e})")
    doc = build_fact_file(args.programme, raws, fields, SOURCES_DIR, _load("sources.yaml"))
    doc["failed_sources"] = failed
    out = ROOT / "data" / "facts" / f"{args.programme}.json"
    previous = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    doc = merge_with_previous(doc, previous, fields, failed, _load("sources.yaml"),
                              SOURCES_DIR)
    # the pipeline decides every fact itself and logs why (docs/decision_log.md)
    from pipeline.decisions import DECISIONS_DIR
    from pipeline.fact_decide import auto_decide, log_new_decisions
    prog = next(p for p in _load("programmes.yaml")["programmes"] if p["slug"] == args.programme)
    doc, decisions = auto_decide(doc, fields, SOURCES_DIR, prog.get("degree", ""),
                                 _load("settings.yaml").get("top_facts") or [])
    logged = log_new_decisions(DECISIONS_DIR, args.programme, decisions)
    reasons = {d["subject"]: d for d in decisions}
    for f in doc["facts"]:                 # the report shows why, next to each fact
        if f["id"] in reasons:
            f["decision"], f["decision_reason"] = (reasons[f["id"]]["action"],
                                                   reasons[f["id"]]["reason"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    from pipeline.decisions import load_decisions, open_exceptions
    still_open = [e for e in open_exceptions(load_decisions(DECISIONS_DIR, args.programme))
                  if e["step"] == "facts"]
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


def cmd_build(args) -> int:
    from pipeline.build.command import build
    from pipeline.llm import ClaudeUnavailable, cached_runner, claude_code_runner

    try:
        code, summary = build(args.programme, cached_runner(claude_code_runner))
    except ClaudeUnavailable as e:
        print(f"STOPPED: {e}")
        return 3
    except (ValueError, RuntimeError) as e:
        print(f"FAILED: {e}")
        return 1
    print(summary)
    return code


def cmd_add(a) -> int:
    """Add a programme: an existing iu.de page and/or a programme brief (yaml file)."""
    from app.briefs import add_programme_with_brief
    brief, photos = None, {}
    try:
        if a.brief:
            path = Path(a.brief)
            brief = yaml.safe_load(path.read_text(encoding="utf-8"))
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


def cmd_create(a) -> int:
    from pipeline import create
    if a.all:
        return create.main_all(volume=a.volume, approve_usd=a.approve_usd, refresh=a.refresh)
    out = create.create_page(a.programme, log=print, volume=a.volume, approve_usd=a.approve_usd,
                             refresh=a.refresh)
    print(f"Create page {a.programme}: {out['status']}"
          + (f" (stopped at {out['stopped_at']})" if out["stopped_at"] else ""))
    return 0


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
    x.add_argument("--programme", required=True)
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
    c = sub.add_parser("create", help="the whole process for one page: research, facts, "
                       "keywords, write + checks, release decision (stops only for exceptions)")
    target = c.add_mutually_exclusive_group(required=True)
    target.add_argument("--programme", help="one programme slug")
    target.add_argument("--all", action="store_true",
                        help="every programme in config/programmes.yaml (Phase 10)")
    c.add_argument("--volume", choices=("none", "dry-run", "live"), default=None,
                   help="keyword search volume; default: cached volumes only, no paid call")
    c.add_argument("--approve-usd", type=float, default=None,
                   help="the user's spend cap for --volume live")
    c.add_argument("--refresh", action="store_true",
                   help="fetch every page again (default: reuse intact saved snapshots)")
    c.set_defaults(func=cmd_create)
    b = sub.add_parser("build", help="write, check and render one programme page")
    b.add_argument("--programme", required=True)
    b.set_defaults(func=cmd_build)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
