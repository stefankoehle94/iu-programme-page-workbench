"""Tone & voice converges in the build loop (Control 2026-12-04; the user: "why does it take
multiple runs to fix tone & voice, that should be one of the easiest fixes").

Evidence (Soziale Arbeit build 2026-12-03 23:21): tone_voice failed in all 6 rounds because
- the judge reread the whole page each round and found NEW findings in untouched text;
- it asked to explain terms no fact explains (ECTS, Medianentgelt, Qualifikationsrahmen);
- tone fixes broke other gates ("Laut Quelle" broke no_proof_on_page);
- mechanical slips came back: a label colon, "€ mtl.", a space before punctuation.

1. Sticky judging: from round 2 on, only changed sentences and last round's findings count;
   unchanged sentences keep their verdict. The fresh check blocks only on hard rules.
2. A glossary of standard terms (config/terms.yaml), each backed by a quote from an approved
   host. "Explain X" without an entry becomes "use a plainer word or drop it".
3. Coded pre-fixes before the judge, logged.
Plus: the reviser is told the rules of the gates that already pass."""
import json
from pathlib import Path

import pytest

from pipeline.build import sticky, terms as T
from pipeline.build.gates import status
from pipeline.build.tone_prefix import prefix_page, prefix_text
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run, with_sentence
from pipeline.util import read_yaml

REPO = Path(__file__).resolve().parent.parent

ADMISSION = "Du kannst mit Abitur oder Fachabitur starten."
CAREER = "Du kannst in sozialen Einrichtungen beraten, betreuen und leiten."
DURATION = "Das Studium dauert 36, 48 oder 72 Monate."


# ---------- 3. coded pre-fixes (planted cases) ----------

@pytest.mark.parametrize("before, after, rule", [
    # a keyword label with a verb at its end becomes a question (keeps the keyword)
    ("Soziale Arbeit studieren: Hier findest Du Infos zu Kosten und Zulassung.",
     "Du willst Soziale Arbeit studieren? Hier findest Du Infos zu Kosten und Zulassung.",
     "label_colon"),
    # a noun label whose words the sentence repeats is dropped
    ("Kosten: Die Kosten liegen bei 399 € im Monat.", "Die Kosten liegen bei 399 € im Monat.",
     "label_colon"),
    ("Das kostet 399 € mtl.", "Das kostet 399 € im Monat.", "per_month"),
    ("Du zahlst 399 € mtl. für 36 Monate.", "Du zahlst 399 € im Monat für 36 Monate.", "per_month"),
    ("Du lernst im Dualen myStudium .", "Du lernst im Dualen myStudium.", "space_before_punctuation"),
    ("Du kannst wählen , wann Du lernst .", "Du kannst wählen, wann Du lernst.", "space_before_punctuation"),
])
def test_plant_each_mechanical_slip_is_fixed_in_code(before, after, rule):
    text, rules = prefix_text(before)
    assert text == after and rule in rules


def test_plant_mtl_mid_text_keeps_the_full_stop_before_a_new_sentence():
    assert prefix_text("Ab 399 € mtl. Die Gebühr gilt ab Start.")[0] == \
        "Ab 399 € im Monat. Die Gebühr gilt ab Start."


@pytest.mark.parametrize("text", [
    "Jetzt bewerben: Du startest jeden Monat.",     # never turned into "Du willst Jetzt …?"
    "Hier anmelden: Du bekommst die Broschüre.",
    "Die Vorlesung beginnt um 9 : 00 Uhr.",           # a time, not a slip
    "Das Studium hat drei Teile: Grundlagen, Praxis und Abschluss.",   # a list, not a label
    "Ein weiterer Weg: mindestens zwei Jahre Ausbildung.",            # no safe coded fix
    "Duales Studium: Du hast zwei Tage pro Woche Vorlesungen.",       # dropping loses meaning
    "Lies in Ruhe nach, was zu Dir passt.",
    "Der Abschluss ist staatlich anerkannt.",
])
def test_known_good_sentences_are_left_alone(text):
    assert prefix_text(text) == (text, [])


