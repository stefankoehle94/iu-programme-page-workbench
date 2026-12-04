"""Keyword rule vs tone judge (Control, 2026-12-03, first real soziale-arbeit run): the writer
forced stiff exact phrases ("Dein Soziale Arbeit Studium:"), the judge rightly rejected them,
the reviser's natural rewrite then lost the keyword. The fix is the cause:
- keyword matching accepts natural German: compounds, and a section heading that already names
  the programme carries those words for the section text;
- study-model keywords are planned for the study-model section, never the hero;
- readability that this vocabulary can't reach is reported, not looped."""
import yaml
from pathlib import Path

import pytest

from pipeline.build.gates import check_keyword_fit
from pipeline.build.keyword_match import matches

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("kw,text", [
    ("soziale arbeit studium", "Das Studium der Sozialen Arbeit dauert 36 Monate."),
    ("soziale arbeit studium", "Dein Soziale-Arbeit-Studium beginnt jederzeit."),
    ("soziale arbeit", "Du lernst die Grundlagen der Sozialarbeit."),
    ("soziale arbeit studium start", "Der Studienstart in Sozialer Arbeit ist jederzeit möglich."),
])
def test_natural_german_forms_count(kw, text):
    assert matches(kw, text), (kw, text)


@pytest.mark.parametrize("kw,text", [
    ("soziale arbeit studium", "Du arbeitest sozial engagiert im Team."),      # studium missing
    ("soziale arbeit", "Die Arbeit ist vielfältig."),                          # sozial missing
])
def test_plant_missing_words_still_fail(kw, text):
    assert not matches(kw, text)


def _html(sec_key, heading, body):
    return (f'<html lang="de"><head><title>t</title></head><body><h1>H</h1>'
            f'<section data-section="{sec_key}"><h2>{heading}</h2><p>{body}</p></section>'
            '</body></html>')


def _map(kw, sec):
    return {"keywords": [{"keyword": kw, "target": "section", "section": sec, "must_appear": True}]}


def test_tone_approved_rewrite_still_counts_for_the_keyword():
    """Round 2's natural rewrite: the heading names the programme, the text says 'ohne Abitur'."""
    html = _html("admission", "Kann ich Soziale Arbeit studieren?",
                 "Ja. Für den Einstieg zählt Deine Vorbildung, dafür gibt es mehrere Wege. "
                 "Auch ohne Abitur kannst Du einsteigen, wenn Du eine Ausbildung hast.")
    r = check_keyword_fit({}, html, _map("soziale arbeit studieren ohne abitur", "admission"))
    assert r.passed, r.issues


def test_plant_rest_words_missing_from_the_section_still_fail():
    html = _html("admission", "Kann ich Soziale Arbeit studieren?",
                 "Ja. Für den Einstieg zählt Deine Vorbildung, dafür gibt es mehrere Wege. "
                 "Mit Abitur geht es sofort.")
    r = check_keyword_fit({}, html, _map("soziale arbeit studieren ohne abitur", "admission"))
    assert not r.passed


def test_plant_heading_words_must_really_be_in_the_heading():
    html = _html("admission", "Wie komme ich rein?", "Auch ohne Abitur kannst Du einsteigen.")
    r = check_keyword_fit({}, html, _map("soziale arbeit studieren ohne abitur", "admission"))
    assert not r.passed


# ---------- planner: study-model keywords by intent ----------

def test_study_model_keywords_are_planned_for_the_study_model_section():
    t = yaml.safe_load((ROOT / "config" / "keyword_templates.yaml").read_text(encoding="utf-8"))
    sec = {k: v["section"] for k, v in t["topics"].items()}
    for p in ("{name} duales studium", "{name} fernstudium", "{name} online studieren"):
        tpl = next(x for x in t["templates"] if x["pattern"] == p)
        assert sec[tpl["topic"]] == "models", p      # the study-model section (basics 2026-12-04)


# ---------- prompts ----------

def test_writer_and_reviser_place_keywords_only_in_natural_sentences():
    for name in ("writer.md", "reviser.md"):
        text = (ROOT / "prompts" / name).read_text(encoding="utf-8")
        assert "never as a label" in text, name
        assert "heading already names" in text, name


def test_reviser_applies_the_judge_tone_rewrite():
    text = (ROOT / "prompts" / "reviser.md").read_text(encoding="utf-8")
    assert "tone_voice" in text and "rewrite" in text and "jargon" in text


# ---------- readability out of reach ----------

def test_readability_reach_reports_the_numbers():
    from pipeline.checks.text import readability_reach, load_rules
    rules = load_rules()
    hard = ('<html><body><p>Sozialarbeiterinnen beraten Familien. Studiengebühren übernimmt '
            'Dein Praxispartner. Lehrveranstaltungen finden digital statt.</p></body></html>')
    r = readability_reach(hard, rules)
    assert r["reachable"] is False and r["asl_needed"] < r["min_asl"] and r["asw"] > 2


def test_ordinary_text_is_reachable():
    from pipeline.checks.text import readability_reach, load_rules
    easy = "<html><body><p>Du lernst viel. Das macht Spaß. Du kannst gut starten.</p></body></html>"
    assert readability_reach(easy, load_rules())["reachable"] is True


def test_loop_spends_no_round_on_unreachable_readability():
    from pipeline.build.loop import readability_gap
    out_of_reach = {"reachable": False, "asw": 2.0, "asl_needed": 3.1, "min_asl": 7}
    assert readability_gap(60, 45.0, out_of_reach) == 0.0
    assert readability_gap(60, 45.0, {"reachable": True}) == 15.0
    assert readability_gap(60, 61.0, {"reachable": True}) == 0.0
    assert readability_gap(None, 45.0, {"reachable": True}) == 0.0
