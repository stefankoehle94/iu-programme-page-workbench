"""Keyword matching that survives real wording (check-quality audit on the 15 tree pages, 2026-12-02).

The user: "Keyword 'soziale arbeit studieren' fails but its literally in the title, when there is
an issue with specific framing line breaks or (B.A.) in between fix it".

Contract (tests first; pipeline/build/keyword_match.py is written after these):
  normalize(text) -> list[str]   lowercase, NFKC, line breaks and punctuation gone, bracketed text
                                 "(B.A.)" gone, ä/ö/ü/ß == ae/oe/ue/ss (after normalize + stem)
  stem(token) -> str             light German stemmer, never shorter than 4 letters
  matches(keyword, text, max_gap=None) -> bool
                                 every keyword token's stem is in the text inside ONE window of
                                 len(keyword tokens) + max_gap tokens, any order; max_gap from
                                 config/build.yaml keywords.max_gap (3), the parameter overrides
  gates: keyword_fit / keyword_minimum / keyword_placement / no_keyword_stuffing use matches();
         the hero target text includes the H1; primary and variant 1 with the same stems count as
         one keyword in the H1 (never a "both" fail).
Assumed where the contract is silent: an empty keyword or empty text never matches (no vacuous
pass); folding umlauts is done by normalize or stem (tests compare stem(normalize(...)) only).
Planted errors: tests/planted_errors/keyword_match/*.py (each has a "# PLANTS:" line); every plant
defines result(tmp_path) -> True when the check wrongly says OK; the test needs False.
"""
import json
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.build.gates import (check_keyword_fit, check_keyword_minimum, check_keyword_placement,
                                  check_no_keyword_stuffing, status)
from pipeline.build.keyword_match import matches, normalize, stem
from tests.planted_errors.build import fixtures as fx

ROOT = fx.ROOT
PLANT_DIR = Path(__file__).resolve().parent / "planted_errors" / "keyword_match"
MATCH_PLANTS = ["psychotherapie_is_not_psychologie", "words_20_apart", "missing_token_bwl"]
GATE_PLANTS = ["fit_far_apart_in_hero", "fit_psychotherapie_in_title", "placement_both_distinct_keywords",
               "placement_h1_has_no_keyword", "stuffing_with_bracket", "minimum_real_page_without_fix"]


def stems(text):
    return [stem(t) for t in normalize(text)]


# ---------- normalize ----------

def test_normalize_lowercases_and_drops_punctuation_and_line_breaks():
    assert normalize("Soziale\nArbeit,  studieren!") == ["soziale", "arbeit", "studieren"]
    assert normalize("Hallo, Welt!\r\nNeu.") == ["hallo", "welt", "neu"]


def test_normalize_removes_bracketed_text():
    assert normalize("Soziale Arbeit (B.A.) studieren") == ["soziale", "arbeit", "studieren"]
    assert normalize("(B.A.) Psychologie") == ["psychologie"]


def test_normalize_applies_nfkc():
    assert normalize("ＳＴＵＤＩＥＲＥＮ") == normalize("studieren")      # full-width letters
    assert normalize("Ofﬁce") == normalize("Office")                     # ligature


@pytest.mark.parametrize("a, b", [("Studiengebühren", "Studiengebuehren"), ("Prüfung", "Pruefung"),
                                  ("Straße", "Strasse"), ("Köln", "Koeln"), ("Ärzte", "Aerzte")])
def test_umlauts_and_their_spellings_are_equal(a, b):
    assert stems(a) == stems(b)


# ---------- stem ----------

@pytest.mark.parametrize("group", [
    ["dualen", "duales", "duale"],
    ["studieren", "studium", "studiums"],
    ["zeitmodell", "zeitmodellen"],
    ["prüfung", "prüfungen"],
])
def test_inflections_share_a_stem(group):
    assert len({stem(t) for t in group}) == 1, group


def test_different_subjects_keep_different_stems():
    assert stem("psychologie") != stem("psychotherapie")
    assert stem("soziale") != stem("studium")


