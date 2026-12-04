"""Overview-page basics fields (F1, approved by the user 2026-12-04). Written BEFORE the code.

career_roles, locations (+ virtual_campus), trial_month, contact_channels, brochure_contents,
rating, award are read by rule from the STRUCTURE of a programme's iu.de pages (headings, lists,
links, image alt texts), for any programme, in the contract's value shapes
(docs/superpowers/plans/2026-12-04-overview-page-basics.md, "Shared contracts"). Every value
word must stand in its quote and every quote word for word on the page (an award: in an image
alt). Fixtures: saved iu.de pages of Soziale Arbeit and Psychologie (tests/fixtures/basics).
"""
import gzip
from pathlib import Path

import pytest
import yaml

from pipeline.basics import basics_raws, load_basics_rules
from pipeline.facts import (build_fact_file, fields_for_source, load_fields, shape_problems,
                            validate_fact)
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).parent / "fixtures" / "basics"
NOW = "2026-12-03T11:00:00Z"
SA = "https://www.iu.de/bachelor/soziale-arbeit/"
CFG = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
CITIES = ["Aachen", "Augsburg", "Berlin", "Bielefeld", "Bonn", "Braunschweig", "Bremen",
          "Dortmund", "Dresden", "Duisburg", "Düsseldorf", "Erfurt", "Frankfurt am Main",
          "Hamburg", "Hannover", "Karlsruhe", "Köln", "Leipzig", "Mainz", "Mannheim", "München",
          "Münster", "Nürnberg", "Stuttgart"]


def _html(name):
    return gzip.open(FIX / f"{name}.html.gz", "rt", encoding="utf-8").read()


def _snap(base, url, html, programme, role="hub", model=None):
    extra = {"programme": programme, "role": role, **({"model": model} if model else {})}
    return write_snapshot(base, url, html, NOW, 1, extra).name


@pytest.fixture(scope="module")
def sa(tmp_path_factory):
    base = tmp_path_factory.mktemp("sa")
    _snap(base, SA, _html("sa_hub"), "soziale-arbeit")
    _snap(base, SA + "fernstudium/", _html("sa_fernstudium"), "soziale-arbeit", "model", "fernstudium")
    _snap(base, SA + "duales-studium/", _html("sa_duales"), "soziale-arbeit", "model", "duales-studium")
    return base, basics_raws("soziale-arbeit", base)


@pytest.fixture(scope="module")
def psy(tmp_path_factory):
    base = tmp_path_factory.mktemp("psy")
    _snap(base, "https://www.iu.de/bachelor/psychologie/", _html("psy_hub"), "psychologie")
    return base, basics_raws("psychologie", base)


def _by(raws, field):
    return [r for r in raws if r["field"] == field]


# ---------------- F1 on the real Soziale Arbeit pages ----------------

def test_locations_from_faq_city_list(sa):
    loc = _by(sa[1], "locations")
    assert loc, "no locations proposed"
    best = max(loc, key=lambda r: len(r["value"]))
    assert best["value"] == CITIES and best["virtual_campus"] is True
    assert best["model"] == "Duales Studium"


def test_contact_channels_from_footer(sa):
    ch = [r for r in _by(sa[1], "contact_channels") if r["source_id"].endswith("soziale-arbeit")]
    assert len(ch) == 1                                  # one per page; the hub owns it
    kinds = {c["kind"] for c in ch[0]["value"]}
    assert {"callback", "email", "phone", "whatsapp", "advice"} <= kinds
    assert all(c["label"] for c in ch[0]["value"])


def test_brochure_contents_from_box(sa):
    b = _by(sa[1], "brochure_contents")
    assert b and b[0]["value"] == ["Infos zu Studieninhalten & Wahlpflichtbereichen",
                                   "Infos zu Karriereperspektiven",
                                   "Infos zu Finanzierungsmöglichkeiten"]


def test_career_roles_have_role_and_description(sa):
    hub = [r for r in _by(sa[1], "career_roles") if r["source_id"].endswith("soziale-arbeit")]
    assert [r["value"]["role"] for r in hub] == [
        "Sozialpädagog:in in der Kinder- und Jugendhilfe",
        "Sozialarbeiter:in in der Gemeinwesenarbeit",
        "Sozialarbeiter:in für Erwachsene in besonderen Lebenslagen"]
    assert all(len(r["value"]["description"]) > 40 for r in hub)
    assert "Kinderschutz" in hub[0]["value"]["description"]


