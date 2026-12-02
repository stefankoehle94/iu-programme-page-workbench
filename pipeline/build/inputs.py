"""What the writer may use: only facts with an allowed status, grouped by page section.

A section field with no usable fact is a gap. Gaps go to the report, never onto the page.
"""
from __future__ import annotations

import re

from pathlib import Path

import yaml

from pipeline.facts import load_fields

ROOT = Path(__file__).resolve().parents[2]
BUILD_CFG = ROOT / "config" / "build.yaml"


def load_build_config(path: Path | None = None) -> dict:
    return yaml.safe_load(Path(path or BUILD_CFG).read_text(encoding="utf-8"))


def usable_facts(fact_doc: dict, allowed: set) -> list[dict]:
    """Facts whose status is allowed on a page (approved / auto_accepted by default)."""
    return [f for f in fact_doc.get("facts") or [] if f.get("status") in allowed]


def not_for_degree(degree) -> set:
    """Fields config/fact_fields.yaml says do NOT apply to this degree (e.g. the Abitur
    admission for a Master). A field unknown to that file is never in this set (never dropped
    silently); degree None or an unknown level → empty set."""
    if degree is None:
        return set()
    from pipeline.facts import fields_for_degree, load_fields
    fields = load_fields()
    return {f["key"] for f in fields} - {f["key"] for f in fields_for_degree(fields, degree)}


def page_gaps(usable: list[dict], sections: list[dict], degree=None) -> list[dict]:
    """One entry per section field that has no usable fact, except fields that don't apply to
    the degree."""
    present = {f["field"] for f in usable}
    skip = not_for_degree(degree)
    return [{"field": field, "section": s["key"],
             "reason": "no fact with an allowed status"}
            for s in sections for field in s.get("fields") or []
            if field not in present and field not in skip]


def _brief(f: dict) -> dict:
    """The quote is the evidence. The value (the extractor's summary) can say more than the
    quote, so it never reaches the writer, reviser or judge (first real run, 2026-12-02)."""
    return {"id": f["id"], "field": f["field"], "model": f.get("model"), "quote": f["quote"],
            "authority": f.get("authority"),
            "price_kind": (f.get("evidence") or {}).get("price_kind"),
            # a module: compulsory (elective false) modules set a variant apart; every
            # sibling lists the same electives (Fact checking, course plan 2026-12-02)
            **({"elective": bool((f.get("item") or {}).get("elective"))}
               if isinstance(f.get("item"), dict) and "elective" in f["item"] else {})}


HEAD_TARGETS = {"title", "h1", "meta", "head"}
SECTION_TARGETS = {"section", "heading", "cta"}


def is_regular_price(fact: dict) -> bool:
    """IU · 2's price gate marks the regular (struck-through) amount on the fact."""
    return ((fact or {}).get("evidence") or {}).get("price_kind") == "regular"


def _backing_ids(entry: dict, decisions: list[dict]) -> list[str]:
    """The fact ids behind a keyword: the entry's own fact_ids, else the evidence of the
    decision its decision_id names, else of the latest seo pick for that keyword."""
    if entry.get("fact_ids"):
        return list(entry["fact_ids"])
    named = next((d for d in decisions if entry.get("decision_id")
                  and d.get("id") == entry["decision_id"]), None)
    if named is None:
        picks = [d for d in decisions if d.get("step") == "seo" and d.get("action") == "pick"
                 and d.get("subject") == entry.get("keyword")]
        named = max(picks, key=lambda d: d.get("at") or "", default=None)
    return list(((named or {}).get("evidence") or {}).get("fact_ids") or [])