def test_the_page_prefix_covers_meta_and_sentences_but_not_the_title():
    page = {"title": "Testprogramm studieren: Zugang, Kosten, Dauer",
            "meta_description": "Testprogramm studieren: Hier findest Du alles zu Kosten.",
            "sections": [{"key": "cost", "sentences": [
                {"id": "s1", "text": "Das kostet 359 € mtl.", "type": "fact", "fact_ids": ["x"]}]}]}
    out, fixes = prefix_page(page)
    assert out["title"] == page["title"]                            # a title may use a colon
    assert out["meta_description"].startswith("Du willst Testprogramm studieren?")
    assert out["sections"][0]["sentences"][0]["text"] == "Das kostet 359 € im Monat."
    assert {(f["id"], f["rule"]) for f in fixes} == {("meta_description", "label_colon"),
                                                    ("s1", "per_month")}
    assert all(f["before"] and f["after"] for f in fixes)
    assert page["sections"][0]["sentences"][0]["text"] == "Das kostet 359 € mtl."   # copy


def test_the_loop_prefixes_before_the_judge_and_logs_each_fix(tmp_path):
    out = with_sentence(fx.good_writer_output(), DURATION, text="Das Studium dauert 36, 48 oder 72 Monate .")
    out["meta_description"] = "Testprogramm studieren: Hier findest Du Zugang, Kosten und Dauer."
    runner = FakeRunner(writer_outputs=[out])
    result = run(runner, tmp_path=tmp_path, max_rounds=1)
    judged = json.loads([c for c in runner.calls if c["role"] == "judge"][0]["user"])
    texts = {s["id"]: s["text"] for s in judged["sentences"]}
    assert texts["meta_description"].startswith("Du willst Testprogramm studieren?")
    assert "Monate ." not in json.dumps(texts, ensure_ascii=False)
    logged = result["report"]["prefixes"]
    assert {f["rule"] for f in logged} == {"label_colon", "space_before_punctuation"}
    assert all(f["round"] == 1 for f in logged)
    from pipeline.build.rationale import build_rationale
    r = build_rationale("testprogramm", result["report"], result["page"], fx.fact_doc(),
                        None, [], fx.build_cfg(), fx.settings())
    rows = [d for d in r["decisions"] if isinstance(d, dict) and str(d["action"]).startswith("pre-fix")]
    assert {d["action"] for d in rows} == {"pre-fix label_colon", "pre-fix space_before_punctuation"}
    assert any("Monate ." in d["reason"] for d in rows)


# ---------- 1. sticky judging ----------

def _page(*texts):
    return {"title": "T", "meta_description": "M",
            "sections": [{"key": "a", "sentences": [{"id": f"s{i + 1}", "text": t, "type": "fact",
                                                      "fact_ids": ["f"]} for i, t in enumerate(texts)]}]}


def test_a_new_finding_in_an_unchanged_sentence_is_not_counted():
    first = _page("Du lernst Kompetenzen.", "Du lernst reflexive Aufgaben.")
    mem = sticky.remember([{"rule": "jargon", "id": "s1", "evidence": "Kompetenzen", "fix": "x"}], first)
    second = _page("Du lernst, wie Du berätst.", "Du lernst reflexive Aufgaben.")
    tone, log = sticky.apply([{"rule": "plain_words", "id": "s2", "evidence": "reflexive Aufgaben",
                               "fix": "Erklär es."}], second, mem, hard_rules=("du", "no_pressure"))
    assert tone == []
    assert log["changed"] == ["s1"] and log["sticky_dropped"][0]["evidence"] == "reflexive Aufgaben"


def test_plant_an_unfixed_finding_in_an_unchanged_sentence_is_carried_even_if_the_judge_is_silent():
    first = _page("Du lernst Kompetenzen.", "Du lernst Recht.")
    mem = sticky.remember([{"rule": "jargon", "id": "s1", "evidence": "Kompetenzen", "fix": "x"}], first)
    second = _page("Du lernst Recht.", "Du lernst Kompetenzen.")       # moved, not fixed
    tone, log = sticky.apply([], second, mem, hard_rules=("du",))
    assert [(f["id"], f["evidence"]) for f in tone] == [("s2", "Kompetenzen")]
    assert log["carried"]


