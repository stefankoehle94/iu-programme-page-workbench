"""Readable check findings (the user on 8501, 2026-12-03: the "Why" column was one run-on
paragraph "s7: partly (…); s8: partly (…); s30: …"; "this table can be improved for
readability"). One finding per line: the page sentence quoted (never "s7"), "Fix: …" under it;
3 shown, then "Show N more"; passed rows on one line; Rounds only when there was more than one."""
from app import page_checks as pc

SENT = {"s7": "Das Studium dauert 36 Monate.", "s30": "Laut BA (Stand 2025): Median 4.997 €."}


def test_sentence_id_becomes_the_quoted_sentence():
    assert pc.finding("s7: partly (the fact says 6 semesters)", SENT) == \
        ("Das Studium dauert 36 Monate.", "only partly backed: the fact says 6 semesters")


def test_issue_with_its_own_quote_uses_it():
    q, fix = pc.finding("s30: number(s) 2025 not in the cited facts: 'Laut BA (Stand 2025): Median 4.997 €.'", {})
    assert q == "Laut BA (Stand 2025): Median 4.997 €." and fix == "number(s) 2025 not in the cited facts"


def test_style_guide_finding():
    q, fix = pc.finding("Style guide (judge): 'Dein Soziale Arbeit Studium:' – Lass die Keyword-Floskel weg.", {})
    assert q == "Dein Soziale Arbeit Studium:" and fix == "Lass die Keyword-Floskel weg."


def test_plant_unknown_sentence_id_never_shows_a_bare_id():
    """PLANT: 's99' without its sentence must not appear as the quote."""
    q, fix = pc.finding("s99: partly (x)", SENT)
    assert q is None and "s99" not in fix


def test_run_on_why_splits_into_findings():
    why = "s7: partly (a); s8: partly (b); s30: number(s) 2025 not in the cited facts: 'x'"
    assert len(pc.findings({"why": why})) == 3


def test_findings_html_shows_three_then_more_and_escapes():
    row = {"issues": [f"s7: partly (n{i})" for i in range(5)] + ["<b>raw</b>"]}
    h = pc.findings_html(row, SENT)
    assert h.count("<li>") == 6 and "Show 3 more" in h
    assert "„Das Studium dauert 36 Monate.“" in h and "Problem: only partly backed: n0" in h
    assert "<b>raw</b>" not in h


def test_passed_rows_are_one_line_and_rounds_only_when_more_than_one():
    one = {**pc._row("a", "pass", history=["round 1: pass"]), "line": "All good.", "explain": ""}
    h = pc.rows_html([one], SENT)
    assert "Rounds" not in h and h.count("<td") == 2 and "All good." in h
    two = {**pc._row("b", "note", why="s7: partly (x)", history=["round 1: fail", "round 2: score note"]),
           "line": "", "explain": ""}
    h2 = pc.rows_html([one, two], SENT)
    assert "Rounds" in h2 and "„Das Studium dauert 36 Monate.“" in h2


from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: E402,F401


def test_plant_page_view_never_shows_bare_sentence_ids(root):  # noqa: F811
    """PLANT: the run-on 'why' the user saw renders as quoted sentences, one per line."""
    import json
    page = root / "data/pages" / SLUG
    (page / "page.json").write_text(json.dumps({"sections": [{"key": "cost", "sentences": [
        {"id": "s7", "text": "Das Studium dauert 36 Monate.", "type": "fact", "fact_ids": []},
        {"id": "s8", "text": "Du zahlst 329 € im Monat.", "type": "fact", "fact_ids": []}]}]}))
    rep = json.loads((page / "report.json").read_text())
    rep["rounds"][-1]["diagnosis"].append(
        {"kind": "score", "name": "support", "cause": "s7: partly (the fact says 6 semesters); s8: partly (no price fact)"})
    (page / "report.json").write_text(json.dumps(rep))
    t = _text(_run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview"))
    assert "„Das Studium dauert 36 Monate.“" in t and "„Du zahlst 329 € im Monat.“" in t
    assert "s7:" not in t and "s8:" not in t


def test_only_judge_findings_are_labelled_fix():
    """Review: a diagnosis is a problem, not a fix."""
    assert pc.finding_label("s30: number(s) 2025 not in the cited facts: 'x'") == "Problem"
    assert pc.finding_label("Style guide (judge): 'a' – Schreib b.") == "Fix (Style guide)"
    h = pc.findings_html({"issues": ["top fact is a gap: state_recognition"]}, {})
    assert "Problem: top fact is a gap: state_recognition" in h and "Fix:" not in h


def test_plant_judge_without_a_fix_is_not_called_a_fix():
    q, msg = pc.finding("Plain words (judge): 'ganzheitliche Kompetenzen'", {})
    assert q == "ganzheitliche Kompetenzen" and msg == "Plain words flags this sentence"
    assert pc.finding_label("Plain words (judge): 'x'") == "Problem (Plain words)"


def test_plant_dash_inside_a_word_does_not_split():
    q, fix = pc.finding("Style guide (judge): 'Duales myStudium-Angebot' – Schreib einfach.", {})
    assert q == "Duales myStudium-Angebot" and fix == "Schreib einfach."


def test_run_on_split_knows_every_finding_start():
    why = ("keyword 'a' missing at hero; top fact is a gap: price; "
           "Plain words (judge): 'x' – y; outside-world fact stated as an IU outcome (danach)")
    assert len(pc.findings({"why": why})) == 4


def test_recheck_and_lighthouse_rows_carry_issues():
    rep = {"kept_round": 1, "rounds": [{"gates": [
        {"name": "tone_voice", "kind": "gate", "status": "pass", "passed": True, "issues": []}]}]}
    recheck = {"page_sha256": "h", "checks": [
        {"name": "tone_voice", "status": "fail", "issues": ["Style guide (judge): 'a' – b", "Plain words (judge): 'c' – d"]}]}
    rows = pc.check_rows(rep, None, {}, recheck, "h")
    tv = next(r for r in rows if r["name"] == "tone_voice")
    assert tv["status"] == "fail" and len(pc.findings(tv)) == 2
