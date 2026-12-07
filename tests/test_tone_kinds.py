"""Tone & voice blocks only real breaks (the user 2026-12-07: "tone & voice and readability fail
every build"). Planted errors for each rule of the decision:

1. a programme name is a name: a style finding on it never counts; a real break next to it does
2. the judge labels each tone finding's kind; only formal address, pressure and a false or
   unsupported claim block; style notes go to the reviser without blocking
3. a word that is IU's own term inside a cited fact never fails tone
4. a reviser patch that changes the programme name is rejected by code
"""
import json

import pytest

from pipeline.build import sticky, tone_kinds as tk
from pipeline.build.gates import check_tone_voice
from pipeline.checks.text import load_rules, status
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run, with_sentence

RULES = load_rules()
GLOSSARY = {"preferred": [], "forbidden": [{"term": "Credit Points", "use_instead": "ECTS-Punkte"}]}
NAME = "Soziale Arbeit"


def html(*sentences):
    body = "".join(f"<p>{s}</p>" for s in sentences)
    return f"<html><head><title>{NAME} studieren</title></head><body>{body}</body></html>"


def judge(*findings):
    return {"sentences": [], "coverage": [], "tone": list(findings)}


def gate(page_html, *findings, name=NAME):
    return check_tone_voice(page_html, RULES, GLOSSARY, judge(*findings), programme_name=name)


# ---------- 2. blocking vs advisory ----------

STYLE = {"rule": "style", "kind": "style", "id": "s1", "evidence": "passt zu Deinem Alltag",
         "fix": "Sag konkret, wie."}
PAGE = html("Das Studium passt zu Deinem Alltag.", "Du kannst jederzeit starten.")


def test_plant_a_style_only_finding_never_fails_tone_but_stays_in_the_report():
    r = gate(PAGE, STYLE)
    assert status(r) == "pass", r.issues
    assert r.input["findings"] == []
    note = r.input["advisory"][0]
    assert note["evidence"] == "passt zu Deinem Alltag" and note["fix"] and note["kind"] == "style"
    assert any("passt zu Deinem Alltag" in w for w in r.warnings)


@pytest.mark.parametrize("finding", [
    {"rule": "du", "kind": "formal_address", "id": "s1", "evidence": "Ihr Studium", "fix": "Dein"},
    {"rule": "no_pressure", "kind": "pressure", "id": "s1", "evidence": "passt zu Deinem Alltag",
     "fix": "x"},
    {"rule": "style", "kind": "unsupported_claim", "id": "s1", "evidence": "passt zu Deinem Alltag",
     "fix": "Streich es."},
])
def test_plant_formal_address_pressure_and_an_unsupported_claim_still_block(finding):
    page = html("Das Studium passt zu Deinem Alltag.", "Ihr Studium startet jederzeit.")
    r = gate(page, finding)
    assert status(r) == "fail"
    assert r.input["findings"][0]["source"] == "judge" and r.input["findings"][0]["kind"]
    assert r.input["advisory"] == []


def test_a_finding_without_a_kind_takes_the_kind_of_its_rule():
    du = {"rule": "du", "id": "s1", "evidence": "passt zu Deinem Alltag", "fix": "x"}
    style = {"rule": "jargon", "id": "s1", "evidence": "passt zu Deinem Alltag", "fix": "x"}
    assert status(gate(PAGE, du)) == "fail"
    assert status(gate(PAGE, style)) == "pass"


def test_plant_sie_muessen_about_a_programme_is_not_formal_address():
    """The judge's false positive of the Soziale Arbeit build: Sie = the programmes, not the
    reader. The judge labels it style (prompts/judge.md); it must not block."""
    page = html("Viele Studiengänge haben einen NC. Sie müssen sich vorher bewerben.")
    f = {"rule": "du", "kind": "style", "id": "s2", "evidence": "Sie müssen", "fix": "Du musst"}
    assert status(gate(page, f)) == "pass"
    real = {"rule": "du", "kind": "formal_address", "id": "s2", "evidence": "Sie müssen",
            "fix": "Du musst"}
    assert status(gate(page, real)) == "fail"


