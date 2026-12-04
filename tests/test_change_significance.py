"""E9: a changed source is judged before a rebuild (the user approved "All core evals"
2026-12-04). Cosmetic (dates, times, years, tracking ids) -> no rebuild; a fact quote gone ->
rebuild; other new text -> rebuild; no earlier text -> rebuild. Logged. Written BEFORE the code."""
import json

import httpx
import yaml

from pipeline.change_significance import load_rules, significance
from pipeline.fetch import fetch_all

OLD = ("Das Studium dauert 36 Monate. Es kostet 199 € im Monat.\n"
       "Stand: 01.12.2026 © 2025 IU https://x.test/?utm_source=abc 10:15 Uhr")
FACTS = ["Es kostet 199 € im Monat."]


def test_footer_date_year_time_and_tracking_id_are_cosmetic():
    new = OLD.replace("01.12.2026", "04.12.2026").replace("2025", "2026").replace(
        "abc", "xyz").replace("10:15", "11:40")
    res = significance(OLD, new, FACTS, load_rules())
    assert res["kind"] == "cosmetic" and not res["rebuild"]


def test_planted_price_change_is_a_fact_change():
    res = significance(OLD, OLD.replace("199 €", "219 €"), FACTS, load_rules())
    assert res["kind"] == "fact_changed" and res["rebuild"]
    assert res["evidence"]["quotes_gone"] == FACTS


def test_new_paragraph_is_a_content_change():
    res = significance(OLD, OLD + "\nNeu: Auslandssemester möglich.", FACTS, load_rules())
    assert res["kind"] == "content_changed" and res["rebuild"]


def test_no_earlier_text_means_rebuild():
    assert significance(None, OLD, FACTS, load_rules())["rebuild"]


def test_pattern_removed_from_config_makes_dates_count():
    rules = {"ignore_patterns": []}               # switch-off: nothing is ignored
    new = OLD.replace("01.12.2026", "04.12.2026")
    assert significance(OLD, new, FACTS, rules)["kind"] == "content_changed"


def test_fetch_keeps_the_text_before_a_change(tmp_path):
    url = "https://www.iu.de/hochschule/faq/"
    cfg = yaml.safe_load(open("config/sources.yaml", encoding="utf-8"))
    for body in ("<p>alt</p>", "<p>neu</p>"):
        t = httpx.MockTransport(lambda r, b=body: httpx.Response(
            200, text="User-agent: *\nAllow: /\n" if r.url.path == "/robots.txt" else b))
        m = fetch_all([], [{"url": url}], cfg, tmp_path, transport=t, pause_seconds=0)
    d = tmp_path / m["iu_wide"][0]["id"]
    assert m["changed"] and "alt" in (d / "previous_text.txt").read_text(encoding="utf-8")


# ---- refresh end to end ----

def _world(tmp_path, old, new, facts):
    from tests.test_refresh import World
    w = World(tmp_path)
    d = w.root / "data" / "sources" / "src-a1"
    (d / "previous_text.txt").write_text(old, encoding="utf-8")
    (d / "text.txt").write_text(new, encoding="utf-8")
    w.facts("prog-a", [{"id": "f1", "field": "price", "source_id": "src-a1", "quote": q}
                       for q in facts])
    return w


def test_refresh_skips_a_cosmetic_change_and_logs_it(tmp_path):
    from tests.test_refresh import Runner
    w = _world(tmp_path, OLD, OLD.replace("01.12.2026", "04.12.2026"), FACTS)
    r = Runner(fetch_output="CHANGED src-a1: the page differs")
    res = w.run(r)
    assert r.create_for("prog-a") == [] and res["change_kinds"]["src-a1"]["prog-a"] == "cosmetic"
    d = [x for x in w.decisions("prog-a") if x["subject"] == "change:src-a1"]
    assert d and d[-1]["action"] == "ignore" and "cosmetic" in json.dumps(d[-1]["evidence"])


def test_refresh_rebuilds_on_a_fact_change(tmp_path):
    from tests.test_refresh import Runner
    w = _world(tmp_path, OLD, OLD.replace("199 €", "219 €"), FACTS)
    r = Runner(fetch_output="CHANGED src-a1: the page differs")
    w.run(r)
    assert r.create_for("prog-a")
    d = [x for x in w.decisions("prog-a") if x["subject"] == "change:src-a1"]
    assert d[-1]["action"] == "rebuild" and d[-1]["evidence"]["kind"] == "fact_changed"


# ---- code review 2026-12-04 ----

def test_a_moved_start_date_is_not_cosmetic():
    old = "Nächster Start: 01.10.2026. Stand: 01.12.2026"
    new = "Nächster Start: 01.04.2027. Stand: 04.12.2026"
    assert significance(old, new, [], load_rules())["kind"] == "content_changed"


def test_broken_pattern_never_crashes():
    assert significance(OLD, OLD, [], {"ignore_patterns": ["("]})["kind"] == "cosmetic"