def test_plant_a_hard_rule_finding_counts_in_unchanged_text_too():
    first = _page("Melde Dich an.", "Sie können starten.")
    mem = sticky.remember([], first)
    tone, _ = sticky.apply([{"rule": "du", "id": "s2", "evidence": "Sie", "fix": "Du"}],
                           first, mem, hard_rules=("du", "no_pressure"))
    assert [f["rule"] for f in tone] == ["du"]


def test_a_finding_in_a_changed_sentence_counts():
    first = _page("Du lernst Recht.")
    mem = sticky.remember([], first)
    second = _page("Du lernst Synergien.")
    tone, _ = sticky.apply([{"rule": "jargon", "id": "s1", "evidence": "Synergien", "fix": "x"}],
                           second, mem, hard_rules=())
    assert len(tone) == 1


def test_the_scope_names_changed_ids_and_earlier_findings():
    first = _page("Du lernst Kompetenzen.", "Du lernst Recht.")
    mem = sticky.remember([{"rule": "jargon", "id": "s1", "evidence": "Kompetenzen", "fix": "x"}], first)
    scope = sticky.scope(_page("Du lernst, wie Du berätst.", "Du lernst Recht."), mem)
    assert scope["changed_ids"] == ["s1"]
    assert scope["earlier_findings"][0]["evidence"] == "Kompetenzen"


class MovingJudge(FakeRunner):
    """The 23:21 pattern: every judge call finds something NEW in text it saw before."""
    FINDS = [  # per judge call: (rule, evidence) found on the page if present
        [("jargon", "beraten, betreuen und leiten")],     # round 1: the career sentence
        [("plain_words", "Abitur oder Fachabitur")],      # round 2: an unchanged sentence
        [("style", "36, 48 oder 72 Monate")],             # fresh check / round 3: another one
    ]

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        if "sentences" in out:
            k = sum(c["role"] == "judge" for c in self.calls) - 1
            # a moving judge also "remembers" sentences it was not sent this time (round 2+
            # payloads hold only changed text): it still finds something new in them
            self.seen = {**getattr(self, "seen", {}),
                         **{it["id"]: it for it in json.loads(user).get("sentences", [])}}
            out["tone"] = [{"rule": rule, "id": it["id"], "evidence": ev, "fix": "Einfacher sagen."}
                           for rule, ev in self.FINDS[min(k, len(self.FINDS) - 1)]
                           for it in self.seen.values() if ev in (it.get("text") or "")]
        return out


def test_eval_a_moving_target_judge_still_converges(tmp_path):
    """Style findings are notes (2026-12-07), so a judge that keeps finding new ones in old text
    can no longer hold a page back; a partly sentence gives it one reviser round, in which
    sticky judging still drops the new finding in text nobody touched."""
    fixed = with_sentence(fx.good_writer_output(), CAREER,
                          text="Du kannst in sozialen Einrichtungen beraten und betreuen.")
    runner = MovingJudge(reviser_outputs=[fixed], verdicts=[{7: "partly"}, {}])
    result = run(runner, tmp_path=tmp_path, max_rounds=4)
    rounds = result["report"]["rounds"]
    assert all(g["status"] == "pass" for r in rounds for g in r["gates"]
               if g["name"] == "tone_voice")
    assert rounds[1]["tone_sticky"]["sticky_dropped"], "the new finding in old text is logged"
    assert result["status"] == "auto_released" and len(rounds) == 2
    # round 2's judge was told what to look at
    second = json.loads([c for c in runner.calls if c["role"] == "judge"][1]["user"])
    assert second["tone_scope"]["changed_ids"] and second["tone_scope"]["earlier_findings"] == []
    # the fresh check lists style notes as notes, not a block
    fc = result["report"]["fresh_check"]
    assert fc["agree"] and fc["notes"]


