"""Phase 4 agents (pipeline/build/agents.py) and build loop (pipeline/build/loop.py).

No real model calls: a FakeRunner returns canned answers. It tells the agents apart by the
model name given in `models` (fx.MODELS: writer / judge / reviser), and answers the judge for
the sentences of the last writer/reviser output (ids s1..sN in page order).
Assumptions: models is {"writer": ..., "judge": ..., "reviser": ...}; the reviser uses
WRITER_SCHEMA; score() gets cfg = {**build_cfg, **settings}.
"""
import copy
import json
import re

import jsonschema
import pytest

from pipeline.build.agents import JUDGE_SCHEMA, WRITER_SCHEMA, judge, revise, write
from pipeline.build.loop import build_page, score
from pipeline.build.inputs import page_gaps, usable_facts
from pipeline.checks.text import check_seo, load_rules
from tests.planted_errors.build import fixtures as fx

M = fx.MODELS


# ---------- fake runner ----------

class FakeRunner:
    """Canned answers. writer_outputs / reviser_outputs are consumed in order (last one repeats)."""

    off_topic: set = set()                  # interests whose alternative hook the judge calls off topic

    def __init__(self, writer_outputs=None, reviser_outputs=None, verdicts=None, coverage="yes"):
        self.writer_outputs = writer_outputs or [fx.good_writer_output()]
        self.reviser_outputs = reviser_outputs or [fx.good_writer_output()]
        self.verdicts = verdicts or []      # per judge call: {sentence index (1-based): verdict}
        self.coverage = coverage
        self.calls = []                     # dicts: role, model, system, user, schema
        self.last_output = None

    def __call__(self, *, system, user, schema, model):
        role = {M["writer"]: "writer", M["judge"]: "judge", M["reviser"]: "reviser"}[model]
        self.calls.append({"role": role, "model": model, "system": system, "user": user, "schema": schema})
        if role == "judge":
            n = sum(c["role"] == "judge" for c in self.calls) - 1
            over = self.verdicts[min(n, len(self.verdicts) - 1)] if self.verdicts else {}
            sents = [{"id": k, "verdict": "framing_ok", "reason": "ok"}
                     for k in ("title", "meta_description")]
            sents += [{"id": i["id"], "verdict": "framing_ok", "reason": "ok",
                       **({"topic": "off_topic" if i["id"][5:] in self.off_topic else "on_topic"}
                          if i.get("interest_topic") else {})}
                      for i in json.loads(user).get("sentences", [])
                      if str(i.get("id")).startswith("hook:")]      # one per hook (A3)
            # verdicts for the page the judge is GIVEN (the payload), like a real judge: the
            # fresh check (2026-12-03) may judge an earlier, kept round, not the last output
            items = json.loads(user).get("sentences", [])
            for item in items:
                sid = item["id"]
                if sid.startswith("s") and sid[1:].isdigit():
                    default = "supported" if item.get("type") == "fact" else "framing_ok"
                    sents.append({"id": sid, "verdict": over.get(int(sid[1:]), default),
                                  "reason": "ok"})
            # values the code copied into the fact box / tables: supported unless overridden by id
            for item in items:
                if item["id"].startswith(("box:", "table:", "chip:", "proof:", "role:", "card:",
                                          "lead:", "contact:")):
                    sents.append({"id": item["id"], "verdict": over.get(item["id"], "supported"),
                                  "reason": "ok"})
            return {"tone": [], "sentences": sents,
                    "coverage": [{"section": k, "answer": self.coverage, "reason": "ok"}
                                 for k in fx.QUESTION_SECTIONS]}
        pool = self.writer_outputs if role == "writer" else self.reviser_outputs
        k = sum(c["role"] == role for c in self.calls) - 1
        self.last_output = copy.deepcopy(pool[min(k, len(pool) - 1)])
        return copy.deepcopy(self.last_output)

    def count(self, role):
        return sum(c["role"] == role for c in self.calls)


_DEFAULT_MAP = object()


