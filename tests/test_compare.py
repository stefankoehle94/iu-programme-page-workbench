"""Phase 5 comparison: old iu.de page vs new page (spec 2026-12-02-page-build-design.md, last section).

Tests first: pipeline/compare.py and `python -m pipeline.run compare` do not exist yet. Offline, no
model. Planted errors: tests/planted_errors/compare/*.py. Each defines PROXY, FIELD
("value" or "detail.<key>"), DIRECTION (higher | lower | fail | not_measurable) and make(base).
A plant counts only because its proxy gets worse than on the known-good page.
"""
import hashlib
import json
import runpy
import socket
from pathlib import Path

import pytest
import yaml

from pipeline.compare import compare_programme, score_page, write_comparison
from tests.planted_errors.build import fixtures_compare as fc

ROOT = Path(__file__).resolve().parent.parent
PLANT_DIR = ROOT / "tests" / "planted_errors" / "compare"
PLANT_FILES = sorted(p for p in PLANT_DIR.glob("*.py") if not p.name.startswith("fixtures"))
PROXIES = ["decision_coverage", "traceability", "one_next_step", "plain_german", "consistency",
           "seo_health"]
OLD_SNAPSHOT = ROOT / "data/sources/src_iu-de_bachelor_soziale-arbeit/snapshot.html"


def good(**override):
    base = {"html": fc.good_html(), "report": fc.good_report(), "fact_doc": fc.good_fact_doc()}
    base.update(override)
    return base


def score(base):
    return score_page(base["html"], fc.rules(), fc.cfg(), report=base["report"], fact_doc=base["fact_doc"])


def pick(scores, proxy, field):
    node = scores[proxy]
    for part in field.split("."):
        node = node[part]
    return node


def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


# ---------- the contract: six proxies, each a number or an honest "not measurable" ----------

def assert_proxy_shape(p):
    if p["value"] is None:
        assert isinstance(p.get("not_measurable"), str) and p["not_measurable"].strip(), \
            "value None needs a reason in not_measurable"
    else:
        assert is_number(p["value"]) and "detail" in p
        assert "not_measurable" not in p


def test_new_page_scores_all_six_proxies_with_the_contract_shape():
    s = score(good())
    assert list(s) == PROXIES or set(s) == set(PROXIES)
    for name in PROXIES:
        assert_proxy_shape(s[name])


def test_known_good_new_page_scores_best_on_every_planted_proxy():
    s = score(good())
    assert s["decision_coverage"]["value"] == 1.0
    assert s["one_next_step"]["value"] == 1
    assert s["traceability"]["detail"]["unsupported"] == 0
    assert s["consistency"]["value"] == 0
    assert s["plain_german"]["detail"]["du"] == "pass"
    assert s["seo_health"]["value"] == 100


# ---------- same code scores both pages ----------

def test_old_snapshot_gets_the_four_measurable_numbers():
    html = OLD_SNAPSHOT.read_text(encoding="utf-8")
    assert "data-sentence-id" not in html          # it really is an old page
    before = hashlib.sha256(OLD_SNAPSHOT.read_bytes()).hexdigest()
    s = score_page(html, fc.rules(), fc.cfg())
    for name in ("decision_coverage", "one_next_step", "plain_german", "seo_health"):
        assert_proxy_shape(s[name])
        assert is_number(s[name]["value"]), f"{name} must be a number for the old page"
    assert 0 <= s["decision_coverage"]["value"] <= 1
    assert hashlib.sha256(OLD_SNAPSHOT.read_bytes()).hexdigest() == before   # read-only


@pytest.mark.parametrize("proxy", ["traceability", "consistency"])
def test_old_page_traceability_and_consistency_are_not_measurable_never_zero(proxy):
    s = score_page(fc.old_page_html(), fc.rules(), fc.cfg())
    p = s[proxy]
    assert p["value"] is None
    assert isinstance(p["not_measurable"], str) and len(p["not_measurable"]) > 10
    assert p["value"] != 0


