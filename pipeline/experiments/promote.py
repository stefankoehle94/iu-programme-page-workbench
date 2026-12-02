"""Auto-promote A/B winners (decided by the user 2026-12-02; docs/experiment_plan.md).

A clear winner under the frozen rule goes live by itself and is logged; the user can overrule
afterwards (`overrule`). Option A (the user, 2026-12-02): only results from REAL visitors may
take a variant live. A SIMULATED winner is logged "would_promote" and waits for the user like
any normal version (ready_to_publish).

Before anything goes live, everything is checked again on the CURRENT page and facts: the
frozen plan is unchanged, the page is the one that was tested, the page is released with no
blocking exception, the stored order still fits the page, and all 6 proposal gates pass.
"Live" for a flow variant = status "live" in variants/<slug>.yaml (no server reads that file
yet). A winner that is not a flow variant (Test 1: our default page) is already live: logged.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

import yaml

from pipeline.build.render import render
from pipeline.decisions import append_decision, load_decisions, open_exceptions
from pipeline.experiments import propose
from pipeline.experiments.plan import plan_hash
from pipeline.experiments.run import RELEASED, _page_exceptions

STEP = "tracking"


def page_hash(page: dict) -> str:
    blob = json.dumps(page, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def order_hash(section_order: list[str]) -> str:
    """Fingerprint of a flow variant as tested: its section order."""
    return hashlib.sha256(json.dumps(list(section_order)).encode("utf-8")).hexdigest()


def _load_variants(path: Path) -> dict | None:
    path = Path(path)
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else None


def _save_variants(path: Path, doc: dict) -> None:
    """Temp file + rename, so the file is never half written."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False))
    os.replace(tmp, path)


def _find(doc: dict | None, vid: str) -> dict | None:
    return next((v for v in (doc or {}).get("variants") or [] if v.get("id") == vid), None)


def _append_once(decisions_dir: Path, slug: str, **kw) -> dict:
    """Append a decision unless the same action/subject/reason is already the latest for it."""
    for d in reversed(load_decisions(decisions_dir, slug)):
        if d["subject"] == kw["subject"] and d["action"] not in ("exception", "resolve"):
            if (d["action"], d["reason"]) == (kw["action"], kw["reason"]):
                return d
            break
    return append_decision(decisions_dir, slug, step=STEP, **kw)


def _ready(decisions_dir: Path, slug: str, vid: str) -> list[dict]:
    return [e for e in open_exceptions(load_decisions(decisions_dir, slug))
            if e["exception_kind"] == "ready_to_publish" and e["subject"] == vid]


def _ensure_ready(decisions_dir: Path, slug: str, vid: str, reason: str, at) -> None:
    if not _ready(decisions_dir, slug, vid):
        append_decision(decisions_dir, slug, step=STEP, subject=vid, action="exception",
                        exception_kind="ready_to_publish", reason=reason,
                        evidence={"variant": vid}, at=at)


def _apply_order(page: dict, order: list[str]) -> dict | None:
    secs = {s["key"]: s for s in page.get("sections") or []}
    if not order or sorted(order) != sorted(secs):
        return None
    out = json.loads(json.dumps(page))
    by_key = {s["key"]: s for s in out["sections"]}
    out["sections"] = [by_key[k] for k in order]
    return out


def _overruled(decisions_dir: Path, slug: str, subject: str) -> bool:
    return any(d["who"] == "user" and d["action"] == "restore" and d["subject"] == subject
               for d in load_decisions(decisions_dir, slug))


