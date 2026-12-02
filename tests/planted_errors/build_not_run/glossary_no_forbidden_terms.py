# PLANTS: a glossary with no forbidden terms (only preferred / empty), run through run_gates.
# Must fail (status "not_run", never "pass") tone_voice (its plain-words rule has no list).
from pipeline.build.gates import run_gates
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx

CHECK = "tone_voice"


def result(tmp_path):
    page, facts, urls = fx.good_page(), fx.facts_by_id(), fx.make_sources(tmp_path)
    gates = run_gates(page, render(page, facts, urls), facts, fx.ALLOWED, urls, fx.SOURCES_CFG,
                      judge=fx.judge_ok(page), glossary={"preferred": [{"term": "x"}], "forbidden": []})
    return next(g for g in gates if g.name == "tone_voice")
