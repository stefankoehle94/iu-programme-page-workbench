"""app.keywords: continuous keyword suggestions per page, from saved public pages."""
import json

import pytest
import yaml

from app.keywords import approve_keywords, suggest_keywords
from pipeline.fetch import write_snapshot

HUB = ("<html><head><title>T</title></head><body><h1>Bachelor X-Kurs</h1>"
       "<h2>Was lernst Du im X-Kurs?</h2><h3>Karriere</h3>"
       '<script type="application/ld+json">{"@type":"FAQPage","mainEntity":['
       '{"@type":"Question","name":"Kann ich X-Kurs ohne Abitur studieren?",'
       '"acceptedAnswer":{"text":"Ja."}}]}</script></body></html>')


@pytest.fixture
def env(tmp_path):
    src = tmp_path / "sources"
    write_snapshot(src, "https://www.ok.test/b/x/", HUB, "2026-12-01T00:00:00Z", 1,
                   {"programme": "x", "role": "hub"})
    write_snapshot(src, "https://www.ok.test/b/x/fernstudium/", "<html><body><h2>Kosten</h2>"
                   "</body></html>", "2026-12-01T00:00:00Z", 1,
                   {"programme": "x", "role": "model", "model": "fernstudium"})
    write_snapshot(src, "https://www.ok.test/b/other/", "<html><body><h2>Fremd</h2></body></html>",
                   "2026-12-01T00:00:00Z", 1, {"programme": "other", "role": "hub"})
    return src, tmp_path / "suggest", tmp_path / "keywords.yaml"


def run(env, existing=()):
    src, out, _ = env
    return suggest_keywords("x", "X-Kurs", src, out, existing=list(existing))


def test_suggestions_come_from_own_pages_with_source(env):
    rows = run(env)
    kws = {r["keyword"] for r in rows}
    assert "Kann ich X-Kurs ohne Abitur studieren?" in kws
    assert "Was lernst Du im X-Kurs?" in kws
    assert "X-Kurs Fernstudium" in kws
    assert all(r["source_id"].startswith("src_") and r["kind"] for r in rows)


def test_plant_other_programme_not_used(env):
    """PLANT: headings of another programme's page must not be suggested."""
    assert "Fremd" not in {r["keyword"] for r in run(env)}


def test_existing_keywords_skipped(env):
    assert "X-Kurs Fernstudium" not in {r["keyword"] for r in run(env, ["x-kurs fernstudium"])}


def test_conversion_empty_until_tracking(env):
    assert all(r["conversion"] is None for r in run(env))


def test_new_since_last_run_flag(env):
    first = run(env)
    assert all(r["new"] for r in first)
    second = run(env)
    assert not any(r["new"] for r in second)
    src, out, _ = env
    assert len(list(out.glob("x_*.json"))) >= 1


def test_approve_writes_brief_and_logs(env, tmp_path):
    _, _, kw = env
    kw.write_text("# header comment\npages: {}\n", encoding="utf-8")
    log = tmp_path / "log.jsonl"
    approve_keywords(kw, log, "x", ["X-Kurs Fernstudium"], "good search term")
    data = yaml.safe_load(kw.read_text(encoding="utf-8"))
    assert data["pages"]["x"] == ["X-Kurs Fernstudium"]
    assert "# header comment" in kw.read_text(encoding="utf-8")
    assert json.loads(log.read_text().splitlines()[-1])["reason"] == "good search term"