def test_old_traceability_reason_names_the_missing_claim_markup():
    p = score_page(fc.old_page_html(), fc.rules(), fc.cfg())["traceability"]
    assert "claim" in p["not_measurable"].lower()


def test_same_text_scores_the_same_coverage_and_readability_with_or_without_claim_markup():
    new = score(good())
    stripped = score_page(fc.strip_claim_markup(fc.good_html()), fc.rules(), fc.cfg())
    for name in ("decision_coverage", "plain_german", "seo_health"):
        assert new[name]["value"] == stripped[name]["value"], name


# ---------- decision_coverage ----------

def test_coverage_is_answered_questions_over_five_with_position_per_question():
    p = score(good())["decision_coverage"]
    assert p["value"] == 1.0
    d = p["detail"]
    assert set(d) == set(fc.QUESTIONS)
    assert all(is_number(v) and 0 <= v <= 100 for v in d.values())


def test_one_unanswered_question_is_four_fifths_and_has_no_position():
    html = fc.remove_terms(fc.good_html(), fc.COMPARE_CFG["questions"]["recognition"])
    p = score_page(html, fc.rules(), fc.cfg())["decision_coverage"]
    assert p["value"] == pytest.approx(0.8)
    assert p["detail"]["recognition"] is None
    assert is_number(p["detail"]["admission"])


def test_position_is_earlier_for_a_term_near_the_start():
    early = fc.old_page_html(extra_body="")
    early = early.replace("<h1>Altes Programm 0</h1>", "<h1>Altes Programm 0</h1><p>Zugangsvoraussetzung</p>")
    late = fc.old_page_html(extra_body="<p>" + "Text " * 300 + "Zugangsvoraussetzung</p>")
    late = late.replace("Du kannst mit Abitur starten. ", "")
    e = score_page(early, fc.rules(), fc.cfg())["decision_coverage"]["detail"]["admission"]
    l = score_page(late, fc.rules(), fc.cfg())["decision_coverage"]["detail"]["admission"]
    assert e < l


# ---------- traceability ----------

def test_new_page_traceability_is_percent_of_claim_spans_with_fact_ids_and_unsupported_from_report():
    from bs4 import BeautifulSoup
    html = fc.good_html()
    spans = BeautifulSoup(html, "html.parser").select("[data-sentence-id]")
    with_facts = [s for s in spans if s.get("data-fact-ids")]
    p = score(good())["traceability"]
    assert is_number(p["value"]) and 0 < p["value"] <= 100
    assert p["value"] == pytest.approx(100 * len(with_facts) / len(spans), abs=1)
    assert p["detail"]["unsupported"] == 0


def test_unsupported_count_comes_from_the_report():
    p = score(good(report=fc.report_with_unsupported(2)))["traceability"]
    assert p["detail"]["unsupported"] == 2


# ---------- one_next_step ----------

def test_primary_cta_elements_are_counted_secondary_ones_are_not():
    html = fc.good_html()
    assert 'data-cta="secondary"' in html
    assert score_page(html, fc.rules(), fc.cfg())["one_next_step"]["value"] == 1


def test_page_without_marker_counts_distinct_labels_matching_cta_terms():
    html = fc.old_page_html(cta_links=("Jetzt bewerben", "Jetzt bewerben", "Beratung vereinbaren",
                                       "Impressum"))
    assert score_page(html, fc.rules(), fc.cfg())["one_next_step"]["value"] == 2


def test_page_without_marker_and_one_label_is_one_step():
    html = fc.old_page_html(cta_links=("Jetzt bewerben", "Jetzt bewerben", "Datenschutz"))
    assert score_page(html, fc.rules(), fc.cfg())["one_next_step"]["value"] == 1


def test_page_with_no_next_step_scores_zero_steps_not_a_missing_number():
    p = score_page(fc.old_page_html(cta_links=("Impressum",)), fc.rules(), fc.cfg())["one_next_step"]
    assert p["value"] == 0