def run(runner, doc=None, tmp_path=None, keyword_map=_DEFAULT_MAP, accepted=None,
        accept_inputs=None, **settings):
    """Known-good inputs by default, including a keyword map (no check passes without its input).
    accepted / accept_inputs: the user's accepted checks and the inputs fingerprint."""
    src = fx.make_sources(tmp_path)
    on_round = settings.pop("on_round", None)
    on_step = settings.pop("on_step", None)
    terms = settings.pop("terms", None)
    research = settings.pop("research", None)
    conflicts_log = settings.pop("conflicts_log", None)
    return build_page(fx.PROGRAMME, doc or fx.fact_doc(), runner, on_round=on_round,
                      on_step=on_step, terms=terms, research=research,
                      conflicts_log=conflicts_log,
                      settings=fx.settings(**settings), build_cfg=fx.build_cfg(), models=M,
                      source_urls=src, sources_cfg=fx.SOURCES_CFG,
                      keyword_map=fx.keyword_map_primary() if keyword_map is _DEFAULT_MAP else keyword_map,
                      accepted=accepted, accept_inputs=accept_inputs)


def failed(round_):
    out = set()
    for g in round_["gates"]:
        if fx.counts(g):
            out.add(g["name"] if isinstance(g, dict) else g.name)
    return out


def with_sentence(out, sentence_text, **changes):
    """Copy of a writer output where the sentence with this exact text is changed."""
    out = copy.deepcopy(out)
    hit = [s for sec in out["sections"] for s in sec["sentences"] if s["text"] == sentence_text]
    assert hit, sentence_text
    hit[0].update(changes)
    return out


PRICE = "Regulär kostet das Fernstudium 359 € im Monat."
INVENTED = "Regulär kostet das Studium 299 € im Monat."
BAD_NUMBER = with_sentence(fx.good_writer_output(), PRICE, text=INVENTED)


# ---------- agents ----------

def test_schemas_are_valid_json_schemas():
    jsonschema.Draft202012Validator.check_schema(WRITER_SCHEMA)
    jsonschema.Draft202012Validator.check_schema(JUDGE_SCHEMA)


def test_good_examples_fit_the_schemas():
    jsonschema.validate(fx.good_writer_output(), WRITER_SCHEMA)
    jsonschema.validate(fx.judge_ok(fx.good_page()), JUDGE_SCHEMA)


def test_schemas_reject_obviously_wrong_answers():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"title": "x"}, WRITER_SCHEMA)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"sentences": [{"id": "s1", "verdict": "great", "reason": "x"}], "coverage": []},
                            JUDGE_SCHEMA)


def one_shot(answer):
    calls = []

    def runner(*, system, user, schema, model):
        calls.append({"system": system, "user": user, "schema": schema, "model": model})
        return answer
    runner.calls = calls
    return runner


AGENTS = [("write", write, WRITER_SCHEMA, fx.good_writer_output()),
          ("revise", revise, WRITER_SCHEMA, fx.good_writer_output()),
          ("judge", judge, JUDGE_SCHEMA, fx.judge_ok(fx.good_page()))]
PAYLOAD = {"facts": [{"id": "f_price_fern", "value": "359 €"}], "marker": "payload-marker-xyz"}


@pytest.mark.parametrize("name, fn, schema, good", AGENTS, ids=[a[0] for a in AGENTS])
def test_agent_returns_the_runner_answer_and_passes_model_schema_and_payload(name, fn, schema, good):
    runner = one_shot(good)
    assert fn(runner, "some-model", PAYLOAD) == good
    call = runner.calls[0]
    assert call["model"] == "some-model" and call["schema"] == schema
    assert isinstance(call["system"], str) and call["system"].strip()
    assert "payload-marker-xyz" in call["user"] and "f_price_fern" in call["user"]


@pytest.mark.parametrize("name, fn, schema, good", AGENTS, ids=[a[0] for a in AGENTS])
def test_agent_none_answer_raises_value_error(name, fn, schema, good):
    with pytest.raises(ValueError):
        fn(one_shot(None), "m", PAYLOAD)