def _checks(plan, result, page, page_report, variant, facts_by_id, allowed, source_urls,
            sources_cfg, rules, current_spec, current_rule, decisions_dir, slug) -> list[dict]:
    rows = []

    def add(name, ok, detail):
        rows.append({"name": name, "passed": bool(ok), "detail": detail})

    sim = result.get("simulated")
    known = isinstance(sim, bool)
    add("visitor_source", known,
        ("simulated visitors" if sim else "real visitors") if known
        else "not run: unknown visitor source (the result must say simulated true or false)")
    tested_order = (result.get("variant_hashes") or {}).get(variant.get("id"))
    if not tested_order:
        add("variant_unchanged", False, "not run: the test result has no fingerprint of "
            "the tested variant")
    else:
        same = tested_order == order_hash(variant.get("section_order") or [])
        add("variant_unchanged", same, "the variant is the one that was tested" if same
            else "the variant's section order changed since the test ran")

    same_plan = plan.get("hash") == plan_hash(current_spec, current_rule)
    add("plan_unchanged", same_plan, "frozen plan matches the current config" if same_plan
        else "the experiment config changed after the test was frozen")
    tested = result.get("page_hash")
    if not tested:
        add("page_unchanged", False, "not run: the test result has no page hash")
    else:
        same = tested == page_hash(page)
        add("page_unchanged", same, "the default page is the one that was tested" if same
            else "the default page changed since the test ran")
    if not page_report:
        add("page_released", False, "not run: no build report for the default page")
    else:
        st = page_report.get("status")
        add("page_released", st == RELEASED, f"build status '{st}'")
    blocking, ignored = _page_exceptions(Path(decisions_dir), slug, page_report)
    add("no_blocking_exceptions", not blocking,
        "none open" + (f" ({len(ignored)} from older builds not counted)" if ignored else "")
        if not blocking else "open: " + ", ".join(blocking))
    vpage = _apply_order(page, variant.get("section_order") or [])
    add("order_applies", vpage is not None,
        "stored section order fits the current page" if vpage is not None
        else "the stored section order no longer matches the page's sections")
    if vpage is not None:
        html = render(vpage, facts_by_id, source_urls)
        for g in propose.run_proposal_gates(page, vpage, html, facts_by_id, allowed,
                                            source_urls, sources_cfg, rules):
            add(g.name, g.passed, "; ".join(g.issues) or "pass")
    return rows


def promote_winner(plan: dict, result: dict, *, page: dict, page_report: dict | None,
                   facts_by_id: dict, allowed: set, source_urls: dict, sources_cfg: dict,
                   rules: dict, auto_promote: bool, current_spec: dict, current_rule: dict,
                   variants_path: Path, decisions_dir: Path, exp_dir: Path,
                   at: str | None = None) -> dict:
    spec = plan["spec"]
    slug, exp_id = spec["slug"], spec["id"]
    decisions_dir = Path(decisions_dir)
    decision = result.get("decision") or {}
    if decision.get("action") != "winner":
        return {"status": "not_promoted", "checks": [], "decision_id": None,
                "reason": f"No clear winner ({decision.get('action')}): nothing goes live."}
    vid = decision["winner"]
    doc = _load_variants(variants_path)
    variant = _find(doc, vid)
    if variant is None:
        d = _append_once(decisions_dir, slug, subject=f"promote:{exp_id}", action="keep",
                         reason=(f"'{vid}' won and is already the live page; nothing changes."),
                         evidence={"winner": vid, "simulated": bool(result.get("simulated")),
                                   "test": decision.get("evidence", {})}, at=at)
        return {"status": "log_only", "checks": [], "decision_id": d["id"], "reason": d["reason"]}

    subject = f"promote:{exp_id}:{vid}"
    if _overruled(decisions_dir, slug, subject):
        return {"status": "not_promoted", "checks": [], "decision_id": None,
                "reason": f"The user overruled an earlier promotion of '{vid}' from this test; "
                          "it is never promoted again from it."}
    if variant.get("status") == "live":
        if variant.get("promoted_by"):
            return {"status": "promoted", "checks": [], "decision_id": variant["promoted_by"],
                    "reason": f"'{vid}' is already live."}
        return {"status": "not_promoted", "checks": [], "decision_id": None,
                "reason": f"'{vid}' was set live by hand; not touched by auto-promote."}

    checks = _checks(plan, result, page, page_report, variant, facts_by_id, allowed,
                     source_urls, sources_cfg, rules, current_spec, current_rule,
                     decisions_dir, slug)
    bad = [c["name"] for c in checks if not c["passed"]]
    evidence = {"variant": vid, "test": decision.get("evidence", {}), "checks": checks,
                "page_hash": page_hash(page), "plan_hash": plan.get("hash"),
                "simulated": result.get("simulated")}
    wait = (f"'{vid}' won test {exp_id}. Publish it, or leave it.")
    if bad:
        d = _append_once(decisions_dir, slug, subject=subject, action="hold",
                         reason=f"Not promoted: checks failed: {', '.join(bad)}.",
                         evidence=evidence, at=at)
        _ensure_ready(decisions_dir, slug, vid, wait, at)
        return {"status": "not_promoted", "checks": checks, "decision_id": d["id"],
                "reason": d["reason"]}
    if not auto_promote:
        d = _append_once(decisions_dir, slug, subject=subject, action="hold",
                         reason="Not promoted: auto-promote is switched off "
                                "(config/experiments.yaml); it waits for the user.",
                         evidence=evidence, at=at)
        _ensure_ready(decisions_dir, slug, vid, wait, at)
        return {"status": "off", "checks": checks, "decision_id": d["id"], "reason": d["reason"]}
    if result.get("simulated") is not False:   # option A: only an explicit "real" goes live
        d = _append_once(decisions_dir, slug, subject=subject, action="would_promote",
                         reason=(f"SIMULATED visitors: '{vid}' would go live (all checks pass), "
                                 "but simulated results prove nothing about real visitors, so "
                                 "it waits for the user."),
                         evidence=evidence, at=at)
        _ensure_ready(decisions_dir, slug, vid, wait, at)
        return {"status": "would_promote", "checks": checks, "decision_id": d["id"],
                "reason": d["reason"]}

    # Log first, then the file. A promote logged earlier whose file write failed is reused,
    # so a re-run never adds a second promote decision.
    ds = load_decisions(decisions_dir, slug)
    undone = {x.get("overrules") for x in ds}
    d = next((x for x in reversed(ds) if x["subject"] == subject and x["action"] == "promote"
              and x["id"] not in undone), None)
    if d is None:
        d = append_decision(decisions_dir, slug, step=STEP, subject=subject, action="promote",
                            reason=(f"'{vid}' won test {exp_id} on real visitors under the "
                                    "frozen rule and passed every check on the current page "
                                    "and facts; it is live now. The user can overrule this."),
                            evidence=evidence, at=at)
    variant["previous_status"] = variant.get("status")
    variant["status"] = "live"
    variant["promoted_by"] = d["id"]
    _save_variants(variants_path, doc)
    for e in _ready(decisions_dir, slug, vid):
        append_decision(decisions_dir, slug, step=STEP, subject=vid, action="resolve",
                        reason="Promoted automatically as the test's winner.",
                        evidence={"promote": d["id"]}, overrules=e["id"], at=at)
    return {"status": "promoted", "checks": checks, "decision_id": d["id"], "reason": d["reason"]}