def test_trial_month_from_model_page(sa):
    t = _by(sa[1], "trial_month")
    assert t and all(r["model"] == "Fernstudium" for r in t)
    assert any("1 Monat" in r["value"] for r in t)


def test_award_from_img_alt(sa):
    names = {r["value"]["name"] for r in _by(sa[1], "award")}
    assert "Award Top Hochschule 2026" in names
    assert all(r["exception"] == "proof_badge_from_iu" for r in _by(sa[1], "award"))
    years = {r["value"]["year"] for r in _by(sa[1], "award")}
    assert years == {"2026"}


def test_seal_is_not_an_award(sa):
    names = " ".join(r["value"]["name"] for r in _by(sa[1], "award"))
    for seal in ("ZFU", "Wissenschaftsrat", "AR-Siegel", "Praxispartner"):
        assert seal not in names


def test_testimonial_stars_are_not_a_rating(sa):
    """The Fernstudium page shows "5,0/5" on single student reviews: not the programme's score."""
    assert _by(sa[1], "rating") == []


def test_every_proposal_passes_the_gates(sa):
    base, raws = sa
    doc = build_fact_file("soziale-arbeit", raws, load_fields(), base, CFG)
    rejected = [(r["raw"]["field"], r["problems"]) for r in doc["rejected"]
                if r["raw"].get("proposed_by") == "rule:basics"
                and not any(p.startswith("owner:") for p in r["problems"])]
    assert rejected == []
    got = {f["field"] for f in doc["facts"]}
    assert {"locations", "contact_channels", "brochure_contents", "career_roles", "trial_month",
            "award"} <= got
    loc = next(f for f in doc["facts"] if f["field"] == "locations")
    assert loc["virtual_campus"] is True and "Aachen" in loc["statement"]


# ---------------- a second programme: same code, no Soziale-Arbeit rules ----------------

def test_second_programme_same_rules(psy):
    raws = psy[1]
    assert [r["value"]["role"] for r in _by(raws, "career_roles")] == [
        "Organisationsberatung", "Beratung in sozialen Einrichtungen", "Personalentwicklung"]
    assert _by(raws, "brochure_contents") and _by(raws, "contact_channels")
    assert {r["value"]["name"] for r in _by(raws, "award")} >= {"Award Top Hochschule 2026"}
    assert not any("Sozial" in c for r in _by(raws, "locations") for c in r["value"])


def test_other_programme_page_is_ignored(tmp_path):
    _snap(tmp_path, SA, _html("sa_hub"), "soziale-arbeit")
    assert basics_raws("psychologie", tmp_path) == []


def test_new_code_and_config_name_no_programme():
    from tests.test_programme_agnostic import find_programme_mentions, programme_terms
    files = [ROOT / "pipeline" / "basics.py", ROOT / "config" / "basics_rules.yaml"]
    assert find_programme_mentions(files, programme_terms()) == []


# ---------------- planted traps (synthetic pages) ----------------

def _page(body):
    return f"<html><body>{body}</body></html>"


def test_role_without_text_is_dropped(tmp_path):
    _snap(tmp_path, "https://www.iu.de/bachelor/x/", _page(
        "<h2>Deine Karrierechancen</h2><h3>Rolle Eins</h3><p>Du berätst Teams in Unternehmen "
        "und begleitest Veränderungen.</p><h3>Rolle Zwei</h3><h2>Weiter</h2>"), "x")
    roles = [r["value"]["role"] for r in _by(basics_raws("x", tmp_path), "career_roles")]
    assert roles == ["Rolle Eins"]


def test_rating_from_overall_score(tmp_path):
    _snap(tmp_path, "https://www.iu.de/bachelor/x/", _page(
        "<div><p>4,6 von 5 Sternen bei FernstudiumCheck</p></div>"), "x")
    r = _by(basics_raws("x", tmp_path), "rating")
    assert [x["value"] for x in r] == [{"score": "4,6", "scale": "5",
                                        "label": "4,6 von 5 Sternen bei FernstudiumCheck"}]
    assert r[0]["exception"] == "proof_badge_from_iu"


# ---------------- the gate: shapes and no invention ----------------