@pytest.mark.parametrize("name, fn, schema, good", AGENTS, ids=[a[0] for a in AGENTS])
def test_agent_schema_invalid_answer_raises_value_error(name, fn, schema, good):
    with pytest.raises(ValueError):
        fn(one_shot({"unexpected": True}), "m", PAYLOAD)


# ---------- score ----------

@pytest.fixture
def scoring(tmp_path):
    page = fx.good_page()
    html = __import__("pipeline.build.render", fromlist=["render"]).render(
        page, fx.facts_by_id(), fx.make_sources(tmp_path))
    cfg = {**fx.build_cfg(), **fx.settings()}

    def do(judge_out=None, html_=None, glossary=None):
        return score(judge_out or fx.judge_ok(page), page, html_ or html, load_rules(),
                     glossary or fx.CLEAN_GLOSSARY, cfg, keyword_map=fx.keyword_map_primary())
    do.page, do.html = page, html
    return do


def test_score_has_quality_seo_total_and_the_weighted_sum(scoring):
    s = scoring()
    assert {"quality", "seo", "total"} <= set(s)
    assert 0 <= s["quality"] <= 100 and 0 <= s["seo"] <= 100
    assert s["total"] == pytest.approx(0.7 * s["quality"] + 0.3 * s["seo"], abs=0.15)


def test_score_seo_is_the_existing_seo_score(scoring):
    assert scoring()["seo"] == check_seo(scoring.html, load_rules()).score == 100.0


def test_score_known_good_clears_the_real_target(scoring):
    assert scoring()["total"] >= fx.settings()["target_score"]


def test_partly_counts_half_of_the_40_percent_support_share(scoring):
    page = scoring.page
    partly = {s["id"]: "partly" for s in fx.fact_sentences(page)}
    diff = scoring()["quality"] - scoring(fx.judge_ok(page, partly))["quality"]
    assert diff == pytest.approx(20.0, abs=0.15)


def test_unsupported_counts_zero_of_the_support_share(scoring):
    page = scoring.page
    bad = {s["id"]: "unsupported" for s in fx.fact_sentences(page)}
    diff = scoring()["quality"] - scoring(fx.judge_ok(page, bad))["quality"]
    assert diff == pytest.approx(40.0, abs=0.15)


def test_coverage_is_30_percent_and_partly_counts_half(scoring):
    page = scoring.page
    no = scoring()["quality"] - scoring(fx.judge_ok(page, coverage="no"))["quality"]
    partly = scoring()["quality"] - scoring(fx.judge_ok(page, coverage="partly"))["quality"]
    assert no == pytest.approx(30.0, abs=0.15)
    assert partly == pytest.approx(15.0, abs=0.15)


def test_missing_coverage_answer_counts_as_no(scoring):
    page = scoring.page
    j = fx.judge_ok(page)
    j["coverage"] = []
    assert scoring()["quality"] - scoring(j)["quality"] == pytest.approx(30.0, abs=0.15)


def test_forbidden_glossary_term_costs_the_10_percent_glossary_share(scoring):
    glossary = {"preferred": [], "forbidden": [{"term": "Fernstudium", "use_instead": "Studium"}]}
    diff = scoring()["quality"] - scoring(glossary=glossary)["quality"]
    assert diff == pytest.approx(10.0, abs=0.15)


def test_score_seo_drops_when_the_title_is_missing(scoring):
    tampered = scoring.html.replace("<title>", "<x-title>").replace("</title>", "</x-title>")
    # check_seo drops to 80; since 2026-12-02 the keyword item is mixed in (1 part in 6)
    assert check_seo(tampered, load_rules()).score == 80.0
    assert scoring(html_=tampered)["seo"] < scoring()["seo"]


# ---------- build_page: pass and fail ----------

def test_pass_in_round_one_is_auto_released_and_the_reviser_is_not_called(tmp_path):
    runner = FakeRunner()
    result = run(runner, tmp_path=tmp_path)
    assert result["status"] == "auto_released"
    assert len(result["report"]["rounds"]) == 1
    # judge: the round's judge plus the fresh check before release (the user 2026-12-03)
    assert (runner.count("writer"), runner.count("judge"), runner.count("reviser")) == (1, 2, 0)
    assert failed(result["report"]["rounds"][0]) == set()


