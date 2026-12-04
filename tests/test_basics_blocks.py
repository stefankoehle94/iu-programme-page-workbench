"""Overview page basics, Task B4 (spec §4.1–4.5, §4.8, §10a; contracts in
docs/superpowers/plans/2026-12-04-overview-page-basics.md): code-built blocks from facts only.
The new fact fields (career_roles, contact_channels, rating, award, …) come from the Facts
session; until it lands these fixtures are shaped like the contracts."""
import re

from bs4 import BeautifulSoup

from pipeline.build import blocks as B
from pipeline.build.basics_checks import check_layer_cards
from pipeline.build.gates import status

IU = "https://www.iu.de/bachelor/x/"


def f(fid, field, value, model=None, quote=None, **kw):
    return {"id": fid, "field": field, "value": value, "model": model, "quote": quote or str(value),
            "status": "auto_accepted", "authority": "iu", **kw}


def regular(fact):
    return {**fact, "evidence": {"price_kind": "regular"}}


def two_model_facts():
    return [
        f("deg", "degree", "Bachelor of Arts (B.A.)"),
        f("sm_all", "study_models", "Duales Studium, Fernstudium"),
        f("sm_d", "study_models", "Duales Studium", "Duales Studium", url=IU + "duales-studium/", layer="study_model"),
        f("sm_f", "study_models", "Fernstudium", "Fernstudium", url=IU + "fernstudium/", layer="study_model"),
        f("dur_fv", "duration", "36 Monate (Vollzeit)", "Fernstudium Vollzeit"),
        f("dur_ft", "duration", "48 Monate (Teilzeit I)", "Fernstudium Teilzeit I"),
        f("dur_d", "duration", "7 Semester", "Duales Studium"),
        regular(f("p_fv", "price", "399 € mtl.", "Fernstudium Vollzeit")),
        regular(f("p_ft", "price", "259 € mtl.", "Fernstudium Teilzeit I")),
        f("fund_d", "funding", "0€ für Studierende; Praxispartner übernimmt Studiengebühren", "Duales Studium",
          quote="0€ für Studierende. Dein Praxispartner übernimmt die Studiengebühren."),
        f("start_f", "study_start", "ab heute (Comfort Start) oder Wunschtermin", "Fernstudium"),
        f("start_d", "study_start", "1. April, 1. Oktober", "Duales Studium"),
        f("lm_f", "learning_method", "online, wann und wo Du willst", "Fernstudium"),
        f("lm_d", "learning_method", "Theorie an der IU, Praxis im Unternehmen", "Duales Studium"),
        f("ohne", "admission_ohne_abitur", "mit Berufsausbildung und Berufserfahrung", "Fernstudium"),
        f("rec", "state_recognition", "staatlich anerkannt"),
    ]


def one_model_facts():
    return [x for x in two_model_facts() if x.get("model") in (None, "Fernstudium", "Fernstudium Vollzeit",
                                                               "Fernstudium Teilzeit I")
            and x["id"] not in ("sm_all", "fund_d")] + [f("sm_all", "study_models", "Fernstudium")]


LINKS = {"Duales Studium": IU + "duales-studium/", "Fernstudium": IU + "fernstudium/"}


# ---------- hero ----------

def test_chips_from_facts_only():
    hero = B.build_hero(one_model_facts())
    chips = {c["label"]: c for c in hero["chips"]}
    assert chips["Abschluss"]["value"] == "Bachelor of Arts (B.A.)"
    assert chips["Dauer"]["value"] == "ab 36 Monaten" and chips["Dauer"]["fact_ids"] == ["dur_fv"]
    assert chips["Kosten"]["value"] == "ab 259 € im Monat" and chips["Kosten"]["fact_ids"] == ["p_ft"]
    assert all(c["fact_ids"] for c in hero["chips"])
    assert B.build_hero([])["chips"] == []                       # no facts, no chips


def test_zero_euro_chip_only_with_dual_fact():
    with_dual = {c["label"]: c for c in B.build_hero(two_model_facts())["chips"]}
    assert with_dual["Kosten"]["value"] == "0 € im Dualen Studium"
    assert with_dual["Kosten"]["fact_ids"] == ["fund_d"]
    without = {c["label"]: c for c in B.build_hero(one_model_facts())["chips"]}
    assert "0 €" not in without["Kosten"]["value"]


def test_proof_strip_only_from_facts():
    facts = two_model_facts() + [f("rt", "rating", {"score": "4,6", "scale": "5", "label": "Studycheck"}),
                                 f("aw", "award", {"name": "Top Fernhochschule", "year": "2025"})]
    proof = B.build_hero(facts)["proof"]
    assert [(p["kind"], p["fact_id"]) for p in proof] == [("recognition", "rec"), ("rating", "rt"), ("award", "aw")]
    assert "4,6" in proof[1]["label"] and "Top Fernhochschule" in proof[2]["label"]
    assert B.build_hero([f("deg", "degree", "B.A.")])["proof"] == []


