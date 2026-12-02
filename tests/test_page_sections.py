"""Rule-based page section reader (the user, 2026-12-02), written BEFORE the code.

Why: the 8 Psychologie variant pages came out nearly identical because each variant's own
course plan (#inhalte) and career roles (#karriere) were never extracted. The reader is
pipeline-level, driven by config/fact_fields.yaml `page_sections`, no programme names anywhere.

Contract (see the task text): pipeline.page_sections.load_section_rules / section_raws /
section_coverage; gate changes in pipeline.facts.validate_fact (raw `item` and `heading` are
copied onto the fact; `heading` must stand word for word in the source, checked with
pipeline.facts.quote_in_source; marketing/lead-in/external-claim checks run on heading + quote).

Switch-off proofs rely on two module-level names in pipeline.facts:
  - quote_in_source (the heading check must call it through the module), and
  - EXTERNAL_WORDS (the config-built pattern the external-claim check must use for the quote).

Planted inputs: tests/planted_errors/page_sections/ (one file per error type, each starts with a
PLANT comment). No network. Real snapshots are only READ, never changed.
"""
import copy
import json
from pathlib import Path

import pytest
import yaml

from pipeline import facts
from pipeline.facts import (build_fact_file, load_fields, load_rules, quote_in_source,
                            validate_fact)
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
PLANTED = Path(__file__).parent / "planted_errors" / "page_sections"
REAL_SOURCES = ROOT / "tests/fixtures/real/data/sources"   # frozen copies
SOURCES_CFG = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
FIELDS = load_fields()

PROG = "x"
HUB = f"https://www.iu.de/bachelor/{PROG}/"
MODEL = f"https://www.iu.de/bachelor/{PROG}/fernstudium/"
VAR = f"https://www.iu.de/bachelor/{PROG}/fernstudium/kinder/"
VAR2 = f"https://www.iu.de/bachelor/{PROG}/fernstudium/sport/"

ICONS = ('<svg aria-hidden="true"><title>add</title><path d="M1"/></svg>'
         '<svg aria-hidden="true"><title>subtract</title><path d="M2"/></svg>')


# ---------------- helpers: realistic iu.de markup ----------------

def acc_item(heading_html, content_html):
    return ('<div data-slot="accordion-item" data-state="closed"><div class="flex">'
            f'<button data-slot="accordion-trigger" type="button"><h3 class="not-prose">{heading_html}</h3>'
            f'{ICONS}</button></div>'
            f'<div data-slot="accordion-content" role="region" hidden="until-found">{content_html}</div>'
            '</div>')


def course_table(rows):
    """rows: ("mod", title, ects) | ("group", text) | ("empty",)"""
    out = ['<table data-slot="table"><thead><tr><th>Modul</th><th>ECTS-Punkte</th></tr></thead><tbody>']
    for r in rows:
        if r[0] == "mod":
            out.append(f"<tr><td>{r[1]}</td><td>{r[2]}</td></tr>")
        elif r[0] == "group":
            out.append(f'<tr><td colspan="2">{r[1]}</td></tr>')
        else:
            out.append('<tr><td colspan="2"></td></tr>')
    out.append("</tbody></table>")
    return "".join(out)


def course_section(items):
    """items: [(heading, rows)]"""
    return ('<section id="inhalte"><div data-slot="accordion">'
            + "".join(acc_item(h, course_table(rows)) for h, rows in items)
            + "</div></section>")


def career_section(roles):
    """roles: [(title, [paragraph, ...])]. The title sits in a span, with a trailing space."""
    return ('<section id="karriere"><div data-slot="accordion">'
            + "".join(acc_item(f'<span class="min-w-0 flex-1">{t} </span>',
                               "".join(f"<p>{p}</p>" for p in paras)) for t, paras in roles)
            + "</div></section>")


def page_html(*sections):
    return ("<html><body><h1>Seite</h1><p>Einleitung zum Studium.</p>"
            + "".join(sections) + "</body></html>")


def snap(base, url, html, role, variant=None, model="fernstudium", programme=PROG):
    extra = {"programme": programme, "role": role}
    if role in ("model", "variant"):
        extra["model"] = model
    if variant:
        extra["variant"] = variant
    return write_snapshot(base, url, html, "2026-12-02T10:00:00Z", 1, extra=extra).name