def test_the_blocking_kinds_come_from_config():
    assert tk.blocking_kinds({"tone_voice": {"blocking_kinds": ["pressure"]}}) == ("pressure",)
    assert tk.blocking_kinds({}) == tk.DEFAULT_BLOCKING
    r = check_tone_voice(PAGE, RULES, GLOSSARY, judge(
        {"rule": "style", "kind": "unsupported_claim", "id": "s1", "evidence": "Deinem Alltag",
         "fix": "x"}), blocking_kinds=("pressure",))
    assert status(r) == "pass"


def test_code_rules_stay_hard_at_zero():
    r = gate(html("Melde Dich nur heute an."))
    assert status(r) == "fail" and r.input["findings"][0]["source"] == "code"


# ---------- 1. the programme name ----------

def test_plant_a_style_finding_on_the_programme_name_does_not_fail_tone():
    page = html("Was lernst Du in Soziale Arbeit?", "Du lernst, wie Menschen sich helfen lassen.")
    f = {"rule": "style", "kind": "style", "id": "s1", "evidence": "in Soziale Arbeit",
         "fix": "in Sozialer Arbeit"}
    r = gate(page, f)
    assert status(r) == "pass"
    assert r.input["advisory"] == []
    assert "programme name" in r.input["ignored"][0]["why"]


def test_plant_a_real_break_next_to_the_name_still_fails():
    page = html("Melde Dich jetzt zu Soziale Arbeit an, sonst ist es zu spät.", "Du kannst starten.")
    f = {"rule": "no_pressure", "kind": "pressure", "id": "s1",
         "evidence": "jetzt zu Soziale Arbeit an, sonst ist es zu spät", "fix": "Streich es."}
    r = gate(page, f)
    assert status(r) == "fail"
    assert r.input["findings"][0]["evidence"].startswith("jetzt zu Soziale Arbeit")
    assert r.input["ignored"] == []


def test_plant_a_code_rule_next_to_the_name_still_fails():
    assert status(gate(html("Soziale Arbeit: nur heute anmelden."))) == "fail"


def test_a_name_that_is_not_in_the_span_does_not_ignore_it():
    f = {"rule": "style", "kind": "style", "id": "s1", "evidence": "passt zu Deinem Alltag",
         "fix": "x"}
    r = gate(PAGE, f)
    assert r.input["ignored"] == [] and len(r.input["advisory"]) == 1


def test_names_programme_is_exact_and_case_blind_only_for_spaces():
    assert tk.names_programme("in Soziale Arbeit", NAME)
    assert not tk.names_programme("in Sozialer Arbeit", NAME)
    assert not tk.names_programme("anything", None)


NAME_PAGE = {"title": "Soziale Arbeit studieren", "meta_description": "m",
             "sections": [{"key": "content", "sentences": [
                 {"id": "s1", "text": "Du lernst Soziale Arbeit kennen.", "type": "fact",
                  "fact_ids": ["f1"]}]}]}


def _with_text(page, text):
    out = json.loads(json.dumps(page))
    out["sections"][0]["sentences"][0]["text"] = text
    return out


def test_plant_a_patch_that_declines_the_name_is_caught():
    assert tk.altered_name(NAME_PAGE, _with_text(NAME_PAGE, "Du lernst in Sozialer Arbeit viel."),
                           NAME) == ["s1"]
    assert tk.altered_name(NAME_PAGE, _with_text(NAME_PAGE, "Du lernst Sozialen Arbeit kennen."),
                           NAME) == ["s1"]


def test_a_patch_that_keeps_deletes_or_moves_the_name_is_fine():
    assert tk.altered_name(NAME_PAGE, _with_text(NAME_PAGE, "Soziale Arbeit lernst Du kennen."),
                           NAME) == []
    assert tk.altered_name(NAME_PAGE, _with_text(NAME_PAGE, "Du lernst das Fach kennen."), NAME) == []
    assert tk.altered_name(NAME_PAGE, NAME_PAGE, NAME) == []


def test_a_title_that_changed_the_name_is_caught():
    new = {**NAME_PAGE, "title": "Sozialer Arbeit studieren"}
    assert tk.altered_name(NAME_PAGE, new, NAME) == ["title"]