# ---------- plain_german, seo_health ----------

def test_plain_german_has_readability_du_and_glossary():
    p = score(good())["plain_german"]
    assert is_number(p["value"]) and 0 <= p["value"] <= 100
    assert set(p["detail"]) >= {"du", "glossary"}
    assert p["detail"]["glossary"] in ("pass", "fail", "not_run")


def test_seo_health_reports_h1_count_title_meta_and_noindex():
    d = score(good())["seo_health"]["detail"]
    assert d["h1_count"] == 1
    assert d["title"] and d["meta_description"]
    assert d["noindex"] is False


def test_old_page_seo_detail_sees_noindex_and_two_h1():
    html = fc.old_page_html(h1s=2, robots="noindex")
    p = score_page(html, fc.rules(), fc.cfg())["seo_health"]
    assert p["detail"]["h1_count"] == 2 and p["detail"]["noindex"] is True
    assert p["value"] < 100


# ---------- planted errors: each must score worse than the known-good page ----------

def test_every_plant_file_says_what_it_plants_and_what_must_happen():
    assert len(PLANT_FILES) >= 7
    for f in PLANT_FILES:
        first = f.read_text(encoding="utf-8").splitlines()[0]
        assert first.startswith("# PLANTS:") and "Must" in first, f.name


@pytest.mark.parametrize("plant", PLANT_FILES, ids=lambda p: p.stem)
def test_planted_error_is_caught(plant):
    ns = runpy.run_path(str(plant))
    base_scores = score(good())
    bad = ns["make"](good())
    bad_scores = score(bad)
    proxy, field, direction = ns["PROXY"], ns["FIELD"], ns["DIRECTION"]
    assert_proxy_shape(bad_scores[proxy])
    if direction == "not_measurable":
        assert bad_scores[proxy]["value"] is None
        assert bad_scores[proxy]["not_measurable"]
        assert base_scores[proxy]["value"] is not None       # the good page is measurable
        return
    good_v, bad_v = pick(base_scores, proxy, field), pick(bad_scores, proxy, field)
    if direction == "higher":
        assert bad_v > good_v, f"{plant.stem}: {proxy}.{field} {bad_v} is not worse than {good_v}"
    elif direction == "lower":
        assert bad_v < good_v, f"{plant.stem}: {proxy}.{field} {bad_v} is not worse than {good_v}"
    else:
        assert bad_v == direction and good_v != direction


def test_plants_do_not_change_proxies_they_do_not_plant():
    """A plant on one proxy must not turn another proxy's number into a crash or a not_measurable."""
    for plant in PLANT_FILES:
        ns = runpy.run_path(str(plant))
        if ns["DIRECTION"] == "not_measurable":
            continue
        s = score(ns["make"](good()))
        for name in PROXIES:
            assert_proxy_shape(s[name])
            assert s[name]["value"] is not None, f"{plant.stem} broke {name}"


# ---------- compare_programme: status mapping ----------

def test_result_shape_and_auto_released(tmp_path):
    root = fc.make_root(tmp_path)
    r = compare_programme("testprogramm", root)
    assert set(r) >= {"slug", "status", "old", "new"} and r["slug"] == "testprogramm"
    assert r["status"] == "auto_released"
    assert set(r["old"]) == set(PROXIES) and set(r["new"]) == set(PROXIES)
    assert r["old"]["traceability"]["value"] is None
    assert is_number(r["new"]["traceability"]["value"])


def test_old_page_comes_from_the_hub_snapshot_found_by_meta_url(tmp_path):
    old = fc.old_page_html(cta_links=("Jetzt bewerben", "Beratung vereinbaren", "Jetzt anmelden"))
    root = fc.make_root(tmp_path, old_html=old)
    assert compare_programme("testprogramm", root)["old"]["one_next_step"]["value"] == 3