def test_result_shape_and_page_built_by_code(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path)
    page, cfg = result["page"], fx.build_cfg()
    assert set(result) >= {"status", "page", "html", "report"}
    assert page["programme"] == "testprogramm"
    assert page["h1"] == "Testprogramm studieren"     # the primary keyword, exact (2026-12-02)
    assert page["cta"] == cfg["cta"]
    ids = [s["id"] for sec in page["sections"] for s in sec["sentences"]]
    assert ids == [f"s{i}" for i in range(1, len(ids) + 1)]
    # a question section shows its template heading or its plain heading (report["headings"]);
    # every other section keeps its config heading
    shown = {r["section"]: r["heading"] for r in result["report"]["headings"]}
    headings = {s["key"]: shown.get(s["key"], s["heading"]) for s in cfg["sections"]}
    assert all(sec["heading"] == headings[sec["key"]] for sec in page["sections"])
    rnd = result["report"]["rounds"][0]
    assert {"gates", "score", "judge"} <= set(rnd) and {"quality", "seo", "total"} <= set(rnd["score"])


def test_price_table_is_built_by_code_from_fact_values(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path)   # the writer output has no table
    cost = next(s for s in result["page"]["sections"] if s["key"] == "cost")
    rows = {r["fact_id"]: r for r in cost["table"]}
    facts = fx.facts_by_id()
    assert {"f_price_fern", "f_price_dual"} <= set(rows)
    for fid in ("f_price_fern", "f_price_dual"):
        assert rows[fid]["value"] == facts[fid]["value"] and rows[fid]["model"] == facts[fid]["model"]
    assert 'data-fact-ids="f_price_dual"' in result["html"]


def test_writer_sees_usable_facts_only_and_runs_on_the_writer_model(tmp_path):
    runner = FakeRunner()
    run(runner, tmp_path=tmp_path)
    w = next(c for c in runner.calls if c["role"] == "writer")
    assert "f_price_fern" in w["user"]
    for hidden in ("f_nc", "f_conflict", "f_rejected"):
        assert hidden not in w["user"]
    assert next(c for c in runner.calls if c["role"] == "judge")["model"] == M["judge"]


def test_fail_then_reviser_fixes_in_two_rounds_and_gets_the_failure_report(tmp_path):
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[fx.good_writer_output()])
    result = run(runner, tmp_path=tmp_path)
    rounds = result["report"]["rounds"]
    assert result["status"] == "auto_released" and len(rounds) == 2
    # round 1: the judge is not asked while a hard gate fails in code (no_unsupported: not run)
    assert failed(rounds[0]) == {"numbers_in_facts", "no_unsupported", "claims_cited",
                                 "tone_voice"} and failed(rounds[1]) == set()
    assert runner.count("writer") == 1 and runner.count("reviser") == 1
    r = next(c for c in runner.calls if c["role"] == "reviser")
    assert "numbers_in_facts" in r["user"] and "299" in r["user"]
    assert "299" not in result["html"]


def test_always_failing_ends_as_exception_after_max_rounds_from_settings(tmp_path):
    """Hard cap from settings; an unchanged failing page also stops after 2 rounds without
    progress (the user 2026-12-03), whichever comes first."""
    for max_rounds, want in ((2, 2), (4, 3)):
        runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER])
        result = run(runner, tmp_path=tmp_path, max_rounds=max_rounds)
        assert result["status"] == "exception"
        assert len(result["report"]["rounds"]) == want
        assert (runner.count("writer"), runner.count("reviser")) == (1, want - 1)
        assert result["report"]["reason"] and result["report"]["stopped"]


def test_a_score_below_target_keeps_the_page_out_of_review(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path, target_score=101)
    assert result["status"] == "exception"
    assert failed(result["report"]["rounds"][0]) == set()      # all gates green, only the score is short


