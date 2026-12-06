"""Reset rule 7 (Control, 2026-12-03, first real soziale-arbeit run): a fixable check never
reaches the user unfixed. A "partly" verdict comes with the judge's fix, so it gets reviser
rounds like a fail; only what is still partly after the rounds reaches the user. And a fact's
own data_as_of and publisher count as backed in a sentence that cites it."""
import json

from pipeline.build.gates import check_numbers
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run, with_sentence


def reviser_payloads(runner):
    return [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"]


def test_plant_partly_in_round_one_gets_a_reviser_round_with_the_judge_fix(tmp_path):
    # the reviser words the price sentence again (the judge's fix); only that sentence is judged
    reworded = with_sentence(fx.good_writer_output(), "Regulär kostet das Fernstudium 359 € im Monat.",
                             text="Regulär kostet das Fernstudium 359 € monatlich.")
    runner = FakeRunner(reviser_outputs=[reworded], verdicts=[{3: "partly"}, {}])   # s3 = price
    result = run(runner, tmp_path=tmp_path, max_rounds=3)
    rounds = result["report"]["rounds"]
    assert len(rounds) == 2 and runner.count("reviser") == 1
    sent = reviser_payloads(runner)[0]["failures"]["sentences"]
    assert [v["id"] for v in sent] == ["s3"] and sent[0]["verdict"] == "partly" and sent[0]["reason"]
    assert result["status"] == "auto_released"


def test_partly_that_stays_is_released_after_trying_never_blocks(tmp_path):
    runner = FakeRunner(verdicts=[{3: "partly"}])               # partly in every round
    result = run(runner, tmp_path=tmp_path, max_rounds=3)
    assert runner.count("reviser") >= 1                           # it was tried
    assert result["status"] == "auto_released"


def test_no_partly_means_no_extra_round(tmp_path):
    runner = FakeRunner()
    run(runner, tmp_path=tmp_path, max_rounds=3)
    assert runner.count("reviser") == 0


def test_a_dropped_table_value_is_not_a_sentence_to_revise(tmp_path):
    """partly on a code-copied value drops the value (logged); the reviser can't change it."""
    runner = FakeRunner(verdicts=[{"table:f_price_dual": "partly"}])
    run(runner, tmp_path=tmp_path, max_rounds=3)
    assert runner.count("reviser") == 0


# ---------- data_as_of / publisher count as backed ----------

def _page_with(text, fid="f_ext"):
    page = fx.good_page()
    page["sections"][0]["sentences"].append(
        {"id": "s99", "text": text, "type": "fact", "fact_ids": [fid]})
    return page


EXT = {"f_ext": {"id": "f_ext", "field": "career_pay", "quote": "Median 3.900 Euro",
                 "authority": "external", "status": "approved",
                 "source": {"publisher": "Bundesagentur für Arbeit", "data_as_of": "2025"}}}


def test_stand_year_from_data_as_of_is_a_known_number():
    facts = {**fx.facts_by_id(), **EXT}
    r = check_numbers(_page_with("Laut Bundesagentur für Arbeit (Stand 2025) liegt der Median bei 3.900 Euro."), facts)
    assert r.passed, r.issues


def test_plant_wrong_stand_year_still_fails():
    facts = {**fx.facts_by_id(), **EXT}
    r = check_numbers(_page_with("Laut Bundesagentur für Arbeit (Stand 2022) liegt der Median bei 3.900 Euro."), facts)
    assert not r.passed and "2022" in r.issues[0]


def test_judge_sees_publisher_and_data_as_of_with_the_quote(tmp_path):
    doc = fx.fact_doc()
    f = next(x for x in doc["facts"] if x["id"] == "f_career")
    f["source"] = {"publisher": "Bundesagentur für Arbeit", "data_as_of": "2025"}
    runner = FakeRunner()
    run(runner, doc=doc, tmp_path=tmp_path)
    judge = json.loads(next(c for c in runner.calls if c["role"] == "judge")["user"])
    cited = [c for s in judge["sentences"] for c in s.get("cited_facts") or [] if c["id"] == "f_career"]
    assert cited and cited[0]["publisher"] == "Bundesagentur für Arbeit" and cited[0]["data_as_of"] == "2025"