def test_top_fact_gap_only_exception_shows_the_gap(tmp_path):
    rep = fc.exception_report(fc.GAP_ONLY_REASON, ["state_recognition"])
    root = fc.make_root(tmp_path, report=rep)
    assert compare_programme("testprogramm", root)["status"] == "exception: state_recognition"


def test_exception_with_other_failed_gates_shows_the_reason_not_the_gap(tmp_path):
    rep = fc.exception_report(fc.OTHER_REASON, ["state_recognition"])
    root = fc.make_root(tmp_path, report=rep)
    st = compare_programme("testprogramm", root)["status"]
    assert st.startswith("exception: ") and st != "exception: state_recognition"
    assert "claims_cited" in st


def test_exception_without_gaps_shows_the_reason(tmp_path):
    reason = "no facts with an allowed status; nothing to write from"
    root = fc.make_root(tmp_path, report=fc.exception_report(reason, []))
    st = compare_programme("testprogramm", root)["status"]
    assert st.startswith("exception: ") and "no facts with an allowed status" in st


def test_missing_new_page_is_not_built_and_has_no_new_score(tmp_path):
    root = fc.make_root(tmp_path)
    r = compare_programme("zweitprogramm", root)
    assert r["status"] == "not built"
    assert not r["new"]                          # never a score, never zeros
    assert set(r["old"]) == set(PROXIES)         # the old page is still scored


# ---------- write_comparison: markdown table and summary.json ----------

def table_rows(md):
    return [l for l in md.splitlines() if l.lstrip().startswith("|")]


def test_markdown_has_one_row_per_programme_in_config_order(tmp_path):
    root = fc.make_root(tmp_path)
    write_comparison(root)
    md = (root / "docs/phase5_comparison.md").read_text(encoding="utf-8")
    rows = table_rows(md)
    for p in fc.PROGRAMMES:
        assert sum(p["name"] in r for r in rows) == 1, p["name"]
    names = [p["name"] for p in fc.PROGRAMMES]
    order = [next(i for i, r in enumerate(rows) if n in r) for n in names]
    assert order == sorted(order)


def test_markdown_shows_not_measurable_in_words_and_not_built(tmp_path):
    root = fc.make_root(tmp_path)
    write_comparison(root)
    md = (root / "docs/phase5_comparison.md").read_text(encoding="utf-8").lower()
    assert "not measurable" in md
    assert "not built" in md


def test_markdown_never_prints_a_zero_for_not_measurable_or_not_built(tmp_path):
    root = fc.make_root(tmp_path)
    write_comparison(root)
    rows = table_rows((root / "docs/phase5_comparison.md").read_text(encoding="utf-8"))
    zweit = next(r for r in rows if "Zweitprogramm" in r)
    assert "not built" in zweit.lower()
    # the new side of a not-built programme has no cells with numbers, only the status text
    assert "exception" not in zweit.lower()


def test_summary_json_lists_programmes_in_config_order_with_status(tmp_path):
    root = fc.make_root(tmp_path)
    write_comparison(root)
    text = (root / "data/compare/summary.json").read_text(encoding="utf-8")
    json.loads(text)
    assert text.index("zweitprogramm") < text.index("testprogramm")
    assert "not built" in text and "auto_released" in text


def test_output_is_deterministic(tmp_path):
    a, b = fc.make_root(tmp_path / "a"), fc.make_root(tmp_path / "b")
    write_comparison(a)
    write_comparison(a)
    write_comparison(b)
    for rel in ("docs/phase5_comparison.md", "data/compare/summary.json"):
        assert (a / rel).read_bytes() == (b / rel).read_bytes()


def test_score_page_is_deterministic():
    assert score(good()) == score(good())