def test_stem_is_never_shorter_than_four_letters():
    for token in ["dualen", "studiums", "wirtschaft", "arbeiten", "kosten", "start", "bwl", "du", "zu", "und"]:
        assert len(stem(token)) >= min(len(token), 4), token
    assert stem("bwl") == "bwl" and stem("du") == "du"


# ---------- matches: the real false fails (must match) ----------

def test_degree_in_brackets_between_the_words():
    assert matches("soziale arbeit studieren", "Soziale Arbeit (B.A.) studieren")


def test_inflection_and_filler_word_in_the_hero_sentence():
    assert matches("soziale arbeit duales studium",
                   "Du kannst Soziale Arbeit im Dualen Studium oder im Fernstudium studieren.")


def test_word_order_in_the_faq_question():
    assert matches("Kann ich ohne Abitur Psychologie studieren?", "Kann ich Psychologie ohne Abitur studieren?")


def test_umlaut_spelling():
    assert matches("Studiengebühren", "Hier stehen die Studiengebuehren.")
    assert matches("Studiengebuehren", "Hier stehen die Studiengebühren.")


def test_keyword_across_a_line_break():
    assert matches("soziale arbeit studieren", "Soziale\nArbeit\nstudieren")
    assert matches("soziale arbeit studieren", "Alles zu Soziale Arbeit\n   studieren: Infos")


def test_case_is_ignored_and_order_does_not_matter():
    assert matches("STUDIEREN soziale ARBEIT", "soziale arbeit studieren")


def test_the_keyword_alone_matches_itself():
    assert matches("soziale arbeit studieren", "soziale arbeit studieren")


# ---------- matches: must NOT match ----------

def test_psychotherapie_is_not_psychologie():
    assert not matches("psychologie studieren", "Psychotherapie studieren")


def test_far_apart_words_do_not_match():
    far = "Soziale Arbeit " + " ".join(f"wort{i}" for i in range(1, 21)) + " Duales Studium"
    assert not matches("soziale arbeit duales studium", far)
    assert not matches("soziale arbeit duales studium", far, max_gap=3)


def test_a_missing_token_does_not_match():
    assert not matches("bwl studium", "Studium")
    assert not matches("bwl studium", "Das Studium dauert 36 Monate.")


@pytest.mark.parametrize("keyword, text", [("", "Studium"), ("   ", "Studium"), ("studium", ""),
                                            ("(B.A.)", "Soziale Arbeit (B.A.) studieren")])
def test_empty_input_never_matches(keyword, text):
    assert not matches(keyword, text)


# ---------- the window: len(keyword tokens) + max_gap ----------

def test_max_gap_is_the_extra_room_in_the_window():
    text = "Soziale Arbeit im Dualen Studium"            # 5 tokens for a 4-token keyword: 1 extra
    assert matches("soziale arbeit duales studium", text, max_gap=1)
    assert not matches("soziale arbeit duales studium", text, max_gap=0)


def test_a_wide_max_gap_lets_far_words_match():
    far = "Soziale Arbeit " + " ".join(f"wort{i}" for i in range(1, 21)) + " Duales Studium"
    assert matches("soziale arbeit duales studium", far, max_gap=30)


def test_brackets_do_not_use_up_the_gap():
    assert matches("soziale arbeit studieren", "Soziale Arbeit (B.A.) studieren", max_gap=0)


def test_default_max_gap_is_read_from_the_config_and_is_3():
    cfg = yaml.safe_load((ROOT / "config" / "build.yaml").read_text(encoding="utf-8"))
    assert cfg["keywords"]["max_gap"] == 3
    three = "Soziale Arbeit und viel mehr Duales Studium"      # 3 fillers: window 7, span 7
    four = "Soziale Arbeit und viel mehr noch Duales Studium"  # 4 fillers: span 8
    assert matches("soziale arbeit duales studium", three)
    assert not matches("soziale arbeit duales studium", four)


# ---------- planted errors (matching) ----------