def planted(name):
    return (PLANTED / name).read_text(encoding="utf-8")


def gate(raw, base):
    return validate_fact(raw, FIELDS, base, SOURCES_CFG, PROG)


def doc_for(raws, base):
    return build_fact_file(PROG, raws, FIELDS, base, SOURCES_CFG)


def entry(cov, sid, field):
    hits = [e for e in cov if e["source_id"] == sid and e["field"] == field]
    assert len(hits) == 1, cov
    return hits[0]


# ---------------- known-good fixtures ----------------

COURSE_ITEMS = [
    ("1. Semester", [("mod", "Einführung  in die\n Psychologie", 5),
                     ("mod", "Wissenschaftliches Arbeiten", 5)]),
    ("2. Semester", [("mod", "Entwicklungspsychologie", 5), ("mod", "Statistik und Methodenlehre", 5)]),
    ("Wahlpflichtmodule", [
        ("empty",),
        ("mod", "Wahlpflichtmodul A Seminar", 5),
        ("group", "Wahlpflichtmodul C (es sind 10 ECTS Punkte zu wählen)"),
        ("mod", "Kinder- und Jugendpsychologie Vertiefung", 5),
        ("mod", "Beratung und Gesprächsführung", 5)]),
    ("Hinweise zum Studium", [("mod", "Zusatzangebot Sprachkurs", 3)]),   # heading does not match
]

ROLES = [
    ("Psychologische Fachkraft in der stationären Jugendhilfe",
     ["Sie betreuen Kinder und Jugendliche in Wohngruppen.",
      "Dabei arbeiten Sie eng mit Sozialpädagogen zusammen."]),
    ("Beraterin in einer Erziehungsberatungsstelle",
     ["Sie begleiten Familien bei Fragen zur Entwicklung ihrer Kinder."]),
    ("Therapeutin", ["Sie unterstützen Kinder bei der Verarbeitung belastender Erlebnisse."]),
]


@pytest.fixture
def rules():
    from pipeline.page_sections import load_section_rules
    return load_section_rules()


@pytest.fixture
def variant_site(tmp_path):
    sid = snap(tmp_path, VAR, page_html(course_section(COURSE_ITEMS), career_section(ROLES)),
               "variant", variant="kinder")
    return tmp_path, sid


# ---------------- config ----------------

def test_config_has_the_rules_and_the_field(rules):
    by = {r["section_id"]: r for r in rules}
    assert by["inhalte"]["field"] == "contents" and by["inhalte"]["kind"] == "course_table"
    assert by["karriere"]["field"] == "career_roles" and by["karriere"]["kind"] == "accordion"
    assert by["karriere"].get("llm") is False
    f = {x["key"]: x for x in FIELDS}["career_roles"]
    assert (f["authority"], f["risk"], f["scope"], f["question"]) == ("iu", "high", "programme", "career")
    assert f["framing"] == "iu_description" and f["label"] == "Typische Tätigkeiten laut Studienschwerpunkt"


def _rules_file(tmp_path, page_sections):
    """The real fact_fields.yaml with only page_sections replaced (works whether the loader
    takes the field list from the same file or from the default config)."""
    cfg = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    cfg["page_sections"] = page_sections
    p = tmp_path / "fact_fields.yaml"
    p.write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return p


@pytest.mark.parametrize("name", ["rule_career_fields.yaml", "rule_unknown_kind.yaml",
                                  "rule_missing_section_id.yaml", "rule_unknown_field.yaml"])
def test_planted_bad_rule_raises(tmp_path, name):
    # PLANT: tests/planted_errors/page_sections/<name>
    from pipeline.page_sections import load_section_rules
    bad = yaml.safe_load((PLANTED / name).read_text(encoding="utf-8"))["page_sections"]
    with pytest.raises(ValueError):
        load_section_rules(_rules_file(tmp_path, bad))


def test_good_rule_file_loads(tmp_path):
    from pipeline.page_sections import load_section_rules
    good = [{"field": "career_roles", "section_id": "karriere", "kind": "accordion", "llm": False}]
    out = load_section_rules(_rules_file(tmp_path, good))
    assert [r["field"] for r in out] == ["career_roles"]


