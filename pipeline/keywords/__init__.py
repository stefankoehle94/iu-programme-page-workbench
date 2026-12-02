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
    from pipeline.keywords.dataforseo import (Budget, DataForSEOProvider, VolumeCache,
                                              default_env_files, load_credentials, main_checkout)
    shared = main_checkout(root)          # one ledger and cache for all worktrees (one account)
    provider = DataForSEOProvider(
        vcfg, load_credentials(default_env_files(root)),
        Budget(shared / vcfg["ledger"], vcfg["total_cap_usd"], vcfg["per_run_cap_usd"]),
        VolumeCache(shared / vcfg["cache_dir"], vcfg["cache_days"], vcfg["location_code"],
                    vcfg["language_code"]),
        dry_run=(volume == "dry-run"), approved_usd=approve_usd, cache_only=(volume == "none"))
    if volume == "dry-run":
        facts = json.loads(facts_path.read_text(encoding="utf-8"))["facts"]
        cands = build_candidates(prog, templates, root / "data" / "sources", sections)
        kws = volume_shortlist(cands, facts, templates, build["allowed_statuses"], max_kw)
        return {"dry_run": provider.plan(kws), "keywords": kws}
    from pipeline.decisions import DECISIONS_DIR
    decisions_dir = DECISIONS_DIR if root == ROOT else root / "data" / "decisions"
    return run_keywords(prog, facts_path=facts_path, sources_dir=root / "data" / "sources",
                        templates=templates, section_keys=set(sections),
                        allowed_statuses=build["allowed_statuses"], provider=provider,
                        out_dir=root / "data" / "keywords", decisions_dir=decisions_dir,
                        sections=sections, max_keywords=max_kw)
