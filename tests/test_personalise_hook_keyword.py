"""Task V2: the writer gets, per interest, the searcher's keywords (keyword map topic -> interest
via ad_keyword_interest). A hook stuffed with the keyword fails no_keyword_stuffing in that
interest's views only. Fakes only."""
from pipeline.build.gates import status
from pipeline.build.loop import _hook_interests
from pipeline.build.render import render
from pipeline.personalise.place import interest_keywords
from pipeline.personalise.view_checks import run_view_gates
from pipeline.personalise.spec import load_spec
from tests.planted_errors.build import fixtures as fx
from tests.test_personalise_view_checks import with_variants

TABLE = load_spec()["ad_keyword_interest"]
KMAP = {"keywords": [
    {"keyword": "studium kosten", "topic": "cost", "volume": 100},
    {"keyword": "studium preis", "topic": "cost", "volume": 900},
    {"keyword": "studium finanzieren", "topic": "cost"},
    {"keyword": "studium", "topic": "basics", "volume": 5000},
    {"keyword": "studieren ohne abitur", "topic": "admission", "volume": 10}]}


def test_interest_keywords_picks_top_by_volume_per_interest():
    got = interest_keywords(KMAP, TABLE)
    assert got["cost"] == ["studium preis", "studium kosten"]       # top 2 by volume
    assert got["no_abitur"] == ["studieren ohne abitur"] and "default" not in got


def test_interest_keywords_without_map_is_empty():
    assert interest_keywords(None, TABLE) == {} and interest_keywords({"keywords": []}, TABLE) == {}


def test_writer_rows_carry_the_keywords():
    facts = [{"id": "f1", "field": "price", "model": None, "quote": "q", "value": "259"}]
    rows = {r["interest"]: r for r in _hook_interests(facts, KMAP)["interests"]}
    assert rows["cost"]["keywords"] == ["studium preis", "studium kosten"]
    plain = {r["interest"]: r for r in _hook_interests(facts)["interests"]}
    assert "keywords" not in plain["cost"]


def test_planted_stuffed_alternative_hook_fails_stuffing_only_in_its_views(tmp_path):
    facts, urls = fx.facts_by_id(), fx.make_sources(tmp_path)
    page = with_variants(fx.good_page(), arms=False)
    page["variants"]["slots"]["hero_hook"]["alternatives"]["cost"]["text"] = \
        "Studium kosten klären: Studium kosten, Studium kosten, Studium kosten."
    kmap = fx.keyword_map_primary([fx.keyword_entry("Studium kosten", "head", must_appear=False)])

    def gate(p):
        html = render(p, facts, urls, build_cfg=fx.legacy_build_cfg())
        return {g.name: g for g in run_view_gates(
            p, html, facts, fx.ALLOWED, urls, fx.SOURCES_CFG, **fx.gate_cfg(), judge=fx.judge_ok(p),
            glossary=fx.CLEAN_GLOSSARY, keyword_map=kmap)}["no_keyword_stuffing"]
    bad = gate(page)
    assert status(bad) == "fail" and all("cost" in v for v in bad.input["failing_views"])
    page["variants"]["slots"]["hero_hook"]["alternatives"]["cost"]["text"] = "Studium kosten klären."
    assert status(gate(page)) == "pass"
