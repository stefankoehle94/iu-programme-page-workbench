"""keyword_placement (offline tree run 2026-12-02; since the scope reduction the degree is no
longer in the H1): "Testfach studieren – Duales Studium" holds the word "Studium" from the study model's own name, so the
H1 looked like it held both the primary "… studieren" and variant 1 "… studium"."""
from pipeline.build.gates import check_keyword_placement
from pipeline.checks.text import status

KMAP = {"keywords": [{"keyword": "testfach studieren", "priority": "primary", "target": "title"},
                     {"keyword": "testfach studium", "priority": "primary_variant", "target": "h1"}]}


def html(h1):
    return f"<html><head><title>Testfach studieren</title></head><body><h1>{h1}</h1></body></html>"


def test_model_name_words_dont_make_a_both_failure():
    page = {"meta": {"model": "Duales Studium"}}
    r = check_keyword_placement(page, html("Testfach studieren – Duales Studium"), KMAP)
    assert status(r) == "pass", r.issues


# "studieren" / "studium" share a stem since the keyword matcher (check-quality audit
# 2026-12-02: one keyword, never "both"); the "both" plants use a distinct variant 1.
KMAP_DISTINCT = {"keywords": [KMAP["keywords"][0],
                              {"keyword": "testfach bachelor", "priority": "primary_variant",
                               "target": "h1"}]}


def test_planted_both_keywords_still_fail_without_a_model_name():
    r = check_keyword_placement({}, html("Testfach studieren und Testfach Bachelor"), KMAP_DISTINCT)
    assert status(r) == "fail" and "both" in r.issues[0]


def test_planted_both_keywords_still_fail_when_the_model_name_doesnt_explain_them():
    page = {"meta": {"model": "Fernstudium"}}
    r = check_keyword_placement(page, html("Testfach studieren: Testfach Bachelor – Fernstudium"),
                                KMAP_DISTINCT)
    assert status(r) == "fail" and "both" in r.issues[0]