def test_unsupported_verdict_never_passes_even_with_target_zero(tmp_path):
    runner = FakeRunner(verdicts=[{4: "unsupported"}])   # s4 = the price sentence
    result = run(runner, tmp_path=tmp_path, target_score=0)
    assert result["status"] == "exception"
    assert all("no_unsupported" in failed(r) for r in result["report"]["rounds"])


def test_partly_does_not_block_a_pass(tmp_path):
    result = run(FakeRunner(verdicts=[{4: "partly"}]), tmp_path=tmp_path, target_score=0)
    assert result["status"] == "auto_released"


def test_best_page_is_kept_a_patch_that_breaks_a_hard_gate_goes_back(tmp_path):
    ADM = "Du kannst mit Abitur oder Fachabitur starten."
    two_fails = with_sentence(BAD_NUMBER, ADM, fact_ids=[])           # numbers_in_facts + claims_cited
    r2 = BAD_NUMBER                                                    # one failed gate
    r3 = with_sentence(BAD_NUMBER, INVENTED, fact_ids=[])              # claims_cited again, in cost
    runner = FakeRunner(writer_outputs=[two_fails], reviser_outputs=[r2, r3])
    result = run(runner, tmp_path=tmp_path, max_rounds=3)
    counts = [len(r["failed"]) for r in result["report"]["rounds"]]
    assert counts == [2, 1, 2]
    assert result["status"] == "exception"
    # round 3 broke claims_cited: reverted, the page is round 2's (its sentences cite facts)
    texts = {s["text"]: s for sec in result["page"]["sections"] for s in sec["sentences"]}
    assert texts[INVENTED]["fact_ids"] == ["f_price_fern"]
    assert result["report"]["rounds"][2]["guard"]["keep"] is False


def test_reviser_citing_an_id_the_writer_never_got_fails_facts_allowed(tmp_path):
    cheat = with_sentence(fx.good_writer_output(), PRICE,
                          text="Das Studium hat keinen NC.", fact_ids=["f_nc"])
    runner = FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[cheat])
    result = run(runner, tmp_path=tmp_path, max_rounds=2)
    assert "facts_allowed" in failed(result["report"]["rounds"][1])
    assert result["status"] == "exception"


def test_reviser_citing_an_unknown_id_fails_facts_allowed(tmp_path):
    cheat = with_sentence(fx.good_writer_output(), PRICE, fact_ids=["f_made_up"])
    result = run(FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[cheat]), tmp_path=tmp_path, max_rounds=2)
    assert "facts_allowed" in failed(result["report"]["rounds"][1])


def test_blocked_host_fact_in_the_writer_output_fails_the_page(tmp_path):
    out = with_sentence(fx.good_writer_output(), "Der Abschluss ist staatlich anerkannt.",
                        text="Der Studiengang ist akkreditiert.", fact_ids=["f_blocked"])
    result = run(FakeRunner(writer_outputs=[out], reviser_outputs=[out]), tmp_path=tmp_path, max_rounds=2)
    assert result["status"] == "exception"
    assert "facts_allowed" in failed(result["report"]["rounds"][0])


# ---------- build_page: no facts, gaps ----------

def test_no_usable_facts_means_no_model_call_and_an_exception(tmp_path):
    doc = fx.fact_doc()
    doc["facts"] = [f for f in doc["facts"] if f["status"] not in fx.ALLOWED]
    runner = FakeRunner()
    result = run(runner, doc=doc, tmp_path=tmp_path)
    assert runner.calls == []
    assert result["status"] == "exception"
    assert result["report"]["reason"]
    assert not result["report"].get("rounds")
    assert result["report"]["gaps"]


def test_empty_fact_file_is_handled_the_same(tmp_path):
    runner = FakeRunner()
    result = run(runner, doc={"programme": "testprogramm", "facts": []}, tmp_path=tmp_path)
    assert runner.calls == [] and result["status"] == "exception"