def test_career_roles_is_never_an_outside_field(rules):
    cfg = SOURCES_CFG
    for fields_ in (cfg.get("independent_fields") or {}).values():
        assert "career_roles" not in fields_
    assert "career_roles" not in (ROOT / "config" / "source_rules.yaml").read_text(encoding="utf-8")
    assert all(r["field"] != "career_fields" for r in rules)


# ---------------- 1. course table ----------------

def test_variant_course_table_gives_one_raw_per_module(variant_site, rules):
    from pipeline.page_sections import section_raws
    base, sid = variant_site
    raws = [r for r in section_raws(PROG, base, rules=rules) if r["field"] == "contents"]
    wp = "Wahlpflichtmodule"
    expected = [
        ("Einführung in die Psychologie", "1. Semester", 5, False),
        ("Wissenschaftliches Arbeiten", "1. Semester", 5, False),
        ("Entwicklungspsychologie", "2. Semester", 5, False),
        ("Statistik und Methodenlehre", "2. Semester", 5, False),
        ("Wahlpflichtmodul A Seminar", wp, 5, True),
        ("Kinder- und Jugendpsychologie Vertiefung",
         f"{wp} / Wahlpflichtmodul C (es sind 10 ECTS Punkte zu wählen)", 5, True),
        ("Beratung und Gesprächsführung",
         f"{wp} / Wahlpflichtmodul C (es sind 10 ECTS Punkte zu wählen)", 5, True),
    ]
    assert [r["value"] for r in raws] == [e[0] for e in expected]   # nothing for header/empty/colspan/other items
    for r, (title, group, ects, elective) in zip(raws, expected):
        assert r == {"field": "contents", "value": title, "quote": f"{title} {ects}", "model": None,
                     "source_id": sid, "proposed_by": "rule:section:inhalte",
                     "item": {"group": group, "ects": ects, "elective": elective}}
    assert all(isinstance(r["item"]["ects"], int) for r in raws)


def test_contents_raws_become_variant_facts(variant_site, rules):
    from pipeline.page_sections import section_raws
    base, sid = variant_site
    raws = [r for r in section_raws(PROG, base, rules=rules) if r["field"] == "contents"]
    doc = doc_for(raws, base)
    assert doc["rejected"] == []
    assert len(doc["facts"]) == len(raws) == 7
    for f, r in zip(doc["facts"], raws):
        assert (f["field"], f["layer"], f["scope"], f["variant"]) == (
            "contents", "variant", "fernstudium/kinder", "kinder")
        assert f["item"] == r["item"] and f["source_id"] == sid
        assert quote_in_source(f["quote"], sid, base)


# ---------------- 3. career accordion ----------------

def test_career_accordion_gives_roles_and_facts(variant_site, rules):
    from pipeline.page_sections import section_raws
    base, sid = variant_site
    raws = [r for r in section_raws(PROG, base, rules=rules) if r["field"] == "career_roles"]
    assert [r["value"] for r in raws] == [t for t, _ in ROLES]
    for r, (title, paras) in zip(raws, ROLES):
        assert r == {"field": "career_roles", "value": title, "heading": title,
                     "quote": " ".join(paras), "model": None, "source_id": sid,
                     "proposed_by": "rule:section:karriere"}
        assert "add" not in r["quote"].split() and "subtract" not in r["quote"].split()
    doc = doc_for(raws, base)
    assert doc["rejected"] == []
    assert [f["heading"] for f in doc["facts"]] == [t for t, _ in ROLES]
    assert {f["layer"] for f in doc["facts"]} == {"variant"}
    assert {f["field"] for f in doc["facts"]} == {"career_roles"}


def test_two_karriere_elements_only_the_accordion_one_counts(tmp_path, rules):
    from pipeline.page_sections import section_raws
    intro = '<section id="karriere"><h2>Karriere</h2><p>Ihre Möglichkeiten.</p></section>'
    sid = snap(tmp_path, VAR, page_html(intro, career_section(ROLES)), "variant", variant="kinder")
    raws = [r for r in section_raws(PROG, tmp_path, rules=rules) if r["field"] == "career_roles"]
    assert len(raws) == 3 and {r["source_id"] for r in raws} == {sid}


# ---------------- 4. model page with per-variant plans ----------------