def _one(name, before, after, facts=None, fact_ids=()):
    def page(text):
        return {"title": "t", "meta_description": "m", "sections": [{"key": "k", "sentences": [
            {"id": "s1", "text": text, "type": "fact", "fact_ids": list(fact_ids)}]}]}
    return tk.altered_name(page(before), page(after), name, facts)


@pytest.mark.parametrize("name,before,after", [
    ("Psychologie", "Du lernst Psychologie.", "Du lernst Psychologie und psychologische Methoden."),
    ("Psychologie", "Du lernst Psychologie.", "Psychologie macht psychologische Beratung möglich."),
    ("BWL", "Du studierst BWL.", "Du studierst im BWL-Studium."),
    ("Pflege", "Du lernst Pflege.", "Du wirst eine von vielen Pflegekräften."),
    ("Informatik", "Du lernst Informatik.", "Das macht Dich zum Informatiker."),
    ("Soziale Arbeit", "Du lernst Soziale Arbeit.", "Du lernst soziale Arbeit."),
    ("Soziale Arbeit", "Du lernst Soziale Arbeit.", "Du lernst in sozialen Arbeitsfeldern."),
])
def test_a_good_patch_that_only_looks_like_the_name_is_not_rejected(name, before, after):
    assert _one(name, before, after) == []


def test_a_form_the_cited_quote_itself_has_is_not_the_name_changed():
    facts = {"f1": {"quote": "Fachkräfte der Sozialen Arbeit arbeiten in vielen Feldern.",
                    "value": ""}}
    assert _one(NAME, "Du lernst Soziale Arbeit.", "Du wirst Fachkraft der Sozialen Arbeit.",
                facts, ["f1"]) == []
    # the same form with no quote behind it is the name changed
    assert _one(NAME, "Du lernst Soziale Arbeit.", "Du wirst Fachkraft der Sozialen Arbeit.") == ["s1"]


def test_plant_in_sozialer_arbeit_replacing_the_name_is_rejected():
    assert _one(NAME, "Du lernst Soziale Arbeit.", "Du lernst in Sozialer Arbeit.") == ["s1"]
    assert _one("Psychologie", "Du lernst Psychologie.", "Du lernst Psychologien.") == ["s1"]


def test_the_comparison_is_per_sentence_not_per_section():
    page = {"title": "t", "meta_description": "m", "sections": [{"key": "k", "sentences": [
        {"id": "s1", "text": "Du lernst Soziale Arbeit.", "type": "fact", "fact_ids": []},
        {"id": "s2", "text": "Es gibt viele Felder.", "type": "fact", "fact_ids": []}]}]}
    new = json.loads(json.dumps(page))
    new["sections"][0]["sentences"][0]["text"] = "Du lernst das Fach."          # name dropped
    new["sections"][0]["sentences"][1]["text"] = "Hier hilft Sozialer Arbeit viel."   # elsewhere
    assert tk.altered_name(page, new, NAME) == []


# ---------- 3. IU's own wording ----------

FACTS = {"f_content": {"quote": "Neben fachlichen Grundlagen stärkst Du interkulturelle und "
                                "betriebswirtschaftliche Kompetenzen.", "value": ""}}
IU_PAGE = {"sections": [{"key": "content", "sentences": [
    {"id": "s1", "text": "Neben fachlichen Grundlagen stärkst Du interkulturelle und "
                         "betriebswirtschaftliche Kompetenzen.", "type": "fact",
     "fact_ids": ["f_content"]},
    {"id": "s2", "text": "Du entwickelst Kompetenzen im Alltag.", "type": "fact", "fact_ids": []}]}]}


def test_plant_a_word_in_a_cited_fact_never_counts_as_a_tone_failure():
    f = {"rule": "jargon", "kind": "style", "id": "s1", "evidence": "Kompetenzen",
         "fix": "Fähigkeiten"}
    [marked] = tk.mark_iu_wording([f], IU_PAGE, FACTS)
    assert "IU's own wording" in marked["ignore"]
    page = html("Neben fachlichen Grundlagen stärkst Du interkulturelle und "
                "betriebswirtschaftliche Kompetenzen.")
    r = gate(page, marked)
    assert status(r) == "pass"
    assert r.input["advisory"] == [] and "IU's own wording" in r.input["ignored"][0]["why"]