# ---------- model cards + layer check ----------

def test_model_cards_one_per_study_model_with_link_and_bullets():
    cards = B.build_model_cards(two_model_facts(), LINKS)
    assert [c["model"] for c in cards] == ["Duales Studium", "Fernstudium"]
    fern = cards[1]
    assert fern["href"] == LINKS["Fernstudium"] and fern["what"] == "online, wann und wo Du willst"
    assert "Vollzeit: 36 Monate (Vollzeit)" in fern["bullets"] and len(fern["bullets"]) <= 3
    assert set(fern["fact_ids"]) >= {"lm_f", "dur_fv"} and fern["image"] is None


def test_layer_cards_missing_card_fails():
    facts = two_model_facts()
    page = {"model_cards": B.build_model_cards(facts, LINKS)[:1]}
    r = check_layer_cards(page, {x["id"]: x for x in facts}, {})
    assert status(r) == "fail" and "Fernstudium" in " ".join(r.issues)


def test_layer_cards_all_cards_pass_and_a_card_needs_a_link():
    facts = two_model_facts()
    by_id = {x["id"]: x for x in facts}
    page = {"model_cards": B.build_model_cards(facts, LINKS)}
    assert status(check_layer_cards(page, by_id, {})) == "pass"
    page["model_cards"][0]["href"] = ""
    assert status(check_layer_cards(page, by_id, {})) == "fail"
    # a model whose page the facts don't know (a programme from a brief) passes without a link
    no_url = {k: {kk: vv for kk, vv in v.items() if kk not in ("url", "layer")} for k, v in by_id.items()}
    assert status(check_layer_cards(page, no_url, {})) == "pass"


# ---------- interactive slot ----------

def test_finder_questions_split_models():
    fi = B.build_interactive("finder", two_model_facts())
    assert fi["kind"] == "finder" and fi["questions"]
    for q in fi["questions"]:
        sets = {tuple(sorted(o["models"])) for o in q["options"]}
        assert len(sets) >= 2, q
        assert q["fact_ids"]


def test_finder_single_model_has_no_model_question():
    fi = B.build_interactive("finder", one_model_facts())
    assert fi["questions"] == []


def test_interactive_kind_from_config():
    import yaml
    from pathlib import Path
    pt = yaml.safe_load((Path(__file__).resolve().parent.parent / "config/page_types.yaml").read_text(encoding="utf-8"))
    assert pt["page_types"]["overview"]["interactive"] in B.INTERACTIVE_KINDS
    from pipeline.build.render import render
    from tests.test_basics_prompts import basics_page
    for kind in B.INTERACTIVE_KINDS:
        page = basics_page(two_model_facts(), kind)
        html = render(page)
        soup = BeautifulSoup(html, "html.parser")
        assert soup.find(attrs={"data-interactive": kind}), kind
        scripts = " ".join(s.get_text() for s in soup.find_all("script"))
        assert not re.search(r"fetch\(|XMLHttpRequest|sendBeacon|WebSocket|\.src\s*=", scripts), kind


def test_calculator_rows_are_regular_prices_with_months():
    calc = B.build_interactive("calculator", two_model_facts())
    rows = {r["label"]: r for r in calc["rows"]}
    assert rows["Fernstudium Vollzeit"]["price"] == 399 and rows["Fernstudium Vollzeit"]["months"] == 36
    assert all(r["fact_ids"] for r in calc["rows"])


# ---------- cost & time, roles, why_iu, contact ----------

def test_cost_time_rows_split_model_and_time_model():
    rows = B.build_cost_time(two_model_facts(), LINKS)["rows"]
    fv = next(r for r in rows if r["time_model"] == "Vollzeit")
    assert fv["model"] == "Fernstudium" and fv["price"]["value"] == "399 € mtl."
    assert fv["duration"]["fact_id"] == "dur_fv" and fv["start"]["fact_id"] == "start_f"
    dual = next(r for r in rows if r["model"] == "Duales Studium")
    assert dual["time_model"] == "" and dual["duration"]["value"] == "7 Semester"


def test_cost_time_one_table_per_page():
    from pipeline.build.render import render
    from tests.test_basics_prompts import basics_page
    soup = BeautifulSoup(render(basics_page(two_model_facts(), "finder")), "html.parser")
    assert len(soup.find_all("table")) == 1
    assert soup.find("table").find_parent("section")["data-section"] == "cost_time"


def test_role_cards_from_career_roles():
    facts = [f("cr1", "career_roles", {"role": "Schulsozialarbeiter:in", "description": "Du unterstützt Kinder in der Schule."},
               authority="external"),
             f("cr2", "career_roles", {"role": "Berater:in", "description": "Du berätst Familien."}, authority="external")]
    cards = B.build_role_cards(facts)
    assert [c["role"] for c in cards] == ["Schulsozialarbeiter:in", "Berater:in"]
    assert cards[0]["text"] == "Du unterstützt Kinder in der Schule." and cards[0]["fact_ids"] == ["cr1"]
    assert B.build_role_cards(two_model_facts()) == []
    assert len(B.build_role_cards(facts * 3)) <= 3