def test_model_page_with_variant_plans_is_not_read(tmp_path, rules):
    from pipeline.page_sections import section_raws, section_coverage
    rows = [("mod", "Klinische Psychologie Grundlagen", 5)]
    html = page_html(course_section([("Psychologie (180 ECTS, de)", rows),
                                     ("Psychologie - Kinder- und Jugendpsychologie (180 ECTS, de)", rows)]))
    sid = snap(tmp_path, MODEL, html, "model")
    raws = section_raws(PROG, tmp_path, rules=rules)
    assert [r for r in raws if r["field"] == "contents"] == []
    cov = section_coverage(PROG, raws, doc_for(raws, tmp_path), tmp_path, rules=rules)
    e = entry(cov, sid, "contents")
    assert e["status"] == "not_run" and e["found"] == 0 and e["kept"] == 0
    assert e["section"] == "inhalte"
    assert "several course plans on this page" in json.dumps(e, ensure_ascii=False)


def test_planted_model_plans_page_gives_no_contents(tmp_path, rules):
    # PLANT: model_plans_in_variant.html (several plans on a model page must not be read)
    from pipeline.page_sections import section_raws
    snap(tmp_path, MODEL, planted("model_plans_in_variant.html"), "model")
    assert [r for r in section_raws(PROG, tmp_path, rules=rules) if r["field"] == "contents"] == []


# ---------------- 5. coverage ----------------

def test_coverage_ok_and_absent(variant_site, rules):
    from pipeline.page_sections import section_raws, section_coverage
    base, sid = variant_site
    empty = snap(base, VAR2, page_html(), "variant", variant="sport")
    raws = section_raws(PROG, base, rules=rules)
    doc = doc_for(raws, base)
    cov = section_coverage(PROG, raws, doc, base, rules=rules)
    assert len(cov) == 2 * len(rules)                       # one per (page, rule)
    c = entry(cov, sid, "contents")
    assert c["status"] == "ok" and c["found"] == 7 and c["kept"] == 7
    assert (c["scope"], c["section"]) == ("fernstudium/kinder", "inhalte")
    r = entry(cov, sid, "career_roles")
    assert r["status"] == "ok" and r["found"] == 3 and r["kept"] == 3
    for field in ("contents", "career_roles"):
        a = entry(cov, empty, field)
        assert a["status"] == "absent" and a["found"] == 0 and a["kept"] == 0
    assert not [e for e in cov if e["status"] == "ok" and e["kept"] == 0]


def test_coverage_only_looks_at_this_programme(variant_site, rules):
    from pipeline.page_sections import section_raws, section_coverage
    base, sid = variant_site
    other = snap(base, "https://www.iu.de/bachelor/other/fernstudium/", page_html(
        career_section(ROLES)), "model", programme="other")
    raws = section_raws(PROG, base, rules=rules)
    assert other not in {r["source_id"] for r in raws}
    cov = section_coverage(PROG, raws, doc_for(raws, base), base, rules=rules)
    assert other not in {e["source_id"] for e in cov}


def test_coverage_with_no_facts_is_never_ok(tmp_path, rules):
    from pipeline.page_sections import section_raws, section_coverage
    sid = snap(tmp_path, VAR, page_html(career_section(ROLES)), "variant", variant="kinder")
    raws = section_raws(PROG, tmp_path, rules=rules)
    empty_doc = {"programme": PROG, "facts": [], "rejected": []}
    e = entry(section_coverage(PROG, raws, empty_doc, tmp_path, rules=rules), sid, "career_roles")
    assert e["found"] == 3 and e["kept"] == 0 and e["status"] == "missing"


# ---------------- 7. never career_fields ----------------

def test_section_raws_never_emit_career_fields(variant_site, rules):
    from pipeline.page_sections import section_raws
    base, _ = variant_site
    assert {r["field"] for r in section_raws(PROG, base, rules=rules)} == {"contents", "career_roles"}


def test_only_iu_pages_are_read(tmp_path, rules):
    from pipeline.page_sections import section_raws
    # a snapshot of a non-iu host with the same markup must not be read
    d = write_snapshot(tmp_path, "https://blog.example/x/", page_html(career_section(ROLES)),
                       "2026-12-02T10:00:00Z", "blocked",
                       extra={"programme": PROG, "role": "variant", "model": "fernstudium",
                              "variant": "kinder"})
    assert section_raws(PROG, tmp_path, rules=rules) == [] and d.exists()


# ---------------- gate: known-good raw with heading ----------------

