"""Keyword candidates: search phrase templates per topic + FAQ questions from the
programme's own snapshots. A candidate is only an idea; pick.py decides if facts back it."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from pipeline.fetch import verify_snapshot

ROOT = Path(__file__).resolve().parents[2]
HEAD_TARGETS = {"title", "h1", "meta"}


def build_sections(path: Path = ROOT / "config" / "build.yaml") -> dict[str, list[str]]:
    """Page section key -> fact fields, from config/build.yaml."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return {s["key"]: list(s.get("fields") or []) for s in data["sections"]}


def section_headings(path: Path = ROOT / "config" / "build.yaml") -> dict[str, bool]:
    """Page section key -> True if the section has a heading (heading or heading_template)."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return {s["key"]: bool(s.get("heading") or s.get("heading_template")) for s in data["sections"]}


def placeable_target(target: str, section: str, headings: dict[str, bool]) -> str:
    """A heading keyword in a section without a heading goes into that section's text."""
    if target == "heading" and section in headings and not headings[section]:
        return "section"
    return target


def _section(topic_cfg: dict, target: str) -> str:
    if target in HEAD_TARGETS:
        return "head"
    if target == "cta":
        return "next_step"
    return topic_cfg["section"]


def _own_snapshots(slug: str, sources_dir: Path):
    base = Path(sources_dir)
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        meta = d / "meta.json"
        if d.is_dir() and meta.exists() and not verify_snapshot(d):
            if json.loads(meta.read_text(encoding="utf-8")).get("programme") == slug:
                yield d


def _has_word(hint: str, text: str) -> bool:
    """Hint at the start of a word ("finanz" matches "Finanzierung", "nc" not "Chancen")."""
    return re.search(rf"(?<!\w){re.escape(hint.lower())}", text) is not None


def _match_topic(question: str, topics: dict, sections: dict):
    """First topic with a hint in the question -> (topic, fact fields that can answer it).

    hints as a dict {word: [fields]} name the answering fields; as a plain list, any field of
    the topic's section may answer.
    """
    q = question.lower()
    for topic, cfg in topics.items():
        hints = cfg.get("hints") or {}
        if isinstance(hints, dict):
            fields = [f for h, fs in hints.items() if _has_word(h, q) for f in fs]
        else:
            fields = sections.get(cfg["section"], []) if any(_has_word(h, q) for h in hints) else []
        if fields:
            return topic, list(dict.fromkeys(fields))
    return None


def build_candidates(programme: dict, templates: dict, sources_dir: Path,
                     sections: dict[str, list[str]] | None = None) -> list[dict]:
    sections = build_sections() if sections is None else sections
    headings = section_headings()
    topics = templates["topics"]
    name = programme["name"]
    out, seen = [], set()

    def add(c: dict):
        key = c["keyword"].lower()
        if key not in seen:
            seen.add(key)
            out.append(c)

    # Search names: short names people type instead of the full name (config/programmes.yaml
    # search_names, e.g. an abbreviation). Used for search phrases only; questions keep the
    # full name. Same facts back them; search volume decides which one leads.
    search_names = [n.strip() for n in programme.get("search_names") or [] if n.strip()]
    variants = [(t, name.lower(), f"template:{t['pattern']}") for t in templates["templates"]]
    variants += [(t, n.lower(), f"template:{t['pattern']} (search name {n})")
                 for n in search_names for t in templates["templates"]
                 if "{name}" in t["pattern"] and "{Name}" not in t["pattern"]]
    for t, spelled, source in variants:
        if t["topic"] not in topics:
            raise ValueError(f"template {t['pattern']!r}: topic {t['topic']!r} is not in topics")
        section = _section(topics[t["topic"]], t["target"])
        add({"keyword": t["pattern"].replace("{name}", spelled).replace("{Name}", name),
             "topic": t["topic"], "search_intent": t["search_intent"],
             "target": placeable_target(t["target"], section, headings),
             "section": section,
             "needs": [dict(n) for n in t["needs"]], "needs_mode": t.get("needs_mode", "all"),
             "primary_candidate": bool(t.get("primary_candidate", False)),
             "source": source})

    for d in _own_snapshots(programme["slug"], sources_dir):
        text = (d / "text.txt").read_text(encoding="utf-8")
        for q in re.findall(r"^F: (.+)$", text, re.M):
            q = re.sub(r"\s+", " ", q).strip()
            match = _match_topic(q, topics, sections)
            if match is None:
                continue
            topic, fields = match
            add({"keyword": q, "topic": topic, "search_intent": "informational", "target": "faq",
                 "section": topics[topic]["section"], "needs": [{"field": f} for f in fields],
                 "needs_mode": "any", "primary_candidate": False, "source": d.name})
    return out