def _gap_backed(entry: dict, usable: list[dict], all_facts: list[dict],
                decisions: list[dict]) -> str | None:
    """Skip reason when every fact behind the keyword is unusable and no usable fact has one of
    their fields; None when it is backed or nothing says what backs it."""
    ids = _backing_ids(entry, decisions)
    if not ids:
        return None
    usable_ids = {f["id"] for f in usable}
    if usable_ids & set(ids):
        return None
    by_id = {f["id"]: f for f in all_facts}
    fields = {by_id[i]["field"] for i in ids if i in by_id}
    from_ids = {_field_in_id(i) for i in ids if i not in by_id} - {None}
    if not fields and not from_ids:
        # Ids unknown to the fact doc and with no readable field: nothing says the fact is a
        # gap, so the section rule decides (code review 2026-12-02).
        return None
    # Field level on purpose (logged in the spec): the skip only decides whether the writer
    # is asked for the keyword; every sentence is still judged against its own quote.
    every = sorted(fields | from_ids)
    if {f["field"] for f in usable} & set(every):
        return None
    note = "; field read from the fact id: the keyword map is older than the facts" \
        if from_ids - fields else ""
    return f"no fact: its backing fact(s) {', '.join(every)} have no usable fact{note}"


def _field_in_id(fact_id: str) -> str | None:
    """The field of a fact id f_{source}_{field}_{model}_{hash} (pipeline/facts.py), matched
    against the config field keys; the longest key wins. None when no key fits."""
    keys = [f["key"] for f in load_fields() if f"_{f['key']}_" in fact_id]
    return max(keys, key=len) if keys else None


def keyword_plan(keyword_map: dict | None, usable: list[dict], sections: list[dict],
                 all_facts: list[dict] | None = None, decisions: list[dict] | None = None) -> dict:
    """Which approved keywords go where. A keyword never adds a claim: a must_appear keyword
    whose backing facts are all gaps, or whose section has no usable fact, is skipped
    ("no fact") and reported, never written around."""
    plan = {"head": [], "sections": {}, "faq_questions": [], "skipped": []}
    all_facts, decisions = list(all_facts or usable), list(decisions or [])
    have = {f["field"] for f in usable}
    with_facts = {s["key"] for s in sections if have & set(s.get("fields") or [])}
    entries = sorted((keyword_map or {}).get("keywords") or [],
                     key=lambda k: (k.get("priority") != "primary", not k.get("must_appear")))
    for k in entries:
        kw, target, sec = k.get("keyword", ""), k.get("target"), k.get("section")
        if not kw.strip():
            continue
        gap = _gap_backed(k, usable, all_facts, decisions) if k.get("must_appear") else None
        if gap:
            plan["skipped"].append({"keyword": kw, "target": target, "section": sec,
                                    "reason": gap})
            continue
        if target in HEAD_TARGETS or sec == "head":
            plan["head"].append(kw)
        elif target == "faq" and sec is None:          # a general question: any fact may answer
            if usable:
                plan["faq_questions"].append(kw)
            elif k.get("must_appear"):
                plan["skipped"].append({"keyword": kw, "target": target, "section": None,
                                        "reason": "no fact: no usable fact at all"})
        elif target == "faq" or target in SECTION_TARGETS or sec:
            if sec in with_facts:
                (plan["faq_questions"] if target == "faq"
                 else plan["sections"].setdefault(sec, [])).append(kw)
            elif k.get("must_appear"):
                plan["skipped"].append({"keyword": kw, "target": target, "section": sec,
                                        "reason": f"no fact: section {sec!r} has no usable fact"})
    return plan


HEADING_WORD = re.compile(r"[a-zäöüß]+")


def heading_word_set(text: str | None) -> set[str]:
    return set(HEADING_WORD.findall((text or "").lower()))


def section_keyword_words(keyword_map: dict | None, key: str, skipped=()) -> set[str]:
    """Words of this page's map keywords that target this section (heading or section),
    without keywords skipped for having no fact."""
    out: set[str] = set()
    for k in (keyword_map or {}).get("keywords") or []:
        if k.get("keyword") in set(skipped):
            continue
        if k.get("section") == key and k.get("target") in ("heading", "section"):
            out |= heading_word_set(k.get("keyword"))
    return out