@pytest.mark.parametrize("shape,value", [
    ("list", {"a": "b"}), ("list", ["ok", 3]), ("role", {"role": "x"}),
    ("channels", [{"kind": "fax", "label": "Fax"}]), ("rating", {"score": "4,6", "scale": "5"}),
    ("award", {"name": "", "year": None})])
def test_shape_planted_wrong_types_fail(shape, value):
    assert shape_problems(shape, value)


@pytest.mark.parametrize("shape,value", [
    ("list", ["Berlin"]), ("role", {"role": "x", "description": "y"}),
    ("channels", [{"kind": "phone", "label": "Anrufen"}]),
    ("rating", {"score": "4,6", "scale": "5", "label": "4,6 von 5"}),
    ("award", {"name": "Award X", "year": None})])
def test_shape_known_good(shape, value):
    assert shape_problems(shape, value) == []


def _one(tmp_path, field, value, quote, body):
    sid = _snap(tmp_path, "https://www.iu.de/bachelor/x/", _page(body), "x")
    return validate_fact({"field": field, "value": value, "quote": quote, "source_id": sid,
                          "proposed_by": "rule:basics"}, load_fields(), tmp_path, CFG, "x")


def test_value_word_not_in_quote_is_rejected(tmp_path):
    body = "<p>Das erhältst Du: Infos zu Inhalten und Infos zu Preisen</p>"
    fact, problems = _one(tmp_path, "brochure_contents", ["Infos zu Inhalten", "Gratis-Laptop"],
                          "Infos zu Inhalten und Infos zu Preisen", body)
    assert fact is None and any("Gratis-Laptop" in p for p in problems)
    fact, problems = _one(tmp_path / "ok", "brochure_contents",
                          ["Infos zu Inhalten", "Infos zu Preisen"],
                          "Infos zu Inhalten und Infos zu Preisen", body)
    assert fact is not None, problems


def test_quote_not_on_page_is_rejected(tmp_path):
    fact, problems = _one(tmp_path, "brochure_contents", ["Infos zu Inhalten"],
                          "Infos zu Inhalten", "<p>Nichts davon hier.</p>")
    assert fact is None and any("word for word" in p for p in problems)


def test_award_quote_may_be_an_img_alt(tmp_path):
    body = '<img alt="Award Top Hochschule 2026" src="a.png"><p>Text</p>'
    sid = _snap(tmp_path, "https://www.iu.de/bachelor/x/", _page(body), "x")
    raw = {"field": "award", "value": {"name": "Award Top Hochschule 2026", "year": "2026"},
           "quote": "Award Top Hochschule 2026", "source_id": sid,
           "proposed_by": "rule:basics", "exception": "proof_badge_from_iu"}
    fact, problems = validate_fact(raw, load_fields(), tmp_path, CFG, "x")
    assert fact is not None, problems
    fact, problems = validate_fact({**raw, "quote": "Award Beste Hochschule 2026",
                                    "value": {"name": "Award Beste Hochschule 2026", "year": "2026"}},
                                   load_fields(), tmp_path, CFG, "x")
    assert fact is None


def test_llm_never_asked_for_structured_fields():
    keys = {f["key"] for f in fields_for_source({"role": "hub", "url": SA}, load_fields(), CFG)}
    assert not keys & {"career_roles", "locations", "contact_channels", "brochure_contents",
                       "rating", "award"}
    assert "trial_month" in {f["key"] for f in load_fields()}


def test_rules_config_loads():
    rules = load_basics_rules()
    assert rules["career_headings"] and rules["award_words"]


def test_decide_step_runs_on_the_real_pages(sa):
    """End to end: build_fact_file + auto_decide on the real pages, no crash, every structured
    fact gets a decision with a reason; rating stays a gap with its reason."""
    from pipeline.fact_decide import auto_decide
    base, raws = sa
    doc = build_fact_file("soziale-arbeit", raws, load_fields(), base, CFG)
    doc, decisions = auto_decide(doc, load_fields(), base, "B.A.", [])
    live = {f["field"] for f in doc["facts"] if f["status"] == "auto_accepted"}
    assert {"locations", "contact_channels", "brochure_contents", "career_roles", "award"} <= live
    roles = [f for f in doc["facts"] if f["field"] == "career_roles"
             and f["status"] == "auto_accepted"]
    assert len(roles) == 3 and all(f["owner"] == "hub" for f in roles)
    assert any(d["subject"] == "field:rating" for d in decisions)