def test_why_iu_bullets_cite_offer_facts(tmp_path):
    from tests.test_basics_prompts import run_basics, basics_output
    out = basics_output()
    out["sections"].insert(2, {"key": "why_iu", "sentences": [
        {"text": "Du kannst ohne NC studieren.", "type": "fact", "fact_ids": ["f_abitur"]}]})
    result, _ = run_basics(tmp_path, out)
    sec = next(s for s in result["page"]["sections"] if s["key"] == "why_iu")
    assert all(len(s["fact_ids"]) == 1 for s in sec["sentences"])


def test_contact_block_only_with_contact_fact():
    assert B.build_contact(two_model_facts()) is None
    c = B.build_contact([f("cc", "contact_channels", [{"kind": "phone", "label": "+49 30 311 98 18 11"},
                                                      {"kind": "email", "label": "studienberatung@iu.org"}])])
    assert c["channels"][0] == {"kind": "phone", "label": "+49 30 311 98 18 11"} and c["fact_ids"] == ["cc"]


def test_blocks_absent_without_new_fields():
    facts = two_model_facts()
    assert B.build_role_cards(facts) == [] and B.build_contact(facts) is None
    assert B.build_lead(facts) is None
    assert [p["kind"] for p in B.build_hero(facts)["proof"]] == ["recognition"]


# ---------- code review fixes (2026-12-04) ----------

def test_plant_years_and_german_numbers_parse_right():
    assert B._duration("3 Jahre") == (3, 36, "Jahren") and B._duration("7 Semester") == (7, 42, "Semestern")
    assert B._num("1.234,50 €") == 1234.5 and B._num("9,5 Semester") == 9.5 and B._num("9.5") == 9.5
    chips = {c["label"]: c["value"] for c in B.build_hero([f("d", "duration", "3 Jahre", "Fernstudium")])["chips"]}
    assert chips["Dauer"] == "ab 3 Jahren"
    assert B._de(199.9) == "199,9" and B._de(36.0) == "36"


def test_plant_a_variant_study_model_is_not_a_layer():
    facts = two_model_facts() + [f("sm_v", "study_models", "Fernstudium Vollzeit", "Fernstudium Vollzeit")]
    assert B.layers(facts) == ["Duales Studium", "Fernstudium"]


def test_plant_an_unusable_study_model_fact_does_not_fail_layer_cards():
    facts = two_model_facts() + [{**f("sm_x", "study_models", "Neues Modell", "Neues Modell"), "status": "rejected"}]
    usable = [x for x in facts if x["status"] == "auto_accepted"]
    page = {"model_cards": B.build_model_cards(usable, LINKS)}
    assert status(check_layer_cards(page, {x["id"]: x for x in facts}, {})) == "pass"


def test_plant_a_missing_fact_is_never_a_no_in_the_finder():
    facts = [x for x in two_model_facts() if x["id"] != "lm_f"]      # nothing says Fernstudium is online
    assert [q["id"] for q in B.build_interactive("finder", facts)["questions"]] == []


def test_plant_rejected_role_keeps_pictures_with_their_cards():
    page = {"hero": {}, "role_cards": [{"role": "A", "text": "a", "image": "role:1", "fact_ids": ["r1"]},
                                       {"role": "B", "text": "b", "image": "role:2", "fact_ids": ["r2"]}]}
    B.drop_rejected(page, {"r1"})
    assert page["role_cards"] == [{"role": "B", "text": "b", "image": "role:2", "fact_ids": ["r2"]}]


def test_plant_a_cost_row_with_every_value_rejected_leaves_the_table():
    page = {"hero": {}, "cost_time": B.build_cost_time(two_model_facts(), LINKS)}
    B.drop_rejected(page, {"dur_d"})
    assert all(r["model"] != "Duales Studium" for r in page["cost_time"]["rows"])


def test_plant_a_faq_word_does_not_fail_mock_honest():
    from pipeline.build.basics_checks import check_mock_honest
    from pipeline.build.render import render
    from tests.test_basics_prompts import basics_page
    import yaml
    from pathlib import Path
    cfg = yaml.safe_load((Path(__file__).resolve().parent.parent / "config/build.yaml").read_text(encoding="utf-8"))
    html = render(basics_page(two_model_facts())).replace("</main>", "<p>Deine Unterlagen werden per Post gesendet.</p></main>")
    assert status(check_mock_honest(html, cfg)) == "pass"


def test_lead_form_works_without_js_and_step_two_is_not_hidden_in_markup():
    from pipeline.build.render import render
    from tests.test_basics_prompts import basics_page
    soup = BeautifulSoup(render(basics_page(two_model_facts())), "html.parser")
    assert not soup.find("fieldset", attrs={"data-step": "2"}).has_attr("hidden")
