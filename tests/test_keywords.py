"""app.keywords: continuous keyword suggestions per page, from saved public pages."""
import json

import pytest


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


def test_plant_a_page_without_programme_gives_not_run_never_a_crash(tmp_path):
    """Rules & knowledge 2026-12-07: a saved pattern/source without meta.programme crashed
    every tab (safe_slug('')). It must give 'not run' with a reason, never pass."""
    from app.keywords import keyword_check
    for slug in ("", None, "../x"):
        r = keyword_check("<html><body><p>a</p></body></html>", slug, tmp_path)
        assert r.status == "not_run"
        assert "programme" in " ".join(r.issues)