def test_gaps_are_in_the_report_but_not_on_the_page(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path)
    cfg = fx.build_cfg()               # the config the run used (fixture: no content section)
    expected = page_gaps(usable_facts(fx.fact_doc(), fx.ALLOWED), cfg["sections"],
                         fx.PROGRAMME["degree"])
    got = result["report"]["gaps"]
    assert {(g["section"], g["field"]) for g in got} == {(g["section"], g["field"]) for g in expected}
    assert ("cost", "funding") in {(g["section"], g["field"]) for g in got}
    html = result["html"].lower()
    for g in got:
        # whole word only: a short field key like "nc" also sits inside ordinary words
        assert not re.search(rf"(?<![\w-]){re.escape(g['field'].lower())}(?![\w-])", html), g["field"]
        assert g["reason"].lower() not in html


def test_build_page_does_not_change_the_fact_doc_or_configs(tmp_path):
    doc, bcfg, settings = fx.fact_doc(), fx.build_cfg(), fx.settings()
    before = copy.deepcopy((doc, bcfg, settings))
    build_page(fx.PROGRAMME, doc, FakeRunner(), settings=settings, build_cfg=bcfg, models=M,
               source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG)
    assert (doc, bcfg, settings) == before


def test_report_is_json_serialisable_after_default_conversion(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path)
    json.dumps(result["report"], default=lambda o: o.__dict__)


def test_a_fact_sentence_the_judge_skips_counts_as_unsupported(tmp_path):
    class SkippingJudge(FakeRunner):
        def __call__(self, **kw):
            out = super().__call__(**kw)
            if kw["model"] == M["judge"]:
                out["sentences"] = [v for v in out["sentences"] if v["id"] != "s3"]
            return out
    result = run(SkippingJudge(), tmp_path=tmp_path, target_score=0, max_rounds=1)
    assert result["status"] == "exception"
    assert "no_unsupported" in failed(result["report"]["rounds"][0])


# ---------- review fixes (2026-12-02): holes an unbacked claim could slip through ----------

def _judge_dropping(ids=(), override=None):
    class J(FakeRunner):
        def __call__(self, **kw):
            out = super().__call__(**kw)
            if kw["model"] == M["judge"]:
                out["sentences"] = [v for v in out["sentences"] if v["id"] not in ids]
                for v in out["sentences"]:
                    if override and v["id"] in override:
                        v["verdict"] = override[v["id"]]
            return out
    return J()


def test_a_framing_sentence_the_judge_skips_fails_claims_cited(tmp_path):
    # s3 = "Hier siehst Du die Kosten." (framing)
    result = run(_judge_dropping(ids=("s2",)), tmp_path=tmp_path, target_score=0, max_rounds=1)
    assert "claims_cited" in failed(result["report"]["rounds"][0])


@pytest.mark.parametrize("p0,p1,p2", [
    ("s3", "framing_ok", "no_unsupported"),
    ("s2", "supported", "claims_cited"),
    ("meta_description", "framing_has_claim", "claims_cited"),
], ids=['test_a_fact_sentence_judged_framing_ok_counts_as_unsupported', 'test_a_framing_sentence_judged_supported_counts_as_hidden_claim', 'test_a_claim_in_the_meta_description_fails_claims_cited'])
def test_a_fact_sentence_judged_framing_ok_counts_as_unsupported(tmp_path, p0, p1, p2):
    result = run(_judge_dropping(override={p0: p1}), tmp_path=tmp_path,
                 target_score=0, max_rounds=1)
    assert p2 in failed(result["report"]["rounds"][0])


def test_title_and_meta_go_to_the_judge(tmp_path):
    runner = FakeRunner()
    run(runner, tmp_path=tmp_path)
    j = json.loads(next(c for c in runner.calls if c["role"] == "judge")["user"])
    ids = {s["id"] for s in j["sentences"]}
    assert {"title", "meta_description"} <= ids


def test_an_invented_number_in_the_meta_description_fails_numbers(tmp_path):
    out = {**fx.good_writer_output(), "meta_description": "Studiere ab 99 € im Monat. Du entscheidest."}
    result = run(FakeRunner(writer_outputs=[out], reviser_outputs=[out]), tmp_path=tmp_path,
                 target_score=0, max_rounds=1)
    assert "numbers_in_facts" in failed(result["report"]["rounds"][0])