@pytest.mark.parametrize("kws,reason", [([], "r"), (["a"], " ")])
def test_plant_approve_rejected(env, tmp_path, kws, reason):
    """PLANT: nothing to approve, or no reason."""
    _, _, kw = env
    kw.write_text("pages: {}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        approve_keywords(kw, tmp_path / "log.jsonl", "x", kws, reason)
    assert kw.read_text() == "pages: {}\n"


def test_plant_off_topic_heading_dropped(env):
    """PLANT: a heading without the page topic and no question ('Karriere') is noise."""
    assert "Karriere" not in {r["keyword"] for r in run(env)}


# ---- new keyword file (agreed shape, 2026-12-02) ----

def test_page_keywords_from_new_file(tmp_path):
    import json
    from app.keywords import page_keywords
    (tmp_path / "x.json").write_text(json.dumps({"programme": "x", "keywords": [
        {"keyword": "soziale arbeit studieren", "priority": "primary"},
        {"keyword": "fernstudium soziale arbeit", "priority": "secondary"}]}), encoding="utf-8")
    assert page_keywords("x", tmp_path) == ["soziale arbeit studieren", "fernstudium soziale arbeit"]


def test_page_keywords_missing_file_is_empty(tmp_path):
    """No keyword research yet -> empty list -> the keyword check is 'not run', never pass."""
    from app.keywords import page_keywords
    assert page_keywords("nothing", tmp_path) == []


def test_keyword_view_groups_by_intent_with_reason(tmp_path):
    """Step 4 shows what the pipeline picked: intent groups, volume, section, reason."""
    import json
    from app.keywords import keyword_view
    (tmp_path / "x.json").write_text(json.dumps({"programme": "x", "keywords": [
        {"keyword": "a studieren", "search_intent": "commercial", "volume": None,
         "volume_source": "none", "target": "title", "section": "head", "priority": "primary",
         "decision_id": "d_1"},
        {"keyword": "a kosten", "search_intent": "informational", "volume": 320,
         "volume_source": "dataforseo", "target": "faq", "section": "cost",
         "priority": "secondary", "decision_id": "d_2"}]}), encoding="utf-8")
    decisions = [{"id": "d_1", "subject": "a studieren", "step": "seo", "action": "pick",
                  "reason": "backed by facts", "who": "pipeline"},
                 {"id": "d_2", "subject": "a kosten", "step": "seo", "action": "pick",
                  "reason": "cost question", "who": "pipeline"}]
    view = keyword_view("x", tmp_path, decisions)
    assert list(view) == ["commercial", "informational"]
    row = view["commercial"][0]
    assert row["volume"] == "no volume data" and row["reason"] == "backed by facts"
    assert row["goes into"] == "title · head"
    assert view["informational"][0]["volume"] == "320 (dataforseo)"


def test_keyword_view_empty_when_no_research(tmp_path):
    from app.keywords import keyword_view
    assert keyword_view("none", tmp_path, []) == {}


# ---- review 2026-12-02: a user overrule must take effect ----

def _two(tmp_path):
    import json
    (tmp_path / "x.json").write_text(json.dumps({"programme": "x", "keywords": [
        {"keyword": "a studieren", "priority": "primary", "search_intent": "commercial",
         "decision_id": "d_1"},
        {"keyword": "a kosten", "priority": "secondary", "search_intent": "informational",
         "decision_id": "d_2"}]}), encoding="utf-8")


def test_user_drop_removes_keyword_from_the_checks(tmp_path):
    """PLANT: the user dropped 'a kosten' -> the keyword check must not look for it."""
    from app.keywords import page_keywords
    _two(tmp_path)
    log = [{"id": "d_2", "subject": "a kosten", "step": "seo", "action": "pick", "who": "pipeline"},
           {"id": "d_9", "subject": "a kosten", "step": "seo", "action": "drop", "who": "user",
            "overrules": "d_2"}]
    assert page_keywords("x", tmp_path, decisions=log) == ["a studieren"]


def test_user_keep_after_drop_brings_it_back(tmp_path):
    from app.keywords import page_keywords
    _two(tmp_path)
    log = [{"id": "d_8", "subject": "a kosten", "step": "seo", "action": "drop", "who": "user"},
           {"id": "d_9", "subject": "a kosten", "step": "seo", "action": "keep_as_primary",
            "who": "user"}]
    assert page_keywords("x", tmp_path, decisions=log) == ["a studieren", "a kosten"]


def test_view_shows_the_users_decision(tmp_path):
    from app.keywords import keyword_view
    _two(tmp_path)
    log = [{"id": "d_9", "subject": "a kosten", "step": "seo", "action": "drop", "who": "user",
            "reason": "not our offer"}]
    row = keyword_view("x", tmp_path, log)["informational"][0]
    assert row["overruled"] == "dropped by the user"


def test_broken_keyword_file_is_no_research_not_a_crash(tmp_path):
    from app.keywords import keyword_view, page_keywords
    (tmp_path / "x.json").write_text("{not json", encoding="utf-8")
    assert page_keywords("x", tmp_path, decisions=[]) == [] and keyword_view("x", tmp_path, []) == {}


@pytest.mark.parametrize("content", ["[1, 2]", "\"text\"", b"\xff\xfe broken"])
def test_odd_keyword_file_is_no_research(tmp_path, content):
    from app.keywords import keyword_view, page_keywords
    p = tmp_path / "x.json"
    p.write_bytes(content if isinstance(content, bytes) else content.encode())
    assert page_keywords("x", tmp_path, decisions=[]) == [] and keyword_view("x", tmp_path, []) == {}


def test_all_dropped_is_told_apart_from_no_research(tmp_path):
    """PLANT (re-review): the user dropped every keyword -> say so, not 'no research yet'."""
    from app.keywords import keyword_check
    from pipeline.checks.text import status
    _two(tmp_path)
    log = [{"id": f"d_{i}", "subject": k, "step": "seo", "action": "drop", "who": "user"}
           for i, k in enumerate(["a studieren", "a kosten"])]
    r = keyword_check("<html><body><p>a</p></body></html>", "x", tmp_path, decisions=log)
    assert status(r) == "not_run" and "dropped" in r.issues[0]
    r2 = keyword_check("<html><body><p>a</p></body></html>", "none", tmp_path, decisions=[])
    assert status(r2) == "not_run" and "no keyword map" in r2.issues[0]