@pytest.mark.parametrize("name", MATCH_PLANTS)
def test_match_plants_must_not_match(name, tmp_path):
    plant = PLANT_DIR / f"{name}.py"
    assert plant.read_text(encoding="utf-8").startswith("# PLANTS:") and "Must" in plant.read_text(encoding="utf-8")
    assert runpy.run_path(str(plant))["result"](tmp_path) is False


# ---------- gates: the real Soziale Arbeit overview page ----------

def real():
    html = (ROOT / "tests/fixtures/real/data/pages/soziale-arbeit/default.html").read_text(encoding="utf-8")
    page = json.loads((ROOT / "tests/fixtures/real/data/pages/soziale-arbeit/page.json").read_text(encoding="utf-8"))
    km = json.loads((ROOT / "tests/fixtures/real/data/keywords/soziale-arbeit.json").read_text(encoding="utf-8"))
    return page, html, km


def test_plant_real_page_h1_with_degree_in_brackets_fails_placement():
    """The frozen real page (built before 2026-12-02) put "(B.A.)" between the keyword's words:
    the user's feedback case. The H1 must hold the primary as an exact phrase."""
    page, html, km = real()
    r = check_keyword_placement(page, html, km)
    assert status(r) == "fail" and any("exact phrase" in i for i in r.issues), r.issues


def test_real_page_hero_holds_duales_studium_despite_inflection_and_filler():
    page, html, km = real()
    r = check_keyword_fit(page, html, km)
    assert not any("duales studium" in i for i in r.issues), r.issues
    # the window also catches an old false pass: "soziale arbeit studium start" has its words
    # spread over the whole time_model section ("Studium Soziale Arbeit" … "Start jederzeit"),
    # never together; the word-set check passed it (executor 4–5, 2026-12-02)
    assert r.issues == ["keyword 'soziale arbeit studium start' missing at time_model"], r.issues


def test_real_page_faq_word_order_keywords_are_found():
    page, html, km = real()
    r = check_keyword_fit(page, html, km)
    assert not any("ohne Abitur" in i for i in r.issues), r.issues


def test_real_page_keyword_minimum_passes_with_the_real_map():
    page, html, km = real()
    assert status(check_keyword_minimum(check_keyword_fit(page, html, km), 75)) == "pass"


def test_real_page_a_missing_keyword_still_fails_fit():
    page, html, km = real()
    km["keywords"].append({**km["keywords"][0], "keyword": "soziale arbeit handelsrecht",
                           "target": "section", "section": "hero", "must_appear": True})
    r = check_keyword_fit(page, html, km)
    assert status(r) == "fail" and any("handelsrecht" in i for i in r.issues)


# ---------- gates: synthetic page ----------

def fit(entries, page=None, html=None):
    page = page or fx.good_page()
    return check_keyword_fit(page, html or fx.render_with_sources(page), fx.keyword_map(entries))


def test_hero_target_text_includes_the_h1():
    # H1 "Testprogramm studieren"; the hero sentence ("Du schließt das Studium …") lacks "Testprogramm"
    r = fit([fx.keyword_entry("Testprogramm studieren", "section", section="hero")])
    assert status(r) == "pass" and r.score == 100, r.issues
    r = fit([fx.keyword_entry("Testprogramm Abitur", "section", section="hero")])        # admission text
    assert status(r) == "fail"


def test_hero_heading_target_includes_the_h1_too():
    assert status(fit([fx.keyword_entry("Testprogramm studieren", "heading", section="hero")])) == "pass"


def test_keyword_fit_reads_inflections_brackets_and_order():
    page = fx.edit_sentence(fx.good_page(), "s2", text="Du kannst Testprogramm (B.A.) im Dualen Studium starten.")
    entries = [fx.keyword_entry("testprogramm duales studium", "section", section="admission")]
    assert status(fit(entries, page)) == "pass"


def test_keyword_fit_still_fails_for_far_apart_words():
    page = fx.edit_sentence(fx.good_page(), "s2", text="Du kannst Testprogramm " + " ".join(
        f"wort{i}" for i in range(1, 21)) + " Duales Studium starten.")
    r = fit([fx.keyword_entry("testprogramm duales studium", "section", section="admission")], page)
    assert status(r) == "fail" and any("duales studium" in i for i in r.issues)


