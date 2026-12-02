"""v2 text checks: glossary gate, keyword brief score, paragraph readability."""
from pathlib import Path

import pytest

from pipeline.checks.text import (check_glossary, check_keywords, load_glossary,
                                  load_rules, paragraph_readability)

PLANTED = Path(__file__).parent / "planted_errors" / "text"
GLOSSARY = {"preferred": [], "forbidden": [{"term": "Fernstudium", "use_instead": "Online-Studium"}]}


@pytest.fixture(scope="module")
def rules():
    return load_rules()


def page(body="<p>Du lernst online.</p>", title="Dein Studium", desc="Du studierst online.", h1="Titel"):
    return (f'<html lang="de"><head><title>{title}</title>'
            f'<meta name="description" content="{desc}"></head>'
            f"<body><h1>{h1}</h1>{body}</body></html>")


# ---------- glossary ----------

def test_load_glossary_default_has_lists():
    g = load_glossary()
    assert isinstance(g, dict) and isinstance(g.get("forbidden"), list)


def test_load_glossary_from_path(tmp_path):
    p = tmp_path / "g.yaml"
    p.write_text("forbidden:\n  - {term: Foo, use_instead: Bar}\n", encoding="utf-8")
    assert load_glossary(p)["forbidden"][0]["term"] == "Foo"


def test_glossary_known_good_passes():
    r = check_glossary(page(), GLOSSARY)
    assert (r.name, r.kind, r.passed) == ("glossary", "gate", True)


def test_glossary_empty_is_not_run():
    """Stefan 2026-12-02: no check passes without its input."""
    r = check_glossary(page("<p>Fernstudium</p>"), {"preferred": [], "forbidden": []})
    assert r.status == "not_run" and not r.passed


def test_glossary_plant_term_in_body():
    """PLANT: forbidden term in the body text."""
    r = check_glossary(page("<p>Dein fernstudium startet bald.</p>"), GLOSSARY)
    assert not r.passed
    assert "Fernstudium" in r.issues[0] and "Online-Studium" in r.issues[0]
    assert r.hits == ["fernstudium"]


def test_glossary_plant_term_in_meta_only():
    """PLANT: forbidden term only in the meta description."""
    r = check_glossary(page(desc="Dein Fernstudium"), GLOSSARY)
    assert not r.passed


def test_glossary_whole_word_only():
    assert check_glossary(page("<p>Das Fernstudiums-Angebot</p>"), GLOSSARY).passed is True


def test_glossary_ignores_script_text():
    assert check_glossary(page("<script>var Fernstudium=1</script>"), GLOSSARY).passed


# ---------- keywords ----------

def test_keywords_known_good_full_score():
    html = page("<p>Soziale Arbeit studieren.</p>", title="Soziale Arbeit", desc="Soziale Arbeit online", h1="Soziale Arbeit")
    r = check_keywords(html, ["soziale arbeit"])
    assert (r.name, r.kind, r.passed, r.score) == ("keywords", "score", True, 100.0)
    assert r.hits == ["Soziale Arbeit"]


def test_keywords_empty_list_is_not_run():
    """Stefan 2026-12-02: 'Keyword pass altho there was no research' must not happen."""
    r = check_keywords(page(), [])
    assert r.passed is False and r.status == "not_run" and r.score is None
    assert r.issues[0].startswith("not run:")


def test_keywords_plant_missing_everywhere():
    """PLANT: keyword absent from title, h1, meta description and body."""
    r = check_keywords(page(), ["Psychologie"])
    assert not r.passed and r.score == 0.0
    assert any("Psychologie" in i and "title" in i for i in r.issues)
    assert any("body" in i for i in r.issues)


def test_keywords_plant_not_in_title_or_h1():
    """PLANT: keyword only in body and meta: score 50, not passed."""
    r = check_keywords(page("<p>Wir sprechen über Informatik.</p>", desc="Informatik"), ["Informatik"])
    assert r.score == 50.0 and not r.passed


def test_keywords_plant_not_in_body():
    """PLANT: keyword in title and h1 but not in body."""
    r = check_keywords(page(title="Informatik", h1="Informatik"), ["Informatik"])
    assert r.score == 50.0 and not r.passed


def test_keywords_score_rounded_one_decimal():
    html = page("<p>alpha</p>", title="alpha", h1="x", desc="x")
    r = check_keywords(html, ["alpha", "beta", "gamma"])  # 2 of 12 places
    assert r.score == 16.7


# ---------- paragraph readability ----------

def test_paragraph_readability_simple_scores_at_target(rules):
    rows = paragraph_readability(page("<p>Du lernst online. Das ist gut. Du hast Zeit.</p>"), rules)
    assert len(rows) == 1 and set(rows[0]) == {"text", "score"}
    assert rows[0]["score"] >= rules["readability"]["target_min"]


def test_paragraph_readability_skips_short(rules):
    assert paragraph_readability(page("<p>Nur vier Wörter hier.</p>"), rules) == []


def test_paragraph_readability_plant_long_sentence(rules):
    """PLANT: one very long compound sentence."""
    html = (PLANTED / "readability_long_sentence.html").read_text(encoding="utf-8")
    rows = paragraph_readability(html, rules)
    assert len(rows) == 1 and rows[0]["score"] < 30