def career_raw(sid, **kw):
    raw = {"field": "career_roles", "value": "Psychologische Fachkraft",
           "heading": "Psychologische Fachkraft",
           "quote": "Sie betreuen Jugendliche in Wohngruppen und arbeiten mit Sozialpädagogen zusammen.",
           "model": None, "source_id": sid, "proposed_by": "rule:section:karriere"}
    raw.update(kw)
    return raw


@pytest.fixture
def heading_page(tmp_path):
    """Planted file used as page; its role is fine, the PLANT lives in the raws below."""
    sid = snap(tmp_path, VAR, planted("career_heading_missing.html"), "variant", variant="kinder")
    return tmp_path, sid


def test_gate_copies_item_and_heading_and_accepts_good_raw(heading_page):
    base, sid = heading_page
    fact, problems = gate(career_raw(sid), base)
    assert problems == [] and fact["heading"] == "Psychologische Fachkraft"
    assert fact["layer"] == "variant" and fact["variant"] == "kinder"


def test_gate_lead_in_uses_heading_and_quote(heading_page):
    base, sid = heading_page
    # value words stand in the heading, not in the quote: must pass (quote has no 'psych'/'fachk')
    raw = career_raw(sid, quote="Sie betreuen Jugendliche in Wohngruppen und arbeiten mit Sozialpädagogen zusammen.")
    assert gate(raw, base)[1] == []


def test_gate_heading_may_be_one_word_no_min_length(tmp_path):
    sid = snap(tmp_path, VAR, page_html(career_section(ROLES)), "variant", variant="kinder")
    raw = career_raw(sid, value="Therapeutin", heading="Therapeutin",
                     quote="Sie unterstützen Kinder bei der Verarbeitung belastender Erlebnisse.")
    assert gate(raw, tmp_path)[1] == []


# ---------------- planted errors ----------------

def test_planted_career_role_as_career_fields_is_rejected(tmp_path):
    # PLANT: career_unframed.html: a role proposed as career_fields (external authority)
    sid = snap(tmp_path, VAR, planted("career_unframed.html"), "variant", variant="kinder")
    raw = {"field": "career_fields", "value": "Schulpsychologin",
           "quote": "Sie beraten Schülerinnen und Schüler an Schulen bei Lernproblemen.",
           "model": None, "source_id": sid}
    fact, problems = gate(raw, tmp_path)
    assert fact is None and any(p.startswith("authority") for p in problems)


@pytest.fixture
def gehalt_page(tmp_path):
    sid = snap(tmp_path, VAR, planted("career_gehalt.html"), "variant", variant="kinder")
    return tmp_path, sid


GEHALT_RAW = dict(value="Psychologische Beraterin", heading="Psychologische Beraterin",
                  quote="Sie arbeiten in Beratungsstellen und erhalten ein überdurchschnittliches "
                        "Gehalt in der Jugendhilfe.")


def test_planted_gehalt_in_quote_is_rejected(gehalt_page):
    # PLANT: career_gehalt.html: external-claim word in the description (quote), not in the value
    base, sid = gehalt_page
    assert quote_in_source(GEHALT_RAW["quote"], sid, base)
    fact, problems = gate(career_raw(sid, **GEHALT_RAW), base)
    assert fact is None and any("external claim" in p for p in problems)
    assert not any("quote not found" in p for p in problems)    # rejected for the right reason


def test_switch_off_external_words_in_quote_lets_gehalt_through(gehalt_page, monkeypatch):
    base, sid = gehalt_page
    monkeypatch.setattr(facts, "EXTERNAL_WORDS", None)           # the check is off
    fact, problems = gate(career_raw(sid, **GEHALT_RAW), base)
    assert problems == [] and fact is not None                   # so the test above depends on it


def test_planted_marketing_phrase_in_quote_is_rejected(tmp_path):
    # PLANT: career_marketing.html: 'einzigartigen' in the description
    assert "einzigartigen" in load_rules()["marketing_phrases"]
    sid = snap(tmp_path, VAR, planted("career_marketing.html"), "variant", variant="kinder")
    raw = career_raw(sid, value="Familienberaterin", heading="Familienberaterin",
                     quote="Sie begleiten Familien in einzigartigen Beratungsprojekten der Jugendhilfe.")
    assert quote_in_source(raw["quote"], sid, tmp_path)
    fact, problems = gate(raw, tmp_path)
    assert fact is None and any("marketing" in p for p in problems)


