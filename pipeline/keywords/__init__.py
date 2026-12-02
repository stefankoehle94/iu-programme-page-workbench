"""Keyword service (Workbench step 4): candidates -> fact backing -> volume -> pick -> log -> file.

No fact, no keyword. No data source, no volume number. See docs/keyword_loop.md.
Entry point for other code: run_for_programme(slug, volume="none" | "dry-run" | "live").
"""
from __future__ import annotations

import json
from pathlib import Path

VOLUME_MODES = ("none", "dry-run", "live")


def run_for_programme(slug: str, *, volume: str = "none", root: Path | None = None,
                      approve_usd: float | None = None) -> dict:
    """Run the keyword step for one programme with the project's config.

    volume "none": no paid call (free); volumes already saved in the cache are used. "live": DataForSEO within the budget caps
    (config/keyword_volume.yaml). "dry-run": writes nothing, calls nothing; returns
    {"dry_run": <cost plan>, "keywords": [...]} for the keywords that would be looked up.
    Otherwise returns the keyword file (data/keywords/<slug>.json) as a dict.
    approve_usd: for "live", the amount the user approved after the dry run; a call whose
    estimate is higher is not sent. The budget caps apply in any case.
    Raises ValueError for an unknown slug or mode, or when the file check fails.
    """
    if volume not in VOLUME_MODES:
        raise ValueError(f"volume must be one of {VOLUME_MODES}, got {volume!r}")
    import yaml

    from pipeline.keywords.candidates import ROOT, build_candidates, build_sections
    from pipeline.keywords.service import run_keywords, volume_shortlist

    root = Path(root or ROOT)
    cfg = lambda p: yaml.safe_load((root / p).read_text(encoding="utf-8"))
    prog = next((p for p in cfg("config/programmes.yaml")["programmes"] if p["slug"] == slug),
                None)
    if prog is None:
        raise ValueError(f"unknown programme {slug!r} (config/programmes.yaml)")
    build, templates = cfg("config/build.yaml"), cfg("config/keyword_templates.yaml")
    sections = build_sections(root / "config" / "build.yaml")
    facts_path = root / "data" / "facts" / f"{slug}.json"
    if not facts_path.exists():
        raise ValueError(f"no facts for {slug!r} yet ({facts_path.relative_to(root)} missing): "
                         "run the facts step first. Keywords need facts to back them.")
    vcfg = cfg("config/keyword_volume.yaml")
    max_kw = vcfg["max_keywords_per_run"]

    # One provider for every mode; the mode limits what it may do.
    from pipeline.decisions import DECISIONS_DIR
    from pipeline.keywords import spend
    from pipeline.keywords.dataforseo import (Budget, DataForSEOProvider, VolumeCache,
                                              default_env_files, load_credentials, main_checkout,
                                              norm)
    decisions_dir = DECISIONS_DIR if root == ROOT else root / "data" / "decisions"
    shared = main_checkout(root)          # one ledger and cache for all worktrees (one account)
    creds = load_credentials(default_env_files(root))

    def provider(**mode):
        return DataForSEOProvider(
            vcfg, creds,
            Budget(shared / vcfg["ledger"], vcfg["total_cap_usd"], vcfg["per_run_cap_usd"]),
            VolumeCache(shared / vcfg["cache_dir"], vcfg["cache_days"], vcfg["location_code"],
                        vcfg["language_code"]), **mode)

    facts = json.loads(facts_path.read_text(encoding="utf-8"))["facts"]
    cands = build_candidates(prog, templates, root / "data" / "sources", sections)
    kws = volume_shortlist(cands, facts, templates, build["allowed_statuses"], max_kw)
    quiet = vcfg.get("decline_quiet_days", spend.DEFAULT_QUIET_DAYS)
    if not isinstance(quiet, int) or isinstance(quiet, bool) or quiet < 1:
        raise ValueError("config/keyword_volume.yaml decline_quiet_days must be a whole number >= 1")
    declined = spend.declined_keywords(decisions_dir, slug, quiet)
    payable = [k for k in kws if norm(k) not in declined]      # never ask or pay for skipped ones
    plan = provider(dry_run=True).plan(payable)      # what a paid call would cost now
    if volume == "dry-run":
        return {"dry_run": plan, "keywords": kws}
    caps = {"total_cap_usd": vcfg["total_cap_usd"], "per_run_cap_usd": vcfg["per_run_cap_usd"]}
    askable = bool(plan["to_fetch"]) and plan["block_reason"] in (None, "dry run")

    approval = None
    if volume == "live" and approve_usd is None:     # the Workbench path: approval from the log
        approval = spend.usable_approval(decisions_dir, slug, plan["to_fetch"],
                                         plan["estimate_usd"], caps=caps)
    if volume == "none" or (volume == "live" and approve_usd is None and approval is None):
        prov = provider(cache_only=True)              # free: saved volumes only
    else:
        prov = provider(approved_usd=approval["evidence"]["amount_usd"] if approval
                        else approve_usd)
        prov.allowed_keywords = ((set(approval["evidence"]["keywords"]) if approval
                                  else {norm(k) for k in kws}) - declined)
    spent_before = prov.budget.spent() if not prov.cache_only else None
    try:
        doc = run_keywords(prog, facts_path=facts_path, sources_dir=root / "data" / "sources",
                           templates=templates, section_keys=set(sections),
                           allowed_statuses=build["allowed_statuses"], provider=prov,
                           out_dir=root / "data" / "keywords", decisions_dir=decisions_dir,
                           sections=sections, max_keywords=max_kw, declined=declined)
    finally:                     # money spent counts against the approval, even if the run fails
        if approval is not None:
            cost = round(prov.budget.spent() - spent_before, 6)
            if cost > 0:
                spend.mark_used(decisions_dir, slug, approval, cost)
    if (approval is None and approve_usd is None and creds is not None and askable
            and volume in ("none", "live")):
        spend.request_approval(decisions_dir, slug, plan, quiet_days=quiet)   # user decides
    return doc
