"""Auto-release vs exception (Stefan 2026-12-02, via Control): the pipeline decides on its own
with logged reasoning; the user is asked only on an exception.
auto_released = all gates pass, no unsupported claim, total >= target_score, no top-fact gap.
exception     = anything else: a gate still failing after max_rounds, score short, no usable
                facts, or a top fact (config/settings.yaml `top_facts`) is a gap.
"""
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import BAD_NUMBER, FakeRunner, run


def test_passing_page_is_auto_released_with_a_logged_reason(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path, top_facts=["price", "degree"])
    assert result["status"] == "auto_released"
    d = result["report"]["decision"]
    assert d["status"] == "auto_released" and d["reason"]


def test_failing_gates_after_max_rounds_is_an_exception(tmp_path):
    result = run(FakeRunner(writer_outputs=[BAD_NUMBER], reviser_outputs=[BAD_NUMBER]),
                 tmp_path=tmp_path, max_rounds=2)
    assert result["status"] == "exception"
    assert "numbers_in_facts" in result["report"]["decision"]["reason"]


def test_a_top_fact_gap_makes_an_otherwise_passing_page_an_exception(tmp_path):
    # fact_doc() has no usable nc fact (needs_review) -> gap
    result = run(FakeRunner(), tmp_path=tmp_path, top_facts=["price", "nc"])
    assert result["status"] == "exception"
    assert "nc" in result["report"]["decision"]["reason"]
    assert result["report"]["decision"]["top_fact_gaps"] == ["nc"]


def test_top_fact_gap_does_not_trigger_extra_rewrite_rounds(tmp_path):
    runner = FakeRunner()
    run(runner, tmp_path=tmp_path, top_facts=["nc"])
    assert runner.count("reviser") == 0      # a missing fact can't be fixed by rewriting


def test_missing_top_facts_key_is_an_exception_because_the_check_did_not_run(tmp_path):
    # Changed 2026-12-02 ("no check passes without its input"): was auto_released + a note.
    settings = fx.settings()
    settings.pop("top_facts", None)
    from pipeline.build.loop import build_page
    result = build_page(fx.PROGRAMME, fx.fact_doc(), FakeRunner(), settings=settings,
                        build_cfg=fx.build_cfg(), models=fx.MODELS,
                        source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG,
                        keyword_map=fx.keyword_map_primary())
    assert result["status"] == "exception"
    decision = result["report"]["decision"]
    assert decision["reason"].startswith("not run:") and "top_facts" in decision["reason"]
    assert "top_facts" in decision["not_run"]


def test_no_usable_facts_is_an_exception(tmp_path):
    doc = fx.fact_doc()
    doc["facts"] = [f for f in doc["facts"] if f["status"] not in fx.ALLOWED]
    result = run(FakeRunner(), doc=doc, tmp_path=tmp_path)
    assert result["status"] == "exception" and result["report"]["decision"]["reason"]


def test_score_below_target_is_an_exception(tmp_path):
    result = run(FakeRunner(), tmp_path=tmp_path, target_score=101)
    assert result["status"] == "exception"


def test_a_top_fact_outside_every_section_still_counts_as_a_gap(tmp_path):
    cfg = fx.build_cfg()
    for s in cfg["sections"]:
        s["fields"] = [f for f in s["fields"] if f != "nc"]       # nc in no section any more
    from pipeline.build.loop import build_page
    result = build_page(fx.PROGRAMME, fx.fact_doc(), FakeRunner(),
                        settings=fx.settings(top_facts=["nc"]), build_cfg=cfg, models=fx.MODELS,
                        source_urls=fx.make_sources(tmp_path), sources_cfg=fx.SOURCES_CFG)
    assert result["status"] == "exception" and result["report"]["decision"]["top_fact_gaps"] == ["nc"]
