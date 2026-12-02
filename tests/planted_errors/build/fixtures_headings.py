"""Helpers for two spec sections (docs/superpowers/specs/2026-12-02-page-build-design.md):
"Keyword skipped when its backing fact is a gap" and "Section headings with the programme name".
Kept apart from fixtures.py (another test-engineer edits that file). Helpers only: the code
(keyword_plan, heading_for, check_headings) lives in pipeline/build/.

Heading helpers use configs built from fx.build_cfg() plus the new keys, so the tests don't depend
on the real config/build.yaml. The fixture programme is "Testprogramm"."""
import copy

from tests.planted_errors.build import fixtures as fx

NAME = fx.PROGRAMME["name"]

HEADING_WORDS = ["welche", "hat", "in", "mit", "das", "der", "die"]
QUESTION_WORDS = ["was", "wie", "welche", "kann", "ist", "passt", "wann", "wo", "gibt", "hat"]

# Base heading (build_cfg) -> template. Words of a template minus {programme} must be in base heading
# + HEADING_WORDS (+ map keyword words of the section). "kosten" (cost) and "danach" are NOT
# in HEADING_WORDS: cost needs a map keyword with "Kosten"; career's "danach" is in the base heading.
TEMPLATES = {
    "admission": "Kann ich {programme} studieren?",
    "cost": "Welche Kosten hat das Studium {programme}?",
    "time_model": "Passt {programme} in mein Leben?",
    "recognition": "Ist der Abschluss in {programme} anerkannt?",
    "career": "Was kann ich danach mit {programme} machen?",
}
# What the page shows when the template is used / when only the plain heading is allowed.
FILLED = {k: v.format(programme=NAME) for k, v in TEMPLATES.items()}
PLAIN = {s["key"]: s["heading"] for s in fx.build_cfg()["sections"] if s.get("question")}


def heading_cfg() -> dict:
    """fx.build_cfg() + heading_template per question section, heading_words, question_words and
    'headings' in required_checks."""
    cfg = fx.build_cfg()
    for s in cfg["sections"]:
        if s["key"] in TEMPLATES:
            s["heading_template"] = TEMPLATES[s["key"]]
    cfg["heading_words"] = list(HEADING_WORDS)
    cfg["question_words"] = list(QUESTION_WORDS)
    if "headings" not in cfg["required_checks"]:
        cfg["required_checks"] = list(cfg["required_checks"]) + ["headings"]
    return cfg


def section_cfg(cfg: dict, key: str) -> dict:
    return next(s for s in cfg["sections"] if s["key"] == key)


COST_KEYWORD = "Kosten Studium"


def cost_heading_entry(**extra) -> dict:
    """A map keyword that backs the word "Kosten" in the cost heading."""
    return fx.keyword_entry(COST_KEYWORD, "heading", section="cost", **extra)


def map_with_cost_word() -> dict:
    return fx.keyword_map_primary([cost_heading_entry()])


def page_with_headings(headings: dict, base: dict | None = None) -> dict:
    """good_page() (or `base`) whose section headings are replaced per key."""
    page = copy.deepcopy(base or fx.good_page())
    for sec in page["sections"]:
        if sec["key"] in headings:
            sec["heading"] = headings[sec["key"]]
    return page


def html_of(page: dict) -> str:
    return fx.render_with_sources(page)


def good_headings_page() -> dict:
    """Every question section shows its filled template. Passes the gate with map_with_cost_word()."""
    return page_with_headings(FILLED)


def plain_headings_page() -> dict:
    return page_with_headings(PLAIN)


def run_headings(page: dict, km, cfg: dict | None = None, name: str = NAME, html: str | None = None):
    """check_headings on the rendered page."""
    from pipeline.build.gates import check_headings
    return check_headings(page, html if html is not None else html_of(page), km,
                          cfg or heading_cfg(), name)


def with_heading(key: str, heading: str) -> dict:
    """good_headings_page() with one heading replaced."""
    page = good_headings_page()
    return page_with_headings({key: heading}, page)


# ---------- keyword skipped when its backing fact is a gap ----------

KW_RECOGNITION = "Testprogramm staatlich anerkannt"


def _f(fid, field, status):
    return fx._fact(fid, field, "v", f"Quote {fid}.", status)


def recognition_facts(extra=()) -> list:
    """All facts (any status): degree + ects usable, state_recognition only as a rejected fact."""
    return [_f("f_deg", "degree", "approved"), _f("f_ects", "ects", "approved"),
            _f("f_sr", "state_recognition", "rejected"), *extra]


def usable_of(all_facts: list) -> list:
    return [f for f in all_facts if f["status"] in fx.ALLOWED]


def recognition_entry(fact_ids=None, decision_id="d_kw_sr", **extra) -> dict:
    """must_appear keyword for the recognition heading. Like the real map: fact_ids None."""
    return fx.keyword_entry(KW_RECOGNITION, "heading", section="recognition", priority="secondary",
                            fact_ids=fact_ids, decision_id=decision_id, **extra)


def pick(did, keyword, fact_ids, at="2026-12-02T00:55:23Z") -> dict:
    d = fx._decision(did, "seo", keyword, "pick", "Picked as secondary.", {"fact_ids": list(fact_ids)})
    d["at"] = at
    return d


def plan_for(entries, all_facts=None, decisions=None, sections=None, usable=None) -> dict:
    from pipeline.build.inputs import keyword_plan
    all_facts = recognition_facts() if all_facts is None else all_facts
    km = fx.keyword_map(list(entries))
    return keyword_plan(km, usable_of(all_facts) if usable is None else usable,
                        sections or fx.build_cfg()["sections"], all_facts=all_facts,
                        decisions=decisions)


def skipped_keywords(plan: dict) -> list:
    return [r["keyword"] for r in plan["skipped"]]


def doc_state_recognition_gap() -> dict:
    """fact_doc() where the recognition fact is rejected: degree stays usable in the section."""
    doc = fx.fact_doc()
    next(f for f in doc["facts"] if f["id"] == "f_recog")["status"] = "rejected"
    return doc


def writer_output_recognition_without_gap() -> dict:
    """good_writer_output() whose recognition sentence cites f_deg (f_recog is a gap)."""
    out = fx.good_writer_output()
    rec = next(s for s in out["sections"] if s["key"] == "recognition")
    rec["sentences"] = [fx._s("Du schließt das Studium mit dem Abschluss B.A. ab.", ["f_deg"])]
    return out
