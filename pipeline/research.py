"""Facts research on request (agreed with Build pages, 2026-12-03, for the user's "run loops
until release-worthy" plan).

When a page build stops because a fact is missing, Build pages calls research(slug, fields).
It answers per field:
  found           a live fact exists (fact_ids given); a field already found costs no run
  not_found       allowed sources were checked, nothing matched: a gap, no user card
  needs_hand_save the source is hand-saved only: the user saves url as file (a user card)
  needs_approval  no allowed host or source rule can prove the field, or its rule says the user
                  must approve one: a user card
Only allowed hosts are used (config/sources.yaml); the normal facts step runs at most once per
call. Its LLM extraction is cached, so unchanged pages cost nothing. Each call is logged to
data/requests/<slug>__facts.result.json.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

from pipeline.facts import load_fields

ROOT = Path(__file__).resolve().parent.parent
LIVE = ("auto_accepted", "approved")
STATUSES = ("found", "not_found", "needs_hand_save", "needs_approval")


def _doc(root: Path, slug: str) -> dict:
    path = Path(root) / "data" / "facts" / f"{slug}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"facts": []}


def _live_ids(doc: dict, field: str) -> list[str]:
    return [f["id"] for f in doc.get("facts", [])
            if f.get("field") == field and f.get("status") in LIVE]


def _hosts_for(field: str, sources_cfg: dict) -> list[str]:
    hosts = [h for h, keys in (sources_cfg.get("independent_fields") or {}).items()
             if field in (keys or [])]
    hosts += [p for p, keys in (sources_cfg.get("independent_paths") or {}).items()
              if field in (keys or [])]
    return hosts


def classify(field: dict, doc: dict, sources_cfg: dict, rules: list[dict]) -> dict:
    key = field["key"]
    ids = _live_ids(doc, key)
    if ids:
        return {"status": "found", "fact_ids": ids}
    wait = (doc.get("waiting_for_hand_saved") or {}).get(key)
    if wait:
        return {"status": "needs_hand_save", "url": wait[0]["url"], "file": wait[0]["file"],
                "reason": f"save {wait[0]['url']} by hand as {wait[0]['file']}, then run "
                          "the facts step again"}
    if field.get("authority") == "external":
        mine = [r for r in rules if key in (r.get("fields") or [])]
        live = [r for r in mine if r.get("kind") != "disabled"]
        if not _hosts_for(key, sources_cfg):
            return {"status": "needs_approval",
                    "reason": f"no allowed official host may prove '{key}' "
                              "(config/sources.yaml independent_fields); the user must approve one"}
        if mine and not live and any("approv" in (r.get("reason") or "").lower() for r in mine):
            return {"status": "needs_approval",
                    "reason": "; ".join(r.get("reason") or "" for r in mine)}
        return {"status": "not_found",
                "reason": "allowed official sources checked, no matching statement"
                          + ("; " + "; ".join(r["reason"] for r in mine if r.get("reason"))
                             if mine and not live else "")}
    return {"status": "not_found",
            "reason": "IU's own owner pages were read again; none states it"}


def _default_runner(slug: str) -> None:
    """The normal facts step for one programme, with fresh IU snapshots (allowed hosts only)."""
    from argparse import Namespace

    from pipeline import run
    run.cmd_facts(Namespace(programme=slug, all=False, fetch=True, dry_run=False))


def research(slug: str, fields: list[str], root: Path | None = None, run_facts=None,
             sources_cfg: dict | None = None, rules: list[dict] | None = None) -> dict:
    """{field: {status, reason?, fact_ids?, url?, file?}}. Unknown field keys raise ValueError."""
    root = Path(root or ROOT)
    by_key = {f["key"]: f for f in load_fields()}
    unknown = [k for k in fields if k not in by_key]
    if unknown:
        raise ValueError(f"unknown fact fields: {unknown} (config/fact_fields.yaml)")
    if sources_cfg is None:
        sources_cfg = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    if rules is None:
        from pipeline.discover import load_rules
        rules = load_rules()
    doc = _doc(root, slug)
    ran = False
    if any(not _live_ids(doc, k) for k in fields):
        (run_facts or _default_runner)(slug)
        doc, ran = _doc(root, slug), True
    results = {k: classify(by_key[k], doc, sources_cfg, rules) for k in fields}
    log = root / "data" / "requests" / f"{slug}__facts.result.json"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps({"slug": slug, "fields": list(fields), "ran_facts_step": ran,
                               "results": results,
                               "at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    return results


def exit_code(results: dict) -> int:
    """0 all found · 3 some not found (gaps, no card) · 4 at least one needs the user."""
    st = {r["status"] for r in results.values()}
    if st & {"needs_hand_save", "needs_approval"}:
        return 4
    return 3 if "not_found" in st else 0

