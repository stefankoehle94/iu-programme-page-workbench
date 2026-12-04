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


def section_heading_words(path: Path = ROOT / "config" / "build.yaml") -> dict[str, set | None]:
    """Section key -> the words its heading may use (heading, heading_template without
    {programme}, global and per-section heading_words); None if it has no heading."""
    from pipeline.build.inputs import heading_word_set
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    common = set(data.get("heading_words") or [])
    out: dict[str, set | None] = {}
    for s in data["sections"]:
        head, tpl = s.get("heading"), (s.get("heading_template") or "").replace("{programme}", " ")
        if not head and not tpl.strip():
            out[s["key"]] = None
        else:
            out[s["key"]] = (heading_word_set(head) | heading_word_set(tpl) | common
                             | set(s.get("heading_words") or []))
    return out


def programme_words(programme: dict) -> set[str]:
    """Words of the programme's name and search names (they may always stand in a heading)."""
    from pipeline.build.inputs import heading_word_set
    words = heading_word_set(programme.get("name"))
    for n in programme.get("search_names") or []:
        words |= heading_word_set(n)
    return words


def placeable_target(target: str, section: str, keyword: str, prog_words: set[str],
                     words: dict[str, set | None]) -> str:
    """Page builder rule: a keyword may target a heading only if its words, minus the
    programme's, all fit that section's heading words; otherwise it goes into the text."""
    from pipeline.build.inputs import heading_word_set
    if target != "heading" or section not in words:
        return target
    allowed = words[section]
    if allowed is None or not (heading_word_set(keyword) - prog_words) <= allowed:
        return "section"
    return target


def _end_section() -> str:
    """The section that closes the page with the primary CTA (config/build.yaml end_section)."""
    from pipeline.build.inputs import load_build_config
    return load_build_config().get("end_section") or "next_step"


END_SECTION = _end_section()


def _section(topic_cfg: dict, target: str) -> str:
    if target in HEAD_TARGETS:
        return "head"
    if target == "cta":
        return END_SECTION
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


def not_for_degree(degree) -> set[str]:
    """Fact fields that do not apply to this degree (config/fact_fields.yaml `degrees`), e.g.
    Abitur fields on a Master. An unknown degree level excludes nothing."""
    from pipeline.facts import fields_for_degree, load_fields
    fields = load_fields()
    return {f["key"] for f in fields} - {f["key"] for f in fields_for_degree(fields, degree)}


def _template_applies(t: dict, level: str | None, excluded: set[str]) -> bool:
    if level and t.get("degrees") and level not in t["degrees"]:
        return False
    return not any(n["field"] in excluded for n in t["needs"])


def _field_topics() -> dict:
    """fact field -> its deciding question topic (config/fact_fields.yaml)."""
    data = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8")) or {}
    return {f["key"]: f.get("question") for f in data.get("fields") or [] if isinstance(f, dict)}


def _match_topic(question: str, topics: dict, sections: dict, excluded: set[str] = frozenset()):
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
            # a section can hold several topics (cost_time: cost and time, 2026-12-04): only
            # the section's fields of THIS topic (config/fact_fields.yaml `question`) answer it
            topic_of = _field_topics()
            fields = [f for f in sections.get(cfg["section"], []) if topic_of.get(f) == topic] \
                if any(_has_word(h, q) for h in hints) else []
        fields = [f for f in fields if f not in excluded]     # only fields of this degree
        if fields:
            return topic, list(dict.fromkeys(fields))
    return None


def build_candidates(programme: dict, templates: dict, sources_dir: Path,
                     sections: dict[str, list[str]] | None = None) -> list[dict]:
    sections = build_sections() if sections is None else sections
    words = section_heading_words()
    prog_words = programme_words(programme)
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
    from pipeline.facts import degree_level
    level, excluded = degree_level(programme.get("degree")), not_for_degree(programme.get("degree"))
    applicable = [t for t in templates["templates"] if _template_applies(t, level, excluded)]
    search_names = [n.strip() for n in programme.get("search_names") or [] if n.strip()]
    variants = [(t, name.lower(), f"template:{t['pattern']}") for t in applicable]
    variants += [(t, n.lower(), f"template:{t['pattern']} (search name {n})")
                 for n in search_names for t in applicable
                 if "{name}" in t["pattern"] and "{Name}" not in t["pattern"]]
    for t, spelled, source in variants:
        if t["topic"] not in topics:
            raise ValueError(f"template {t['pattern']!r}: topic {t['topic']!r} is not in topics")
        section = _section(topics[t["topic"]], t["target"])
        add({"keyword": t["pattern"].replace("{name}", spelled).replace("{Name}", name),
             "topic": t["topic"], "search_intent": t["search_intent"],
             "target": placeable_target(t["target"], section,
                                        t["pattern"].replace("{name}", spelled), prog_words, words),
             "section": section,
             "needs": [dict(n) for n in t["needs"]], "needs_mode": t.get("needs_mode", "all"),
             "primary_candidate": bool(t.get("primary_candidate", False)),
             "source": source})

    for d in _own_snapshots(programme["slug"], sources_dir):
        text = (d / "text.txt").read_text(encoding="utf-8")
        for q in re.findall(r"^F: (.+)$", text, re.M):
            q = re.sub(r"\s+", " ", q).strip()
            match = _match_topic(q, topics, sections, excluded)
            if match is None:
                continue
            topic, fields = match
            add({"keyword": q, "topic": topic, "search_intent": "informational", "target": "faq",
                 "section": topics[topic]["section"], "needs": [{"field": f} for f in fields],
                 "needs_mode": "any", "primary_candidate": False, "source": d.name})
    return out
