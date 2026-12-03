"""The user (2026-12-03, via Control): "Leave fixed terms out". The programme name and the fact
and glossary terms (Studiengebühren, ECTS, …) don't count toward syllables per word: the formula
measures only how we write. Target stays 60; the report shows both numbers."""
from pipeline.checks.text import check_readability, fixed_terms, load_rules, readability_reach

RULES = load_rules()


def page(name):
    return (f"<html><body><p>Du kannst {name} online studieren. Du lernst in Deinem Tempo. "
            f"Im {name} Studium hast Du viel Zeit für Dich.</p></body></html>")


def rules_for(name, facts=(), glossary=None):
    return {**RULES, "fixed_terms": fixed_terms(name, facts, glossary or {})}


def test_plant_long_programme_name_scores_the_same_as_a_short_one():
    short, long = "Kunst", "Wirtschaftsingenieurwesen"
    a = check_readability(page(short), rules_for(short))
    b = check_readability(page(long), rules_for(long))
    assert a.score == b.score


def test_without_fixed_terms_the_long_name_scores_worse_and_the_report_shows_both():
    long = "Wirtschaftsingenieurwesen"
    r = check_readability(page(long), rules_for(long))
    assert r.input["score_all_words"] < r.score              # both numbers are reported
    assert r.input["fixed_words"] >= 2


def test_fact_and_glossary_terms_are_fixed_only_when_long():
    facts = [{"quote": "Die Studiengebühren trägt Dein Praxispartner.", "statement": None,
              "value": "Studiengebühren, Praxispartner"}]
    terms = fixed_terms("Kunst", facts, {"preferred": [{"term": "Leistungspunkte"}]})
    assert {"studiengebühren", "praxispartner", "leistungspunkte", "kunst"} <= terms
    assert "die" not in terms and "trägt" not in terms     # short everyday words still count


def test_plant_our_own_long_words_still_count():
    text = ("<html><body><p>Die Organisationsentwicklungsmaßnahmen ermöglichen "
            "Persönlichkeitsentwicklung.</p></body></html>")
    r = check_readability(text, rules_for("Kunst"))
    assert r.score == r.input["score_all_words"]             # nothing of ours is excused


def test_reach_uses_the_same_rule():
    long = "Wirtschaftsingenieurwesen"
    assert readability_reach(page(long), rules_for(long))["asw"] < \
        readability_reach(page(long), RULES)["asw"]


def test_build_reports_both_numbers(tmp_path):
    from tests.test_build_loop import FakeRunner, run
    rnd = run(FakeRunner(), tmp_path=tmp_path)["report"]["rounds"][0]
    rb = rnd["readability"]
    assert "prose_score" in rb and "prose_score_all_words" in rb


# ---------- the user's pick (2026-12-03, option 2): "Only fact values + glossary" ----------

def test_plant_word_from_a_quote_is_not_excused_but_a_value_word_is():
    facts = [{"quote": "Das Studium dauert lange, Studiengebühren fallen an.",
              "statement": "Das Studium ist teuer.", "value": "Studiengebühren"}]
    terms = fixed_terms("Kunst", facts, {})
    assert "studiengebühren" in terms                # from the value
    assert "studium" not in terms                    # only in the quote / statement


def test_source_of_fixed_terms_is_config():
    assert RULES["readability"]["fixed_terms_from"] == ["programme_name", "fact_values", "glossary"]


def test_plant_everyday_words_in_a_value_still_count():
    """The user named Studium and Monate as words that count normally; real fact values are
    often whole sentences, so the syllable floor (config, 4) keeps them in."""
    rules = load_rules()
    facts = [{"quote": "", "value": "Das Studium dauert 36 Monate; Studiengebühren übernimmt der Praxispartner."}]
    terms = fixed_terms("Kunst", facts, {}, rules["readability"]["fixed_terms_min_syllables"])
    assert "studium" not in terms and "monate" not in terms
    assert {"studiengebühren", "praxispartner"} <= terms
