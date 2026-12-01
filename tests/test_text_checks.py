"""Tests for pipeline/checks/text.py (written before the code exists).

Planted-error pages live in tests/planted_errors/text/. Rules come from the
real config/text_rules.yaml, so the config lists are what gets tested.
"""
from pathlib import Path

import pytest

from pipeline.checks.text import (
    CheckResult,
    check_du,
    check_one_primary_cta,
    check_pressure,
    check_readability,
    check_seo,
    count_syllables,
    load_rules,
    run_text_checks,
)

PLANTED = Path(__file__).resolve().parent / "planted_errors" / "text"


@pytest.fixture(scope="module")
def rules():
    return load_rules()


def page(path_name):
    return (PLANTED / f"{path_name}.html").read_text(encoding="utf-8")


def wrap(body, title="Dein Studium", lang="de"):
    """Small valid German page around a body snippet, for one-line cases."""
    return (f'<html lang="{lang}"><head><title>{title}</title></head>'
            f"<body><h1>Titel</h1>{body}</body></html>")


# ---- result shape and rules ------------------------------------------------

def test_load_rules_reads_real_config(rules):
    """load_rules() returns the lists from config/text_rules.yaml."""
    assert "Sie" in rules["formal_address"]
    assert "limitiert" in rules["pressure_phrases"]
    assert rules["readability"]["target_min"] == 60


def test_check_result_fields():
    """CheckResult carries name, kind, passed, score, issues, warnings."""
    r = CheckResult(name="x", kind="gate", passed=True, score=None, issues=[], warnings=[])
    assert (r.name, r.kind, r.passed, r.score) == ("x", "gate", True, None)


# ---- check_du (gate) -------------------------------------------------------

def test_du_known_good_passes(rules):
    """Known good: Du / Dein / Dir pass with no issues."""
    r = check_du(wrap("<p>Du studierst online. Dein Studium passt zu Dir.</p>"), rules)
    assert r.kind == "gate" and r.passed and not r.issues


def test_du_plant_sie_mid_sentence_fails(rules):
    """PLANT: 'Wir beraten Sie gern.' fails and the issue names 'Sie'."""
    r = check_du(page("du_formal_mid_sentence"), rules)
    assert not r.passed
    assert any("Sie" in i and "beraten" in i for i in r.issues)


def test_du_plant_ihre_mid_sentence_fails(rules):
    """PLANT: 'Das ist Ihre Chance.' fails and the issue names 'Ihre'."""
    r = check_du(page("du_formal_ihre"), rules)
    assert not r.passed
    assert any("Ihre" in i for i in r.issues)


def test_du_sentence_start_is_only_a_warning(rules):
    """Ambiguous: 'Sie studieren gern.' passes with exactly one warning."""
    r = check_du(wrap("<p>Sie studieren gern.</p>"), rules)
    assert r.passed and not r.issues and len(r.warnings) == 1


def test_du_start_after_question_mark_is_a_warning(rules):
    """A capitalised 'Ihr' right after '? ' counts as a sentence start."""
    r = check_du(wrap("<p>Wer kommt? Ihr kommt bald.</p>"), rules)
    assert r.passed and len(r.warnings) == 1


def test_du_start_of_element_is_a_warning(rules):
    """The start of a new element is a sentence start, not a failure."""
    r = check_du(wrap("<p>Du lernst.</p><p>Sie lernen.</p>"), rules)
    assert r.passed and len(r.warnings) == 1


def test_du_lowercase_sie_ihr_never_counts(rules):
    """Lowercase 'sie' and 'ihr' are ordinary German words, no issue, no warning."""
    r = check_du(wrap("<p>Wir sehen sie. Das gehört ihr.</p>"), rules)
    assert r.passed and not r.issues and not r.warnings


# ---- check_one_primary_cta (gate) ------------------------------------------

def test_cta_known_good_passes(rules):
    """Known good: exactly one primary CTA passes."""
    r = check_one_primary_cta(page("known_good"), rules)
    assert r.kind == "gate" and r.passed