def test_the_same_word_in_a_sentence_without_that_fact_stays_a_note():
    f = {"rule": "jargon", "kind": "style", "id": "s2", "evidence": "Kompetenzen", "fix": "x"}
    assert "ignore" not in tk.mark_iu_wording([f], IU_PAGE, FACTS)[0]


def test_a_multi_word_span_is_ignored_when_every_word_is_in_the_fact():
    f = {"rule": "jargon", "kind": "style", "id": "s1",
         "evidence": "interkulturelle und betriebswirtschaftliche Kompetenzen", "fix": "x"}
    assert "ignore" in tk.mark_iu_wording([f], IU_PAGE, FACTS)[0]


def test_plant_a_blocking_kind_is_never_ignored_as_iu_wording():
    f = {"rule": "no_pressure", "kind": "pressure", "id": "s1", "evidence": "Kompetenzen",
         "fix": "x"}
    assert "ignore" not in tk.mark_iu_wording([f], IU_PAGE, FACTS)[0]


# ---------- sticky keeps the kind ----------

def _page(*texts):
    return {"title": "T", "meta_description": "M",
            "sections": [{"key": "a", "sentences": [{"id": f"s{i + 1}", "text": t, "type": "fact",
                                                      "fact_ids": ["f"]} for i, t in enumerate(texts)]}]}


def test_a_blocking_judge_finding_counts_in_unchanged_text_and_is_carried_with_its_kind():
    first = _page("Das ist falsch.", "Du lernst Recht.")
    mem = sticky.remember([{"rule": "style", "kind": "unsupported_claim", "id": "s1",
                            "evidence": "falsch", "fix": "x"}], first)
    tone, _ = sticky.apply([], first, mem, hard_rules=("du", "no_pressure"))
    assert tone[0]["kind"] == "unsupported_claim"
    tone, _ = sticky.apply([{"rule": "style", "kind": "unsupported_claim", "id": "s2",
                             "evidence": "Recht", "fix": "x"}], first, sticky.remember([], first),
                           hard_rules=("du", "no_pressure"))
    assert len(tone) == 1                              # a blocking kind counts anywhere


def test_a_style_finding_in_unchanged_text_is_dropped_by_sticky():
    first = _page("Du lernst Recht.")
    tone, log = sticky.apply([{"rule": "style", "kind": "style", "id": "s1", "evidence": "Recht",
                               "fix": "x"}], first, sticky.remember([], first), hard_rules=("du",))
    assert tone == [] and log["sticky_dropped"]


# ---------- in the build loop ----------

ADMISSION = "Du kannst mit Abitur oder Fachabitur starten."


class StyleJudge(FakeRunner):
    """Round 1's judge finds one tone finding and calls one sentence partly (so a reviser round
    follows); later judges find nothing."""
    FINDING = {"rule": "style", "kind": "style", "id": "s8", "evidence": "Lies in Ruhe nach",
               "fix": "Sag, was Du lesen kannst."}

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        if "coverage" in out and self.count("judge") == 1:
            out["tone"] = [dict(self.FINDING)]
        return out


def test_a_style_only_judge_finding_does_not_block_release_and_reaches_the_reviser(tmp_path):
    runner = StyleJudge(verdicts=[{4: "partly"}, {}])
    result = run(runner, tmp_path=tmp_path, max_rounds=3)
    rounds = result["report"]["rounds"]
    assert "tone_voice" not in rounds[0]["failed"]
    assert rounds[0]["partly"]                       # a reviser round follows, for another reason
    note = rounds[0]["gates"]
    tone = next(g for g in note if g["name"] == "tone_voice")
    assert tone["status"] == "pass" and tone["advisory"][0]["evidence"] == "Lies in Ruhe nach"
    rev = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][0]["failures"]
    assert rev["tone_notes"][0]["evidence"] == "Lies in Ruhe nach"
    assert rev["tone_notes"][0]["rewrite"] and "tone_rewrites" not in rev
    assert "tone_voice" not in [g["name"] for g in rev["gates"]]
    assert result["status"] == "auto_released"


class ClaimJudge(StyleJudge):
    FINDING = {"rule": "style", "kind": "unsupported_claim", "id": "s8",
               "evidence": "Lies in Ruhe nach", "fix": "Streich es."}