def test_planted_marketing_phrase_in_heading_is_rejected(tmp_path):
    # PLANT: career_marketing_heading.html: 'Einzigartige' only in the heading; value and quote clean
    assert "einzigartige" in [p.lower() for p in load_rules()["marketing_phrases"]]
    sid = snap(tmp_path, VAR, planted("career_marketing_heading.html"), "variant", variant="kinder")
    raw = career_raw(sid, value="Beraterin", heading="Einzigartige Beraterin",
                     quote="Sie begleiten Familien in Beratungsprojekten der Jugendhilfe.")
    fact, problems = gate(raw, tmp_path)
    assert fact is None and any("marketing" in p for p in problems)


def test_planted_heading_not_on_page_is_rejected(heading_page):
    # PLANT: career_heading_missing.html + a raw with heading 'Leiterin eines Sternehotels'
    base, sid = heading_page
    raw = career_raw(sid, value="Leiterin eines Sternehotels", heading="Leiterin eines Sternehotels")
    assert quote_in_source(raw["quote"], sid, base)              # the quote itself is real
    fact, problems = gate(raw, base)
    assert fact is None and any("heading not found" in p for p in problems)
    assert not any("quote not found" in p for p in problems)


def test_switch_off_heading_check_lets_the_planted_heading_through(heading_page, monkeypatch):
    base, sid = heading_page
    raw = career_raw(sid, value="Leiterin eines Sternehotels", heading="Leiterin eines Sternehotels")
    monkeypatch.setattr(facts, "quote_in_source", lambda *a, **k: True)   # word-for-word check off
    fact, problems = gate(raw, base)
    assert problems == [] and fact is not None


def test_planted_contents_quote_from_another_page_is_rejected(tmp_path):
    # PLANT: contents_quote_elsewhere.html does not hold the module 'Entwicklungspsychologie'
    sid = snap(tmp_path, VAR, planted("contents_quote_elsewhere.html"), "variant", variant="kinder")
    raw = {"field": "contents", "value": "Entwicklungspsychologie", "quote": "Entwicklungspsychologie 5",
           "model": None, "source_id": sid, "proposed_by": "rule:section:inhalte",
           "item": {"group": "2. Semester", "ects": 5, "elective": False}}
    fact, problems = gate(raw, tmp_path)
    assert fact is None and any("quote not found" in p for p in problems)


def test_planted_model_module_stamped_with_variant_source_is_rejected(tmp_path):
    # PLANT: model_plans_in_variant.html: module of the model page, cited as the variant's own
    snap(tmp_path, MODEL, planted("model_plans_in_variant.html"), "model")
    vid = snap(tmp_path, VAR, planted("contents_quote_elsewhere.html"), "variant", variant="kinder")
    raw = {"field": "contents", "value": "Klinische Psychologie Grundlagen",
           "quote": "Klinische Psychologie Grundlagen 5", "model": None, "source_id": vid,
           "proposed_by": "rule:section:inhalte",
           "item": {"group": "Psychologie (180 ECTS, de)", "ects": 5, "elective": False}}
    fact, problems = gate(raw, tmp_path)
    assert fact is None and any("quote not found" in p for p in problems)


def test_planted_all_rejected_is_missing_with_reasons_never_ok(gehalt_page, rules):
    # PLANT: career_gehalt.html: every role is rejected by the gate
    from pipeline.page_sections import section_raws, section_coverage
    base, sid = gehalt_page
    raws = section_raws(PROG, base, rules=rules)
    doc = doc_for(raws, base)
    assert doc["facts"] == [] and doc["rejected"]
    e = entry(section_coverage(PROG, raws, doc, base, rules=rules), sid, "career_roles")
    assert e["found"] == 1 and e["kept"] == 0 and e["status"] == "missing"
    assert e["reasons"] and "external claim" in " ".join(map(str, e["reasons"]))


# ---------------- 6. real snapshots, read unchanged ----------------

REAL_VARIANT = "src_iu-de_bachelor_psychologie_fernstudium_psychologie-kinder-und-jugendpsychologie"
REAL_MODEL = "src_iu-de_bachelor_soziale-arbeit_fernstudium"
REAL_PSY_MODEL = "src_iu-de_bachelor_psychologie_fernstudium"