def test_cta_plant_zero_primary_fails(rules):
    """PLANT: no primary CTA fails."""
    assert not check_one_primary_cta(page("cta_none"), rules).passed


def test_cta_plant_two_primary_fails(rules):
    """PLANT: two primary CTAs (one <a>, one <button>) fails."""
    assert not check_one_primary_cta(page("cta_two"), rules).passed


def test_cta_secondary_does_not_count(rules):
    """Secondary CTAs are ignored: one primary plus two secondary still passes."""
    html = wrap('<a data-cta="primary" href="#">A</a>'
                '<a data-cta="secondary" href="#">B</a>'
                '<button data-cta="secondary">C</button>')
    assert check_one_primary_cta(html, rules).passed


# ---- check_pressure (gate) -------------------------------------------------

def test_pressure_known_good_passes(rules):
    """Known good: calm text passes."""
    r = check_pressure(page("known_good"), rules)
    assert r.kind == "gate" and r.passed and not r.issues


def test_pressure_plant_scarcity_fails(rules):
    """PLANT: 'Begrenzte Plätze' (fake scarcity) fails and names the phrase."""
    r = check_pressure(page("pressure_scarcity"), rules)
    assert not r.passed
    assert any("begrenzte plätze" in i.lower() for i in r.issues)


def test_pressure_nur_noch_is_a_warning_for_the_judge(rules):
    """Stefan 2026-12-01: 'nur noch' can be harmless, so it warns but does not fail."""
    r = check_pressure(wrap("<p>Nur noch ein Schritt bis zur Bewerbung.</p>"), rules)
    assert r.passed and any("nur noch" in w.lower() for w in r.warnings)


def test_pressure_nur_bis_is_a_warning_for_the_judge(rules):
    """Stefan 2026-12-01: 'nur bis' warns but does not fail."""
    r = check_pressure(wrap("<p>Das gilt nur bis zum dritten Semester.</p>"), rules)
    assert r.passed and r.warnings


def test_pressure_plant_banned_claim_fails(rules):
    """PLANT: 'absolut krisensicher' (banned phrase) fails and names it."""
    r = check_pressure(page("pressure_banned_claim"), rules)
    assert not r.passed
    assert any("absolut krisensicher" in i.lower() for i in r.issues)


def test_pressure_plant_meta_description_only_fails(rules):
    """PLANT: phrase only in the meta description is still caught."""
    r = check_pressure(page("pressure_meta_only"), rules)
    assert not r.passed
    assert any("letzte chance" in i.lower() for i in r.issues)


def test_pressure_phrase_in_title_fails(rules):
    """PLANT: phrase only in <title> is caught."""
    assert not check_pressure(wrap("<p>Ruhig.</p>", title="Nur heute starten"), rules).passed


def test_pressure_is_case_insensitive(rules):
    """'LETZTE CHANCE' matches 'letzte Chance'."""
    assert not check_pressure(wrap("<p>LETZTE CHANCE!</p>"), rules).passed


def test_pressure_word_boundary_unlimitiert(rules):
    """'unlimitiert' must NOT match 'limitiert'."""
    assert check_pressure(wrap("<p>Du hast unlimitiert Zeit.</p>"), rules).passed


def test_pressure_word_boundary_whole_word_garantierte(rules):
    """Decision: boundary is the whole word, so 'garantierte' does NOT match 'garantiert'."""
    assert check_pressure(wrap("<p>Die garantierte Zeit.</p>"), rules).passed


def test_pressure_garantiert_is_a_warning(rules):
    """Stefan 2026-12-01: 'garantiert' warns (judge decides) but does not fail."""
    r = check_pressure(wrap("<p>Du bestehst garantiert.</p>"), rules)
    assert r.passed and any("garantiert" in w.lower() for w in r.warnings)


def test_pressure_ignores_script_text(rules):
    """Only visible text counts: a phrase inside <script> is not flagged."""
    html = wrap("<p>Ruhig.</p><script>var a='letzte Chance';</script>")
    assert check_pressure(html, rules).passed