def test_plant_the_fresh_check_still_blocks_on_a_hard_rule(tmp_path):
    class FreshDu(FakeRunner):
        def __call__(self, *, system, user, schema, model):
            out = super().__call__(system=system, user=user, schema=schema, model=model)
            if json.loads(user).get("fresh_check"):
                out["tone"] = [{"rule": "du", "id": "s4", "evidence": "Du kannst", "fix": "x"},
                               {"rule": "no_pressure", "id": "s4", "evidence": "Abitur", "fix": "x"}]
            return out
    result = run(FreshDu(), tmp_path=tmp_path, max_rounds=1)
    fc = result["report"]["fresh_check"]
    assert not fc["agree"] and len(fc["findings"]) == 2


# ---------- 2. glossary of standard terms ----------

GOOD_URL = "https://www.iu.de/glossar/"
TERMS = [{"id": "ects", "term": "ECTS", "aliases": ["ECTS-Punkte", "ECTS-Punkt"],
          "definition": "Ein ECTS-Punkt steht für 25 bis 30 Stunden Arbeit.",
          "url": GOOD_URL, "quote": "für einen Leistungspunkt … von 25 – max. 30 Stunden"},
         {"id": "qr", "term": "Qualifikationsrahmen Soziale Arbeit", "aliases": [],
          "definition": "x", "url": "https://fbts.example/qr", "quote": "y"},
         {"id": "nosrc", "term": "Wahlpflichtbereich", "aliases": [], "definition": None,
          "url": None, "quote": None, "needs": "IU defines it only per programme"}]


def test_a_term_needs_an_approved_host_and_a_quote():
    usable, gaps = T.usable_terms(TERMS, fx.SOURCES_CFG)
    assert [t["id"] for t in usable] == ["ects"]
    why = {g["id"]: g["why"] for g in gaps}
    assert "not an approved host" in why["qr"] and "fbts.example" in why["qr"]
    assert "no approved source" in why["nosrc"]


def test_term_facts_can_be_cited_and_pass_the_fact_gates(tmp_path):
    usable, _ = T.usable_terms(TERMS, fx.SOURCES_CFG)
    out = with_sentence(fx.good_writer_output(), DURATION,
                        text="Ein ECTS-Punkt steht für 25 bis 30 Stunden Arbeit.",
                        fact_ids=["term:ects"])
    result = run(FakeRunner(writer_outputs=[out]), tmp_path=tmp_path, max_rounds=1, terms=usable)
    st = {g["name"]: g["status"] for g in result["report"]["rounds"][0]["gates"]}
    assert st["facts_allowed"] == "pass" and st["numbers_in_facts"] == "pass", st


def test_an_explain_word_in_a_style_fix_is_left_alone():
    usable, _ = T.usable_terms(TERMS, fx.SOURCES_CFG)
    tone = [{"rule": "style", "id": "s1", "evidence": "x y", "fix": "Statt zu erklären, streich es."}]
    assert T.rewrite_explain_fixes(tone, usable)[0] == tone


def test_plant_an_external_term_sentence_needs_its_publisher_named(tmp_path):
    ext = [dict(TERMS[0], authority="external", publisher="Kultusministerkonferenz")]
    usable, _ = T.usable_terms(ext, fx.SOURCES_CFG)
    facts, _ = T.term_facts(usable)
    assert facts["term:ects"]["authority"] == "external"
    cfg = fx.real_build_cfg()
    assert "term" in cfg["external_framing"]["fields"]
    assert "laut" in cfg["external_framing"]["require_any"]["term"]
    from pipeline.build.gates import check_external_framing
    page = {"sections": [{"key": "content", "sentences": [
        {"id": "s1", "text": "Ein ECTS-Punkt steht für 25 bis 30 Stunden Arbeit.", "type": "fact",
         "fact_ids": ["term:ects"]}]}]}
    assert status(check_external_framing(page, facts, cfg["external_framing"])) == "fail"
    page["sections"][0]["sentences"][0]["text"] = ("Laut Kultusministerkonferenz steht ein "
                                                   "ECTS-Punkt für 25 bis 30 Stunden Arbeit.")
    assert status(check_external_framing(page, facts, cfg["external_framing"])) == "pass"