def _need(*sids):
    missing = [s for s in sids if not (REAL_SOURCES / s / "text.txt").exists()]
    assert not missing, f"fixture snapshots missing (never skipped): {missing}"


def test_real_variant_page_modules_and_roles(rules):
    _need(REAL_VARIANT)
    from pipeline.page_sections import section_raws
    raws = section_raws("psychologie", REAL_SOURCES, source_ids=[REAL_VARIANT], rules=rules)
    modules = [r for r in raws if r["field"] == "contents"]
    roles = [r for r in raws if r["field"] == "career_roles"]
    assert len(modules) >= 30 and len(roles) == 3
    assert "Psychologische Fachkraft in der stationären Jugendhilfe" in {r["value"] for r in roles}
    assert {r["field"] for r in raws} == {"contents", "career_roles"}
    for r in raws:
        assert quote_in_source(r["quote"], r["source_id"], REAL_SOURCES), r


def test_real_model_page_modules_and_roles(rules):
    _need(REAL_MODEL)
    from pipeline.page_sections import section_raws
    raws = section_raws("soziale-arbeit", REAL_SOURCES, source_ids=[REAL_MODEL], rules=rules)
    assert len([r for r in raws if r["field"] == "contents"]) >= 30
    assert len([r for r in raws if r["field"] == "career_roles"]) == 3
    for r in raws:
        assert quote_in_source(r["quote"], r["source_id"], REAL_SOURCES), r


def test_real_model_page_with_variant_plans_is_not_read(rules):
    _need(REAL_PSY_MODEL)
    from pipeline.page_sections import section_raws, section_coverage
    raws = section_raws("psychologie", REAL_SOURCES, source_ids=[REAL_PSY_MODEL], rules=rules)
    assert [r for r in raws if r["field"] == "contents"] == []
    cov = section_coverage("psychologie", raws, {"facts": [], "rejected": []}, REAL_SOURCES,
                           source_ids=[REAL_PSY_MODEL], rules=rules)
    assert entry(cov, REAL_PSY_MODEL, "contents")["status"] == "not_run"


# ---------------- 7. fixes after the first run (2026-12-02; known good, depend on the fix) ----------------

def test_old_section_fact_whose_quote_left_the_page_is_dropped_by_merge(tmp_path):
    """Fix: _regate drops a 'rule:section:' fact whose quote is no longer on its page,
    even an approved one decided by a human."""
    from pipeline.facts import merge_with_previous
    sid = snap(tmp_path, VAR, page_html(course_section(COURSE_ITEMS)), "variant", variant="kinder")
    old = {"id": "f_old", "field": "contents", "value": "Gelöschtes Modul Altlast",
           "quote": "Gelöschtes Modul Altlast 5", "source_id": sid, "model": None,
           "status": "approved", "decided_by": "human", "tier": 1,
           "proposed_by": "rule:section:inhalte",
           "item": {"group": "1. Semester", "ects": 5, "elective": False}}
    new = {"programme": PROG, "facts": [], "conflicts": [], "variants": [], "rejected": []}
    out = merge_with_previous(new, {"programme": PROG, "facts": [old], "rejected": []}, FIELDS,
                              sources_cfg=SOURCES_CFG, sources_dir=tmp_path)
    assert out["facts"] == []
    assert any("quote no longer on the page" in " ".join(r["problems"]) for r in out["rejected"])


def test_same_module_title_in_two_groups_gives_two_facts(tmp_path):
    """Fix: the fact id includes item['group']; one title in two groups is two facts."""
    rows = [("mod", "Statistik und Methodenlehre", 5)]
    sid = snap(tmp_path, VAR, page_html(course_section(
        [("5. Semester", rows), ("Wahlpflichtmodule", rows)])), "variant", variant="kinder")

    def raw(group):
        return {"field": "contents", "value": "Statistik und Methodenlehre",
                "quote": "Statistik und Methodenlehre 5", "model": None, "source_id": sid,
                "proposed_by": "rule:section:inhalte",
                "item": {"group": group, "ects": 5, "elective": group != "5. Semester"}}
    doc = doc_for([raw("5. Semester"), raw("Wahlpflichtmodule")], tmp_path)
    assert doc["rejected"] == []
    assert len(doc["facts"]) == 2 and len({f["id"] for f in doc["facts"]}) == 2