# ---- count_syllables -------------------------------------------------------

@pytest.mark.parametrize("word,expected", [
    ("Studium", 3), ("Bewerbung", 3), ("Hochschule", 3), ("Ausbildung", 3),
    ("Psychologie", 4), ("Du", 1), ("Beratung", 3), ("Teilzeit", 2),
])
def test_count_syllables_exact(word, expected):
    """Syllable count matches the agreed value for each sample word."""
    assert count_syllables(word) == expected


def test_count_syllables_unlisted_vowel_pair_splits():
    """'io' is not an allowed pair, so 'Radio' = Ra-di-o = 3."""
    assert count_syllables("Radio") == 3


# ---- check_readability (score) ---------------------------------------------

def test_readability_formula_by_hand(rules):
    """'Du studierst online.' = 1 sentence, 3 words, 6 syllables.
    180 - 3 - 58.5 * 2 = 60.0."""
    r = check_readability(wrap("<p>Du studierst online.</p>").replace("<h1>Titel</h1>", ""), rules)
    assert r.kind == "score" and r.score == 60.0 and r.passed


def test_readability_known_good_passes(rules):
    """Known good: short simple sentences reach the target."""
    r = check_readability(page("known_good"), rules)
    assert r.passed and r.score >= rules["readability"]["target_min"]


def test_readability_plant_long_compounds_fails(rules):
    """PLANT: one very long sentence of long compound words scores below 30."""
    r = check_readability(page("readability_long_sentence"), rules)
    assert not r.passed and r.score < 30


def test_readability_score_is_clamped_and_rounded(rules):
    """Score stays within 0..100 and has at most one decimal."""
    r = check_readability(page("readability_long_sentence"), rules)
    assert 0 <= r.score <= 100 and r.score == round(r.score, 1)


def test_readability_ignores_script_and_style(rules):
    """Script and style text must not change the score."""
    base = wrap("<p>Du lernst online. Das ist gut.</p>")
    noisy = wrap("<p>Du lernst online. Das ist gut.</p>"
                 "<script>var langerBezeichnerMitVielenSilben = 1;</script>"
                 "<style>.klasse { color: red; }</style>")
    assert check_readability(base, rules).score == check_readability(noisy, rules).score


# ---- check_seo (score) -----------------------------------------------------

def test_seo_known_good_scores_100(rules):
    """Known good: all five items ok, score 100, passed."""
    r = check_seo(page("known_good"), rules)
    assert r.kind == "score" and r.score == 100 and r.passed and not r.issues


@pytest.mark.parametrize("name,word", [
    ("seo_missing_title", "title"),
    ("seo_english_meta", "meta"),
    ("seo_two_h1", "h1"),
    ("seo_lang_en", "lang"),
    ("seo_noindex", "noindex"),
])
def test_seo_plants_score_80_and_name_the_item(rules, name, word):
    """PLANT: one broken SEO item gives 80, passed False, and an issue naming it."""
    r = check_seo(page(name), rules)
    assert r.score == 80 and not r.passed
    assert any(word in i.lower() for i in r.issues)


def test_seo_missing_meta_description_fails_item(rules):
    """No meta description at all loses the 20 points for that item."""
    html = '<html lang="de"><head><title>Dein Studium</title></head><body><h1>Titel</h1></body></html>'
    assert check_seo(html, rules).score == 80


# ---- run_text_checks -------------------------------------------------------

def test_run_text_checks_names_and_order(rules):
    """Returns the five results with the agreed names."""
    results = run_text_checks(page("known_good"), rules)
    assert [r.name for r in results] == ["du", "one_primary_cta", "no_pressure", "readability", "seo"]


def test_run_text_checks_known_good_passes_all(rules):
    """Known good page passes ALL five checks."""
    assert all(r.passed for r in run_text_checks(page("known_good"), rules))