def test_selected_sources_only(tmp_path):
    sid = _snap(tmp_path, SA, _html("sa_hub"), "soziale-arbeit")
    assert basics_raws("soziale-arbeit", tmp_path, source_ids=set()) == []
    assert basics_raws("soziale-arbeit", tmp_path, source_ids={sid})


# ---------------- review findings (2026-12-04), planted ----------------

def test_virtual_campus_must_be_in_the_quote(tmp_path):
    _snap(tmp_path, "https://www.iu.de/bachelor/x/", _page(
        "<h3>In welcher Stadt kann ich studieren?</h3><p>Du studierst an diesen Studienorten: "
        "Berlin, Köln und München.</p><p>Später gibt es vielleicht einen virtuellen Campus.</p>"),
        "x")
    loc = _by(basics_raws("x", tmp_path), "locations")
    assert loc and loc[0]["value"] == ["Berlin", "Köln", "München"]       # "und" list complete
    assert loc[0]["virtual_campus"] is False                               # not in its quote


def test_place_list_keeps_no_trailing_dot(tmp_path):
    _snap(tmp_path, "https://www.iu.de/bachelor/x/", _page(
        "<h3>Studienorte</h3><p>Am Campus: Berlin, Hamburg.</p>"), "x")
    assert _by(basics_raws("x", tmp_path), "locations")[0]["value"] == ["Berlin", "Hamburg"]


def test_last_role_does_not_take_the_footer(tmp_path):
    _snap(tmp_path, "https://www.iu.de/bachelor/x/", _page(
        "<h2>Deine Karrierechancen</h2><div><h3>Rolle Eins</h3><p>Du berätst Teams in "
        "Unternehmen und begleitest Veränderungen.</p></div>"
        "<footer><p>Impressum Datenschutz Cookie-Einstellungen Alle Rechte vorbehalten</p>"
        "</footer>"), "x")
    roles = _by(basics_raws("x", tmp_path), "career_roles")
    assert roles and "Impressum" not in roles[0]["value"]["description"]


def test_testimonial_in_blockquote_is_not_a_rating(tmp_path):
    _snap(tmp_path, "https://www.iu.de/bachelor/x/", _page(
        "<section><p>4,6 von 5 Sternen bei FernstudiumCheck</p></section>"
        "<blockquote><p>Anna</p><p>5,0 von 5 Sternen bei FernstudiumCheck</p></blockquote>"
        "<p>4,6 von 5 Sternen bei FernstudiumCheck</p>"), "x")
    r = _by(basics_raws("x", tmp_path), "rating")
    assert [x["value"]["score"] for x in r] == ["4,6"]                    # once, no testimonial


def test_value_word_must_be_a_whole_word_of_the_quote(tmp_path):
    body = "<p>Am Campus: Bonner Straße, Kölner Ring</p>"
    fact, problems = _one(tmp_path, "locations", ["Bonn", "Köln"],
                          "Am Campus: Bonner Straße, Kölner Ring", body)
    assert fact is None and any("Bonn" in p for p in problems)


def test_contact_kind_must_fit_its_label(tmp_path):
    body = "<p>Kontakt</p><p>Anrufen</p>"
    fact, problems = _one(tmp_path, "contact_channels", [{"kind": "phone", "label": "Kontakt"}],
                          "Kontakt", body)
    assert fact is None and any("kind" in p for p in problems)
    fact, problems = _one(tmp_path / "ok", "contact_channels",
                          [{"kind": "phone", "label": "Anrufen"}], "Anrufen", body)
    assert fact is not None, problems


def test_proof_runs_on_a_structured_fact(sa):
    from pipeline.fact_decide import proof
    base, raws = sa
    doc = build_fact_file("soziale-arbeit", raws, load_fields(), base, CFG)
    loc = next(f for f in doc["facts"] if f["field"] == "locations")
    checks = proof(loc, base)
    assert checks and all(c["passed"] for c in checks)
    bad = {**loc, "value": [*loc["value"], "Atlantis"]}
    assert not all(c["passed"] for c in proof(bad, base))