def test_a_number_from_a_fact_cited_on_the_page_is_fine_in_the_title(tmp_path):
    out = {**fx.good_writer_output(), "title": "Testprogramm studieren ab 359 € im Monat"}
    result = run(FakeRunner(writer_outputs=[out]), tmp_path=tmp_path, target_score=0, max_rounds=1)
    assert "numbers_in_facts" not in failed(result["report"]["rounds"][0])


def test_coverage_of_an_empty_section_is_no_whatever_the_judge_says(tmp_path):
    out = copy.deepcopy(fx.good_writer_output())
    for sec in out["sections"]:
        if sec["key"] == "career":
            sec["sentences"] = []
    # compare the coverage part: dropping a sentence also changes the prose readability
    # (scored on our sentences since 2026-12-02), so the quality total moves for two reasons
    full = run(FakeRunner(), tmp_path=tmp_path)["report"]["rounds"][0]["score"]["parts"]["coverage"]
    empty = run(FakeRunner(writer_outputs=[out]), tmp_path=tmp_path)["report"]["rounds"][0]["score"]["parts"]["coverage"]
    assert full - empty == pytest.approx(1 / 5, abs=0.01)


def test_the_subline_carries_the_degree_from_a_usable_degree_fact(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path)
    assert result["page"]["h1"] == "Testprogramm studieren"
    assert result["page"]["h1_subline"] == "Bachelor · B.A."
    assert result["page"]["h1_fact_ids"] == ["f_deg"]
    assert '<div class="h1-subline" data-fact-ids="f_deg"' in result["html"]


def test_h1_without_a_usable_degree_fact_has_no_degree(tmp_path):
    doc = fx.fact_doc()
    for f in doc["facts"]:
        if f["id"] == "f_deg":
            f["status"] = "needs_review"
    out = with_sentence(fx.good_writer_output(), "Du schließt das Studium mit dem Abschluss B.A. ab.",
                        text="Hier lernst Du das Wichtigste.", type="framing", fact_ids=[])
    result = run(FakeRunner(writer_outputs=[out]), doc=doc, tmp_path=tmp_path)
    assert result["page"]["h1"] == "Testprogramm studieren" and not result["page"].get("h1_fact_ids")


# ---------- quote is the evidence (page-reviewer, first real run 2026-12-02) ----------
# The fact's value is the extractor's summary and can say more than the quote. The writer and
# the judge get the quote as evidence; the value never reaches them.

def _payload(runner, role):
    return json.loads(next(c for c in runner.calls if c["role"] == role)["user"])


def _cited_facts(obj):
    """Every fact dict anywhere in a payload."""
    if isinstance(obj, dict):
        found = [obj] if "quote" in obj else []
        return found + [f for v in obj.values() for f in _cited_facts(v)]
    if isinstance(obj, list):
        return [f for v in obj for f in _cited_facts(v)]
    return []


@pytest.mark.parametrize("p0", [
    "judge",
    "writer",
], ids=['test_judge_sees_the_quote_and_never_the_value', 'test_writer_sees_the_quote_and_never_the_value'])
def test_judge_sees_the_quote_and_never_the_value(tmp_path, p0):
    runner = FakeRunner()
    run(runner, tmp_path=tmp_path)
    facts = _cited_facts(_payload(runner, p0))
    assert facts and all("value" not in f and f["quote"] for f in facts)


def test_reviser_sees_the_quote_and_never_the_value(tmp_path):
    runner = FakeRunner(writer_outputs=[BAD_NUMBER])
    run(runner, tmp_path=tmp_path)
    facts = _cited_facts(_payload(runner, "reviser")["facts"])
    assert facts and all("value" not in f and f["quote"] for f in facts)


# ---------- values copied by code are judged too (code-reviewer, 2026-12-02) ----------
# The fact box and the tables show a fact's VALUE (the extractor's summary). The judge checks
# each one against its quote; a value it doesn't fully support is dropped and logged.