def heading_for(section_cfg: dict, programme_name: str, keyword_map: dict | None,
                build_cfg: dict, skipped=()) -> tuple[str | None, bool, str]:
    """(heading shown, template used?, why). The template (with {programme}) is used only when
    every other word of it is in the base heading, heading_words or this section's map keywords
    (Stefan: "Yes, option A", 2026-12-02); otherwise the plain deciding question stays."""
    base, tpl = section_cfg.get("heading"), section_cfg.get("heading_template")
    if not tpl:
        return base, False, "no heading_template in config/build.yaml: plain heading"
    allowed = (heading_word_set(base) | set(build_cfg.get("heading_words") or [])
               | section_keyword_words(keyword_map, section_cfg["key"], skipped))
    extra = sorted(heading_word_set(tpl.replace("{programme}", " ")) - allowed)
    if extra:
        return base, False, (f"template word(s) {', '.join(extra)} not in the base heading, "
                             f"heading_words or this section's keywords: plain heading")
    return tpl.replace("{programme}", programme_name), True, \
        "template words all backed by the base heading, heading_words or this section's keywords"


def writer_input(programme: dict, usable: list[dict], sections: list[dict],
                 keyword_plan: dict | None = None) -> dict:
    """The writer's whole world: programme name and, per section, its usable facts (plus the
    keyword plan when there is one)."""
    out = {"programme": programme["name"],
           "sections": [{"key": s["key"], "heading": s.get("heading"),
                         "facts": [_brief(f) for f in usable
                                   if f["field"] in (s.get("fields") or [])]}
                        for s in sections]}
    if keyword_plan is not None:
        out["keywords"] = {"head": list(keyword_plan["head"])}
        out["faq_questions"] = list(keyword_plan["faq_questions"])
        for s in out["sections"]:
            s["keywords"] = list(keyword_plan["sections"].get(s["key"], []))
    return out


def field_labels(fields: list[dict] | None = None) -> dict[str, str]:
    """Every fact field → its label (config/fact_fields.yaml)."""
    return {f["key"]: f["label"] for f in (fields or load_fields())}


def model_fields(fields: list[dict] | None = None) -> dict[str, str]:
    """Fields that differ per study model (scope: model) → their label."""
    return {f["key"]: f["label"] for f in (fields or load_fields()) if f["scope"] == "model"}


FIELDS_YAML = Path(__file__).resolve().parents[2] / "config" / "fact_fields.yaml"
HEAD_ONLY = HEAD_TARGETS


def _study_model_names(path: Path | None = None) -> dict[str, list[str]]:
    data = yaml.safe_load(Path(path or FIELDS_YAML).read_text(encoding="utf-8")) or {}
    sm = data.get("study_models") or {}
    if isinstance(sm, list):
        return {str(m): [str(m)] for m in sm}
    return {str(k): [str(x) for x in (v or [k])] for k, v in sm.items()}


def _names(text: str, phrases) -> bool:
    import re
    return any(re.search(rf"(?<![\wäöüß]){re.escape(p.lower())}(?![\wäöüß])", text.lower())
               for p in phrases if p)


def layer_keyword_skips(keyword_map: dict | None, build_cfg: dict) -> list[dict]:
    """Keywords that can't count on this page (real tree run 2026-12-02): their target section
    isn't in this page type's blueprint, or (layer page) they name another study model. The
    overview has every section and no model, so nothing is skipped there."""
    keys = {s["key"] for s in build_cfg.get("sections") or []}
    model = (build_cfg.get("page_meta") or {}).get("model")
    names = _study_model_names() if model else {}
    own = names.get(model, [model] if model else [])
    other = [p for m, ps in names.items() if m != model for p in ps]
    out = []
    for e in (keyword_map or {}).get("keywords") or []:
        kw = (e.get("keyword") or "").strip()
        if not kw:
            continue
        target, sec = e.get("target"), e.get("section")
        if target not in HEAD_ONLY and sec != "head":
            need = "faq" if target == "faq" else (sec or ("next_step" if target == "cta"
                                                          else target))
            if need and need not in keys and (target in ("faq", "cta", "section", "heading")
                                              or target in keys or need == target):
                out.append({"keyword": kw, "target": target, "section": sec,
                            "reason": "section not on this page type"})
                continue
        if model and _names(kw, other) and not _names(kw, own):
            out.append({"keyword": kw, "target": target, "section": sec,
                        "reason": "names another study model"})
    return out