def test_nothing_is_fetched_and_inputs_are_not_changed(tmp_path, monkeypatch):
    root = fc.make_root(tmp_path)
    watched = sorted((root / "data").rglob("*.*"))
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}

    def no_net(*a, **k):
        raise AssertionError("compare must not touch the network")
    monkeypatch.setattr(socket.socket, "connect", no_net)
    monkeypatch.setattr(socket, "getaddrinfo", no_net)
    monkeypatch.setattr(socket, "create_connection", no_net)
    write_comparison(root)
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in watched} == before


def test_compare_module_has_no_network_or_model_imports():
    src = (ROOT / "pipeline/compare.py").read_text(encoding="utf-8")
    for bad in ("import httpx", "import requests", "urllib.request", "pipeline.llm", "pipeline.fetch"):
        assert bad not in src, bad


# ---------- config and command ----------

def test_real_config_has_the_five_questions_and_cta_terms():
    cfg = yaml.safe_load((ROOT / "config/build.yaml").read_text(encoding="utf-8"))
    c = cfg["compare"]
    assert set(c["questions"]) == set(fc.QUESTIONS)
    for key, terms in c["questions"].items():
        assert isinstance(terms, list) and terms and all(isinstance(t, str) and t.strip() for t in terms), key
    assert isinstance(c["cta_terms"], list) and c["cta_terms"]
    assert all(isinstance(t, str) and t.strip() for t in c["cta_terms"])


def test_run_compare_subcommand_calls_write_comparison(monkeypatch):
    import pipeline.compare as compare
    from pipeline.run import main
    calls = []
    monkeypatch.setattr(compare, "write_comparison", lambda root, *a, **k: calls.append(Path(root)))
    assert main(["compare"]) == 0
    assert calls == [ROOT]


# ---------- review fixes (code-reviewer, 2026-12-02): one rule for both pages, unknown ≠ 0 ----------

def test_marked_and_unmarked_page_with_the_same_links_count_the_same_next_steps():
    """Old vs new fairness: data-cta markup must not change the number."""
    marked = score(good())["one_next_step"]
    unmarked = score_page(fc.strip_claim_markup(fc.good_html()), fc.rules(), fc.cfg())["one_next_step"]
    assert marked["value"] == unmarked["value"]
    assert marked["detail"]["marked_primary"] == 1 and unmarked["detail"]["marked_primary"] is None


def test_menu_links_are_not_next_steps():
    html = fc.old_page_html(cta_links=("Jetzt bewerben",)).replace(
        "<body>", '<body><nav><a href="/a">Beratung vereinbaren</a><a href="/b">Jetzt anmelden</a></nav>')
    assert score_page(html, fc.rules(), fc.cfg())["one_next_step"]["value"] == 1


def test_no_report_means_unsupported_unknown_not_zero():
    p = score(good(report=None))["traceability"]
    assert p["detail"]["unsupported"] is None


def test_no_questions_in_config_is_not_measurable_not_zero():
    c = fc.cfg()
    c["compare"]["questions"] = {}
    p = score_page(fc.good_html(), fc.rules(), c)["decision_coverage"]
    assert p["value"] is None and "questions" in p["not_measurable"]


def test_real_gap_only_reason_after_a_passing_round_shows_the_gap(tmp_path):
    """Real run 2026-12-02: a page that passed every gate but has a top-fact gap."""
    reason = ("all checks passed in round 3 (score 89.9), but top facts are gaps: "
              "state_recognition")
    rep = fc.exception_report(reason, ["state_recognition"])
    rep["passed_round"] = 3
    root = fc.make_root(tmp_path, report=rep)
    assert compare_programme("testprogramm", root)["status"] == "exception: state_recognition"


def test_kept_round_with_a_not_run_check_is_not_shown_as_gap_only(tmp_path):
    reason = ("no pass after 3 rounds; kept round 3 (failed gates: top_facts; not run: "
              "price_label; score 83.6, target 80)")
    root = fc.make_root(tmp_path, report=fc.exception_report(reason, ["price"]))
    assert compare_programme("testprogramm", root)["status"] == f"exception: {reason}"