def test_box_and_table_values_go_to_the_judge_with_their_quote(tmp_path):
    runner = FakeRunner()
    run(runner, tmp_path=tmp_path)
    items = {i["id"]: i for i in _payload(runner, "judge")["sentences"]}
    assert "table:f_price_dual" in items and items["table:f_price_dual"]["text"].endswith("699 €")
    assert items["table:f_price_dual"]["cited_facts"][0]["quote"].startswith("Im Dualen Studium")
    assert items["table:f_price_dual"]["type"] == "fact"


def test_a_value_the_judge_does_not_support_is_dropped_and_logged(tmp_path):
    runner = FakeRunner(verdicts=[{"table:f_price_dual": "partly"}])
    result = run(runner, tmp_path=tmp_path)
    cost = next(s for s in result["page"]["sections"] if s["key"] == "cost")
    assert "f_price_dual" not in {r["fact_id"] for r in cost["table"]}
    assert "699 €" not in result["html"]
    dropped = result["report"]["rounds"][0]["dropped_values"]
    assert [d["fact_id"] for d in dropped] == ["f_price_dual"] and dropped[0]["verdict"] == "partly"
    assert result["status"] == "auto_released"      # the rest of the page can still pass


def test_a_value_the_judge_skips_is_dropped(tmp_path):
    class Skipper(FakeRunner):
        def __call__(self, **kw):
            out = super().__call__(**kw)
            if kw["model"] == M["judge"]:
                out["sentences"] = [v for v in out["sentences"] if v["id"] != "table:f_price_dual"]
            return out
    result = run(Skipper(), tmp_path=tmp_path)
    assert "699 €" not in result["html"]


def test_the_subline_uses_the_short_degree_in_brackets_from_a_long_degree_value(tmp_path):
    doc = fx.fact_doc()
    for f in doc["facts"]:
        if f["id"] == "f_deg":
            f["value"] = "Bachelor of Arts (B.A.) Testprogramm"
            f["quote"] = "Du schließt mit dem Bachelor of Arts (B.A.) Testprogramm ab."
    result = run(FakeRunner(), doc=doc, tmp_path=tmp_path)
    assert result["page"]["h1_subline"] == "Bachelor · B.A."


# ---------- a rejected value leaves every copy of the interactive block (Part A final review) ----------

def _page_with_variant_blocks():
    calc = {"kind": "calculator", "rows": [{"label": "Fernstudium", "price": 399, "fact_ids": ["p1"]},
                                           {"label": "Dual", "price": 0, "fact_ids": ["p2"]}]}
    return {"fact_box": [], "sections": [{"key": "intro", "table": []}],
            "hero": {"chips": [{"label": "Preis", "value": "399 €", "fact_ids": ["p1"]}], "proof": []},
            "interactive": copy.deepcopy(calc),
            "variants": {"slots": {"slot_tool": {
                "alternatives": {"default": {"kind": "calculator", "block": copy.deepcopy(calc)},
                                 "cost": {"kind": "calculator", "block": copy.deepcopy(calc)}},
                "arm_blocks": {"calculator": copy.deepcopy(calc), "finder": {"kind": "finder", "questions": []}}}}}}


def test_plant_rejected_price_leaves_the_page_and_every_variants_block():
    from pipeline.build.loop import _drop_unsupported_values
    page = _page_with_variant_blocks()
    judge_out = {"sentences": [{"id": "chip:p1", "verdict": "unsupported", "reason": "x"}]}
    out, dropped, _ = _drop_unsupported_values(page, judge_out)
    ids = lambda b: [r["fact_ids"][0] for r in b["rows"]]
    slot = out["variants"]["slots"]["slot_tool"]
    assert dropped and ids(out["interactive"]) == ["p2"]
    assert all(ids(a["block"]) == ["p2"] for a in slot["alternatives"].values())
    assert ids(slot["arm_blocks"]["calculator"]) == ["p2"]
    from pipeline.personalise.resolve import resolve
    assert ids(resolve(out, "cost", "exploring")["interactive"]) == ["p2"]