def test_run_text_checks_loads_rules_by_default():
    """rules=None falls back to load_rules()."""
    assert len(run_text_checks(page("known_good"))) == 5


@pytest.mark.parametrize("name,failing", [
    ("du_formal_mid_sentence", "du"),
    ("du_formal_ihre", "du"),
    ("cta_none", "one_primary_cta"),
    ("cta_two", "one_primary_cta"),
    ("pressure_scarcity", "no_pressure"),
    ("pressure_banned_claim", "no_pressure"),
    ("pressure_meta_only", "no_pressure"),
    ("readability_long_sentence", "readability"),
    ("seo_missing_title", "seo"),
    ("seo_english_meta", "seo"),
    ("seo_two_h1", "seo"),
    ("seo_lang_en", "seo"),
    ("seo_noindex", "seo"),
])
def test_each_plant_fails_exactly_its_own_check(rules, name, failing):
    """PLANT: every planted page fails its own check and no other."""
    failed = [r.name for r in run_text_checks(page(name), rules) if not r.passed]
    assert failed == [failing]


def test_seo_real_german_meta_without_stopwords_passes(rules):
    """Regression (real iu.de text): German meta with few stopwords is still German."""
    html = ('<html lang="de"><head><title>T</title><meta name="description" content="'
            'Dein Bachelorstudium Soziale Arbeit: Kleine Gruppen, persönliche Betreuung, '
            'moderner Campus &amp; virtuelle Lehre"></head><body><h1>T</h1></body></html>')
    assert check_seo(html, rules).score == 100


# ---- fixes from code review (written before the fix) -----------------------

def test_du_plant_sie_inside_link_mid_sentence_fails(rules):
    """PLANT: 'Sie' inside an inline link in the middle of a sentence still fails."""
    assert not check_du(wrap('<p>Wir beraten <a href="#">Sie</a> gern.</p>'), rules).passed


def test_du_plant_sie_in_title_fails(rules):
    """PLANT: formal address in <title> fails too."""
    assert not check_du(wrap("<p>Du lernst.</p>", title="Wir beraten Sie gern"), rules).passed


def test_du_plant_sie_after_abbreviation_fails(rules):
    """PLANT: 'z. B. Sie' is mid-sentence, not a sentence start."""
    assert not check_du(wrap("<p>Wir helfen z. B. Sie und andere.</p>"), rules).passed


def test_du_quote_after_colon_is_sentence_start(rules):
    """An opening quote after ':' still counts as a sentence start (warning only)."""
    r = check_du(wrap("<p>Er fragte: „Sie kommen?“</p>"), rules)
    assert r.passed and len(r.warnings) == 1


def test_readability_abbreviation_is_not_a_sentence_end(rules):
    """'z. B.' does not split the sentence."""
    a = check_readability(wrap("<p>Du lernst z. B. online.</p>"), rules).score
    b = check_readability(wrap("<p>Du lernst zB online.</p>"), rules).score
    assert a == b


def test_readability_inline_link_does_not_split_sentence(rules):
    """An inline link inside a sentence does not cut it in two."""
    a = check_readability(wrap('<p>Du lernst <a href="#">online</a> gut.</p>'), rules).score
    b = check_readability(wrap("<p>Du lernst online gut.</p>"), rules).score
    assert a == b


def test_seo_unclear_language_is_a_warning_not_a_loss(rules):
    """Meta with no language signal ('Bachelor Informatik online') warns but keeps 100."""
    html = ('<html lang="de"><head><title>T</title><meta name="description" '
            'content="Bachelor Informatik online"></head><body><h1>T</h1></body></html>')
    r = check_seo(html, rules)
    assert r.score == 100 and r.warnings


def test_seo_plant_googlebot_noindex(rules):
    """PLANT: noindex via meta name='googlebot' is caught."""
    html = ('<html lang="de"><head><title>T</title><meta name="description" content="Dein Studium">'
            '<meta name="googlebot" content="noindex"></head><body><h1>T</h1></body></html>')
    assert check_seo(html, rules).score == 80
