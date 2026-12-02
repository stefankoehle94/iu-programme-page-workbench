"""python -m pipeline.keywords <slug> : run the keyword service for one programme."""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

from pipeline.decisions import DECISIONS_DIR
from pipeline.keywords.candidates import ROOT, build_sections
from pipeline.keywords.service import run_keywords
from pipeline.keywords.volume import NoVolumeProvider


def main(slug: str) -> None:
    cfg = lambda p: yaml.safe_load((ROOT / p).read_text(encoding="utf-8"))
    prog = next((p for p in cfg("config/programmes.yaml")["programmes"] if p["slug"] == slug), None)
    if prog is None:
        sys.exit(f"unknown programme {slug!r} (config/programmes.yaml)")
    build = cfg("config/build.yaml")
    sections = build_sections()
    doc = run_keywords(prog, facts_path=ROOT / "data" / "facts" / f"{slug}.json",
                       sources_dir=ROOT / "data" / "sources",
                       templates=cfg("config/keyword_templates.yaml"),
                       section_keys=set(sections), allowed_statuses=build["allowed_statuses"],
                       provider=NoVolumeProvider(), out_dir=ROOT / "data" / "keywords",
                       decisions_dir=DECISIONS_DIR, sections=sections)
    for k in doc["keywords"]:
        print(f"{k['priority']:<10} {k['target']:<8} {k['section']:<12} {k['keyword']}")
    print(f"{len(doc['keywords'])} keywords -> data/keywords/{slug}.json")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else sys.exit("usage: python -m pipeline.keywords <slug>"))