def test_rerun_rechecks_scope(tmp_path):
    """A structured fact saved for another programme's page is dropped on a rerun."""
    from pipeline.facts import merge_with_previous
    sid = _snap(tmp_path, "https://www.iu.de/bachelor/y/", _page(
        "<h3>Das erhältst Du kostenlos</h3><p>Infos zu Inhalten</p>"), "y")
    old = {"facts": [{"id": "f1", "field": "brochure_contents", "value": ["Infos zu Inhalten"],
                      "quote": "Infos zu Inhalten", "source_id": sid, "programme": "x",
                      "status": "approved", "decided_by": "workbench"}]}
    new = {"facts": [{**old["facts"][0], "status": "auto_accepted", "decided_by": None}],
           "rejected": []}
    merged = merge_with_previous(new, old, load_fields(), sources_cfg=CFG, sources_dir=tmp_path)
    assert not merged["facts"]


# ---------------- the shared contract, written out here on its own (Control 2026-12-04) ------
# docs/superpowers/plans/2026-12-04-overview-page-basics.md "Shared contracts": Build pages
# renders from exactly these shapes (tests/test_basics_images_lead.py). Independent of
# shape_problems on purpose, so a change there cannot hide a contract break.

def _str(x):
    return isinstance(x, str) and x.strip() != ""


CONTRACT = {
    "career_roles": lambda v: isinstance(v, dict) and set(v) == {"role", "description"}
    and _str(v["role"]) and _str(v["description"]),
    "contact_channels": lambda v: isinstance(v, list) and v and all(
        isinstance(c, dict) and set(c) == {"kind", "label"} and _str(c["label"])
        and c["kind"] in {"callback", "phone", "whatsapp", "email", "advice"} for c in v),
    "brochure_contents": lambda v: isinstance(v, list) and v and all(_str(x) for x in v),
    "rating": lambda v: isinstance(v, dict) and set(v) == {"score", "scale", "label"}
    and all(_str(v[k]) for k in v),
    "award": lambda v: isinstance(v, dict) and set(v) == {"name", "year"} and _str(v["name"])
    and (v["year"] is None or _str(v["year"])),
    "locations": lambda v: isinstance(v, list) and v and all(_str(x) for x in v),
    "trial_month": _str,
}


def _contract_ok(f):
    ok = CONTRACT[f["field"]](f["value"])
    if f["field"] == "locations":
        ok = ok and isinstance(f.get("virtual_campus"), bool)
    return ok


@pytest.mark.parametrize("prog", ["sa", "psy"])
def test_extracted_facts_match_the_shared_contract(prog, request, tmp_path):
    """Every accepted basics fact from the real pages (two programmes) has the contract shape;
    the rating shape is checked on a page that has an overall score."""
    from pipeline.fact_decide import auto_decide
    base, raws = request.getfixturevalue(prog)
    slug = {"sa": "soziale-arbeit", "psy": "psychologie"}[prog]
    doc = build_fact_file(slug, raws, load_fields(), base, CFG)
    doc, _ = auto_decide(doc, load_fields(), base, "B.Sc.", [])
    live = [f for f in doc["facts"] if f["field"] in CONTRACT and f["status"] == "auto_accepted"]
    assert {f["field"] for f in live} >= {"career_roles", "contact_channels", "brochure_contents",
                                          "award"}
    bad = [(f["field"], f["value"]) for f in live if not _contract_ok(f)]
    assert bad == []

    _snap(tmp_path, "https://www.iu.de/bachelor/x/",
          _page("<p>4,6 von 5 Sternen bei FernstudiumCheck</p>"), "x")
    rdoc = build_fact_file("x", basics_raws("x", tmp_path), load_fields(), tmp_path, CFG)
    assert [f for f in rdoc["facts"] if f["field"] == "rating" and _contract_ok(f)]


@pytest.mark.parametrize("field,value", [
    ("career_roles", {"role": "x", "description": "y", "extra": "z"}),
    ("contact_channels", [{"kind": "fax", "label": "Fax"}]),
    ("brochure_contents", "Infos"), ("rating", {"score": 4.6, "scale": "5", "label": "x"}),
    ("award", {"name": "Award"}), ("locations", ["Berlin", ""])])
def test_planted_contract_breaks_fail_both_checks(field, value):
    """The contract test and the pipeline's own shape gate agree on planted breaks."""
    shape = next(f["value_shape"] for f in load_fields() if f["key"] == field)
    assert not CONTRACT[field](value) and shape_problems(shape, value)