def test_the_real_external_terms_name_their_publisher_in_the_definition():
    for t in T.load_terms():
        if t.get("authority") == "external":
            assert t["definition"].lower().startswith("laut "), t["id"]


def test_plant_an_explain_fix_without_a_glossary_entry_becomes_a_plainer_word_fix():
    usable, _ = T.usable_terms(TERMS, fx.SOURCES_CFG)
    tone = [{"rule": "plain_words", "id": "s27", "evidence": "Qualifikationsrahmen Soziale Arbeit",
             "fix": "Sag in einem Halbsatz, was dieser Rahmen festlegt."},
            {"rule": "plain_words", "id": "s20", "evidence": "ECTS-Punkte",
             "fix": "Erkläre beim ersten Mal kurz, was ECTS-Punkte sind."},
            {"rule": "style", "id": "s3", "evidence": "bestimmte Bachelor", "fix": "Sag konkret, welche."}]
    out, log = T.rewrite_explain_fixes(tone, usable)
    assert "einfacher" in out[0]["fix"].lower() and "weg" in out[0]["fix"].lower()
    assert "erklär" not in out[0]["fix"].lower()
    assert "term:ects" in out[1]["fix"] and "25 bis 30 Stunden" in out[1]["fix"]
    assert out[2] == tone[2]
    assert [e["id"] for e in log] == ["s27", "s20"]


def test_the_reviser_and_judge_get_the_glossary(tmp_path):
    usable, _ = T.usable_terms(TERMS, fx.SOURCES_CFG)
    first = with_sentence(fx.good_writer_output(), ADMISSION, text="Mit Abitur oder Fachabitur können Sie starten.")
    runner = FakeRunner(writer_outputs=[first])
    run(runner, tmp_path=tmp_path, max_rounds=2, terms=usable)
    rev = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][0]
    assert rev["terms"][0]["id"] == "term:ects" and rev["terms"][0]["definition"]
    jud = json.loads([c for c in runner.calls if c["role"] == "judge"][0]["user"])
    assert jud["terms"][0]["term"] == "ECTS"


def test_the_real_glossary_loads_and_lists_its_gaps():
    entries = T.load_terms()
    import yaml
    sources = read_yaml(REPO / "config/sources.yaml")
    usable, gaps = T.usable_terms(entries, sources)
    ids = {t["id"] for t in usable}
    assert {"ects", "median"} <= ids
    for t in usable:
        assert t["quote"] and t["definition"] and t["checked"], t["id"]
    assert {"qualifikationsrahmen_fach", "duales_mystudium"} <= {g["id"] for g in gaps}


def test_verify_finds_each_quote_in_its_source_text():
    entries = [dict(TERMS[0], quote="von 25 – max. 30 Stunden")]
    res = T.verify_terms(entries, lambda url: "… im Präsenz- und Selbststudium von 25 –  max. 30 Stunden angenommen")
    assert res[0]["ok"], res
    res = T.verify_terms(entries, lambda url: "nichts davon")
    assert not res[0]["ok"] and "not in the source" in res[0]["why"]


# ---------- the reviser knows the gates that pass ----------

def test_plant_the_reviser_is_told_the_rules_of_passing_gates(tmp_path):
    first = with_sentence(fx.good_writer_output(), ADMISSION, text="Mit Abitur oder Fachabitur können Sie starten.")
    runner = FakeRunner(writer_outputs=[first])
    run(runner, tmp_path=tmp_path, max_rounds=2)
    f = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][0]["failures"]
    rules = f["keep_passing_rules"]
    assert "Quelle" in rules["no_proof_on_page"]
    if "external_framing" in f["keep_passing"]:
        assert "laut" in rules["external_framing"]