@pytest.mark.parametrize("change", [{"not_refound": True}, {"status": "rejected"}])
def test_coverage_counts_only_live_facts(variant_site, rules, change):
    """Fix: section_coverage 'kept' ignores facts that are not_refound or rejected."""
    from pipeline.page_sections import section_raws, section_coverage
    base, sid = variant_site
    raws = [r for r in section_raws(PROG, base, rules=rules) if r["field"] == "career_roles"][:1]
    doc = doc_for(raws, base)
    assert len(doc["facts"]) == 1
    doc["facts"][0].update(change)
    e = entry(section_coverage(PROG, raws, doc, base, rules=rules), sid, "career_roles")
    assert e["kept"] == 0 and e["status"] == "missing"


# ---------------- decision step reads heading + quote (found in the real run, 2026-12-02) ----

def test_decision_step_counts_the_heading_as_part_of_the_quote():
    """A role's value is its heading; the description is the quote. The trim step must not
    replace the role title with the description ("value says more than the quote")."""
    from pipeline.fact_decide import closeness, warning_codes
    fact = {"field": "career_roles", "risk": "high", "authority": "iu",
            "value": "Psychologische Fachkraft in der stationären Jugendhilfe",
            "heading": "Psychologische Fachkraft in der stationären Jugendhilfe",
            "quote": "Du begleitest Kinder und Jugendliche im Alltag."}
    assert not [c for c, _m in warning_codes(fact, "B.Sc.") if c == "extra"]
    assert closeness(fact) == 1.0
    # planted: without the heading the same value is "more than the quote"
    bare = {k: v for k, v in fact.items() if k != "heading"}
    assert [c for c, _m in warning_codes(bare, "B.Sc.") if c == "extra"]


# ---------------- fact-auditor round (2026-12-02) ----------------

def test_short_module_row_passes_the_quote_length_rule(tmp_path):
    """'Recht 5' is 7 characters: a course-plan row is located by the table itself, so the
    quote-length rule (made against free-text quotes like '359 €') must not drop it."""
    sid = snap(tmp_path, VAR, page_html(course_section([("1. Semester", [("mod", "Recht", 5)])])),
               "variant", variant="kinder")
    from pipeline.page_sections import section_raws
    raws = [r for r in section_raws(PROG, tmp_path) if r["field"] == "contents"]
    assert [r["quote"] for r in raws] == ["Recht 5"]
    fact, problems = gate(raws[0], tmp_path)
    assert problems == [] and fact["value"] == "Recht"


def test_free_text_short_quote_still_fails(tmp_path, variant_site):
    """planted: the exemption is only for course-plan rows (raws with `item`)."""
    base, sid = variant_site
    raw = {"field": "contents", "value": "Recht", "quote": "Recht 5", "model": None,
           "source_id": sid}
    _fact, problems = gate(raw, base)
    assert any("quote too short" in p for p in problems)


def test_section_without_known_items_is_reported_unread(tmp_path):
    """A #karriere block in another markup (cards, not accordion) must never look 'absent'."""
    html = page_html('<section id="karriere"><h2>Karriereaussichten</h2><div class="card">'
                     '<h3>Personalentwickler:in</h3><p>Du entwickelst Mitarbeitende weiter.</p>'
                     '</div></section>')
    sid = snap(tmp_path, MODEL, html, "model")
    from pipeline.page_sections import section_coverage
    cov = section_coverage(PROG, [], {"facts": [], "rejected": []}, tmp_path)
    e = entry(cov, sid, "career_roles")
    assert e["status"] == "unread" and "markup" in e["reason"]


def test_not_run_reason_on_a_variant_page_names_the_plans(tmp_path):
    """A variant page with several plans (e.g. 180 and 210 ECTS) is not told to 'read each
    variant's own page' - it is one."""
    html = page_html(course_section([("Betriebswirtschaftslehre (180 ECTS, de)", [("mod", "Recht", 5)]),
                                     ("Betriebswirtschaftslehre (210 ECTS, de)", [("mod", "Recht", 5)])]))
    sid = snap(tmp_path, VAR, html, "variant", variant="kinder")
    from pipeline.page_sections import section_coverage
    e = entry(section_coverage(PROG, [], {"facts": [], "rejected": []}, tmp_path), sid, "contents")
    assert e["status"] == "not_run" and "variant's own page" not in e["reason"]