def overrule(decision_id: str, reason: str, *, slug: str, variants_path: Path,
             decisions_dir: Path) -> dict:
    """The user takes a promoted variant back. Logged who=user; never promoted again from
    the same test."""
    if not str(reason or "").strip():
        raise ValueError("an overrule needs a reason")
    decisions_dir = Path(decisions_dir)
    ds = load_decisions(decisions_dir, slug)
    d = next((x for x in ds if x["id"] == decision_id), None)
    if d is None:
        raise ValueError(f"unknown decision {decision_id!r}")
    if d["action"] != "promote":
        raise ValueError(f"decision {decision_id!r} is not a promotion ({d['action']})")
    if any(x.get("overrules") == decision_id for x in ds):
        raise ValueError(f"decision {decision_id!r} is already overruled")
    doc = _load_variants(variants_path)
    vid = d["evidence"].get("variant")
    variant = _find(doc, vid)
    restored = (variant.get("previous_status") or "waiting_for_user") if variant else None
    # Log first: even if the file write fails, the overrule already blocks re-promotion.
    rec = append_decision(decisions_dir, slug, step=STEP, subject=d["subject"], action="restore",
                          who="user", overrules=decision_id, reason=reason.strip(),
                          evidence={"variant": vid, "restored_status": restored})
    if variant is not None and variant.get("promoted_by") == decision_id:
        variant["status"] = restored
        variant.pop("previous_status", None)
        variant.pop("promoted_by", None)
        _save_variants(variants_path, doc)
    if vid:
        _ensure_ready(decisions_dir, slug, vid, f"'{vid}' was taken back by the user "
                      "(overrule). Publish it, or leave it.", None)
    return {"variant": vid, "decision": rec["id"], "status": restored}
