"""An empty root plus an in-process Create-page runner (RESET 2026-12-02, guard test).

    make_root(dest) -> Path        config/ + templates/ root whose data/ holds ONLY the brief
                                   of the made-up programme (tests/fixtures/demo_root.py)
    in_process_runner(root, model_runner=None) -> runner(step, args) -> (code, output)

Why in-process (engineering decision, logged here): the real `create` steps run as
subprocesses of `python -m pipeline...` bound to the repo's own ROOT, and fetch / extract /
write call the network and real models. The guard must run offline against an empty tmp
root, so each step here calls the same functions the CLI step calls, with the root passed in:
  research  brief_source.snapshot_brief          (the brief is the programme's only source)
  facts     brief_raws -> build_fact_file -> auto_decide -> log_new_decisions
  images    images.select.run(root=...)
  seo       keywords.run_for_programme(volume="none", root=...)   (cache only, never paid)
  write     build.command.build(root=..., fake models)
No fact is typed in here: every fact comes out of the brief through the pipeline.
"""
from __future__ import annotations

import io
import json
import shutil
import traceback
from contextlib import redirect_stdout
from pathlib import Path

import yaml

from tests.fixtures import demo_root as demo

REPO = Path(__file__).resolve().parents[2]
SLUG = demo.SLUG

# The brief, keyed by fact field (what a programme owner types into the intake).
BRIEF_FIELDS = {
    "degree": [{"model": None, "text": demo.SENTENCES["degree"]}],
    "state_recognition": [{"model": None, "text": demo.SENTENCES["state_recognition"]}],
    "admission_abitur": [{"model": None, "text": demo.SENTENCES["admission_abitur"]}],
    "study_start": [{"model": None, "text": demo.SENTENCES["study_start"]}],
    "price": [{"model": "Fernstudium Vollzeit", "text": demo.SENTENCES["price_vollzeit"]}],
    "duration": [{"model": "Fernstudium Vollzeit", "text": demo.SENTENCES["duration_vollzeit"]}],
}


def make_root(dest) -> Path:
    root = Path(dest)
    if root.exists() and any(root.iterdir()):
        raise ValueError(f"{root} is not empty")
    shutil.copytree(REPO / "config", root / "config")
    shutil.copytree(REPO / "templates", root / "templates")   # code-side: the page templates
    models = yaml.safe_load((root / "config/models.yaml").read_text(encoding="utf-8"))
    models["agents"].update({**demo.FAKE_MODELS, "fresh_check": demo.FAKE_MODELS["judge"]})
    (root / "config/models.yaml").write_text(yaml.safe_dump(models), encoding="utf-8")
    (root / "config/programmes.yaml").write_text(yaml.safe_dump(
        {"programmes": [{"slug": SLUG, "name": demo.NAME, "degree": demo.DEGREE,
                         "hub_url": None}]}, allow_unicode=True), encoding="utf-8")
    brief = {"programme": SLUG, "name": demo.NAME, "degree": demo.DEGREE,
             "provided_by": "IU Studiengangsleitung", "provided_at": "2026-12-02",
             "fields": BRIEF_FIELDS, "images": {"mode": "none"}}
    (root / "data/briefs").mkdir(parents=True)
    (root / f"data/briefs/{SLUG}.yaml").write_text(
        yaml.safe_dump(brief, allow_unicode=True, sort_keys=False), encoding="utf-8")
    # the IU site's own images/fonts (shared design assets, no programme in them)
    shutil.copytree(REPO / "tests/fixtures/site_assets", root / "data/images/_site")   # frozen copy of the committed site assets
    return root


def _cfg(root: Path, name: str) -> dict:
    return yaml.safe_load((root / "config" / name).read_text(encoding="utf-8")) or {}


def _research(root: Path, slug: str) -> int:
    from pipeline.brief_source import snapshot_brief
    sid, problems = snapshot_brief(slug, root / "data/briefs", root / "data/sources",
                                   roles=_cfg(root, "briefs.yaml").get("provided_by_roles"))
    for p in problems:
        print(f"BRIEF REFUSED: {p}")
    print(f"brief source: {sid}")
    return 0 if sid else 1


def _facts(root: Path, slug: str) -> int:
    from pipeline.brief_source import brief_raws
    from pipeline.fact_decide import auto_decide, log_new_decisions
    from pipeline.facts import (build_fact_file, fields_for_degree, load_fields,
                                top_facts_for)
    sources = root / "data/sources"
    sid = f"src_brief-{slug}"
    prog = next(p for p in _cfg(root, "programmes.yaml")["programmes"] if p["slug"] == slug)
    all_fields = load_fields(root / "config/fact_fields.yaml")
    fields = fields_for_degree(all_fields, prog.get("degree", ""))
    raws = brief_raws(slug, root / "data/briefs", sid)
    doc = build_fact_file(slug, raws, fields, sources, _cfg(root, "sources.yaml"))
    doc.update(failed_sources=[], degree=prog.get("degree", ""),
               brief={"source_id": sid, "problems": []}, source_rules=[], discovery_none={})
    doc, decisions = auto_decide(doc, fields, sources, prog.get("degree", ""),
                                 top_facts_for(_cfg(root, "settings.yaml").get("top_facts") or [],
                                               prog.get("degree", ""), all_fields))
    log_new_decisions(root / "data/decisions", slug, decisions)
    out = root / f"data/facts/{slug}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"facts: {len(doc['facts'])} · rejected: {len(doc['rejected'])} · "
          f"gaps: {[g['field'] for g in doc['gaps']]}")
    return 0


def _images(root: Path, slug: str) -> int:
    from pipeline.images import select
    summary = select.run([slug], root=root)
    problems = (summary.get(slug) or {}).get("problems") or []
    for p in problems:
        print(f"IMAGE PROBLEM: {p}")
    return 0


def _seo(root: Path, slug: str) -> int:
    from pipeline.keywords import run_for_programme
    doc = run_for_programme(slug, volume="none", root=root)
    print(f"keywords: {len(doc.get('keywords') or [])}")
    return 0


def in_process_runner(root: Path, model_runner=None):
    """runner(step, args) for pipeline.create.create_page, working on `root`."""
    def write(root: Path, slug: str) -> int:
        from pipeline.build.command import build
        runner = model_runner
        if runner is None:
            from tests.test_phase5_offline import EchoRunner
            runner = EchoRunner()
        code, summary = build(slug, runner, root=root)
        print(summary)
        return code

    steps = {"research": _research, "facts": _facts, "images": _images, "seo": _seo,
             "write": write}

    def run(step: str, args: list[str]) -> tuple[int, str]:
        slug = args[args.index("--programme") + 1] if "--programme" in args else args[-1]
        buf = io.StringIO()
        with redirect_stdout(buf):
            try:
                code = steps[step](Path(root), slug)
            except Exception:           # noqa: BLE001 - a crash is a failed step, shown in full
                traceback.print_exc(file=buf)
                code = 9
        return code, buf.getvalue()
    return run