def test_faq_question_word_order_is_found():
    page, html = fx.good_page_faq(), fx.render_faq()
    km = fx.keyword_map([fx.keyword_entry("Kann ich ohne Abitur Testprogramm studieren?", "faq",
                                          section="admission")])
    assert status(check_keyword_fit(page, html, km)) == "pass"


def placement(h1, title, primary, variant, page=None):
    html = fx.set_head(fx.render_with_sources(), title=title, h1=h1)
    km = fx.keyword_map([fx.primary_entry(primary), fx.variant_entry(variant)])
    return check_keyword_placement(page or fx.good_page(), html, km)


def test_plant_h1_with_degree_in_brackets_splits_the_primary():
    r = placement("Testfach (B.A.) studieren", "Testfach studieren: Infos", "testfach studieren", "testfach studium")
    assert status(r) == "fail" and "exact phrase" in r.issues[0], r.issues


def test_same_stem_primary_and_variant_in_the_h1_are_not_both():
    # "studieren" / "studium" share a stem: one keyword in the H1, the primary
    r = placement("Testfach studieren und Testfach Studium", "Testfach studieren: Infos",
                  "testfach studieren", "testfach studium")
    assert status(r) == "pass", r.issues
    r = placement("Testfach Studium", "Testfach studieren: Infos", "testfach studieren", "testfach studium")
    assert status(r) == "pass", r.issues


def test_distinct_primary_or_variant_alone_in_the_h1_passes():
    assert status(placement("Testfach studieren", "Testfach studieren: Infos",
                            "testfach studieren", "testfach bachelor")) == "pass"
    assert status(placement("Testfach Bachelor", "Testfach studieren: Infos",
                            "testfach studieren", "testfach bachelor")) == "pass"


def test_both_distinct_keywords_in_the_h1_still_fail():
    r = placement("Testfach studieren – Testfach Bachelor", "Testfach studieren: Infos",
                  "testfach studieren", "testfach bachelor")
    assert status(r) == "fail" and any("both" in i for i in r.issues)


def test_primary_in_the_title_with_bracket_and_inflection():
    r = placement("Testfach studieren", "Testfach (B.A.) im Studium: Infos", "testfach studieren", "testfach bachelor")
    assert status(r) == "pass", r.issues


def test_stuffing_counts_a_keyword_with_brackets_in_between():
    page = fx.page_with_repeated_keyword("Testprogramm (B.A.) studieren", 3, "admission")
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry("Testprogramm studieren", "section", section="admission"))
    assert status(check_no_keyword_stuffing(page, fx.render_faq(page), km, limit=3)) == "pass"   # at the limit


def test_keyword_minimum_is_driven_by_the_new_fit():
    page, html, km = real()
    keep = [k for k in km["keywords"] if k["keyword"] in ("soziale arbeit duales studium",
                                                          "soziale arbeit studieren")]
    assert len(keep) == 2
    r = check_keyword_fit(page, html, {**km, "keywords": keep})
    assert r.score == 100 and status(check_keyword_minimum(r, 75)) == "pass"


# ---------- planted errors (gates) ----------

@pytest.mark.parametrize("name", GATE_PLANTS)
def test_gate_plants_must_fail_the_check(name, tmp_path):
    plant = PLANT_DIR / f"{name}.py"
    text = plant.read_text(encoding="utf-8")
    assert text.startswith("# PLANTS:") and "Must" in text
    assert runpy.run_path(str(plant))["result"](tmp_path) is False


def test_every_plant_file_is_used_by_a_test():
    used = set(MATCH_PLANTS) | set(GATE_PLANTS)
    on_disk = {p.stem for p in PLANT_DIR.glob("*.py")}
    framing_and_payload = {p for p in on_disk if p.startswith(("framing_", "judge_payload_"))}
    assert on_disk - framing_and_payload == used