def test_plant_an_unsupported_claim_tone_finding_blocks_in_the_loop(tmp_path):
    runner = ClaimJudge()
    result = run(runner, tmp_path=tmp_path, max_rounds=1)
    r1 = result["report"]["rounds"][0]
    assert "tone_voice" in r1["failed"]
    assert result["status"] != "auto_released"
    assert "tone_hard" in r1["failing"]


# ---------- 4. the loop rejects a patch that changes the programme name ----------

NAMED = "Du lernst Testprogramm mit Abitur oder Fachabitur kennen."


def _named(out, text):
    return with_sentence(out, ADMISSION, text=text)


def test_plant_a_reviser_patch_that_declines_the_programme_name_is_rejected(tmp_path):
    first = _named(fx.good_writer_output(), NAMED)
    bad = _named(fx.good_writer_output(), "Du lernst Testprogrammes mit Abitur oder Fachabitur kennen.")
    good = _named(fx.good_writer_output(), "Mit Abitur oder Fachabitur lernst Du Testprogramm kennen.")
    runner = FakeRunner(writer_outputs=[first], reviser_outputs=[bad, good],
                        verdicts=[{4: "partly"}, {4: "partly"}, {}])
    result = run(runner, tmp_path=tmp_path, max_rounds=4)
    rounds = result["report"]["rounds"]
    assert "programme name" in rounds[1]["rejected"]
    second = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][1]
    assert "programme name" in second["rejected_attempt"]["why"]
    assert "exactly" in second["rejected_attempt"]["instruction"]
    assert "Testprogrammes" not in json.dumps(result["page"], ensure_ascii=False)


def test_a_label_that_disagrees_with_its_rule_is_warned_about():
    f = {"rule": "du", "kind": "style", "id": "s1", "evidence": "passt zu Deinem Alltag", "fix": "x"}
    r = gate(PAGE, f)
    assert status(r) == "pass" and any("labelled a 'du' finding as 'style'" in w for w in r.warnings)


class IuWordJudge(FakeRunner):
    """The judge flags Kompetenzen in a sentence that cites a fact whose quote has the word."""

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        if "coverage" in out and self.count("judge") == 1:
            out["tone"] = [{"rule": "jargon", "kind": "style", "id": "s3",
                            "evidence": "Fernstudium", "fix": "Fähigkeiten"}]
        return out


def test_loop_a_word_in_a_cited_quote_is_ignored_and_not_a_reviser_note(tmp_path):
    doc = fx.fact_doc()
    price = next(f for f in doc["facts"] if f["id"] == "f_price_fern")
    price["quote"] = price["quote"] + " Das Fernstudium ist IU-Wording."
    runner = IuWordJudge(verdicts=[{4: "partly"}, {}])
    result = run(runner, doc=doc, tmp_path=tmp_path, max_rounds=3)
    r1 = result["report"]["rounds"][0]
    tone = next(g for g in r1["gates"] if g["name"] == "tone_voice")
    assert tone["status"] == "pass"
    assert any("IU's own wording" in i["why"] for i in tone["ignored"])
    assert tone["advisory"] == []
    rev = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][0]["failures"]
    assert "tone_notes" not in rev and "tone_rewrites" not in rev


def test_plant_a_patch_that_broke_a_check_and_changed_the_name_gets_both_sentences(tmp_path):
    first = _named(fx.good_writer_output(), NAMED)
    # declines the name AND adds a pressure phrase (a hard gate) in the same sentence
    both = _named(fx.good_writer_output(),
                  "Du lernst Testprogrammes mit Abitur oder Fachabitur kennen, nur heute.")
    good = _named(fx.good_writer_output(), "Mit Abitur oder Fachabitur lernst Du Testprogramm kennen.")
    runner = FakeRunner(writer_outputs=[first], reviser_outputs=[both, good],
                        verdicts=[{4: "partly"}, {4: "partly"}, {}])
    run(runner, tmp_path=tmp_path, max_rounds=4)
    second = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][1]
    ins = second["rejected_attempt"]["instruction"]
    assert "broke" in ins and "programme name" in ins and "exactly as given" in ins
