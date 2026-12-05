"""Source checks in the Workbench (Control 2026-12-04/05, the user: "I dont want to approve
much, build in a list of evals that approve it" and "track the checks somewhere so they can be
reviewed and maybe edited"): a 'Source checks' tab in Rules & knowledge (the editable eval list,
validated and logged; the host results with one Overrule each) and the stop card's new-sources
list (approved / not used, one Overrule per evaluated host). The overrule is Facts' entry point
pipeline.source_evals.overrule (who = user)."""
import json
from pathlib import Path

import pytest
import yaml

from app import rules as rulesdb
from app import source_checks as sc
from pipeline import source_evals as se
from tests.test_sixth_programme import SLUG, _run, root  # noqa: F401

REPO = Path(__file__).resolve().parents[1]


def _hosts(root, **hosts):
    """The results file plus the pipeline's decision per host (an overrule points at it)."""
    from pipeline.decisions import append_decision
    for h, e in hosts.items():
        d = append_decision(root / "data/decisions", se.LOG_SLUG, step="research", subject=f"source:{h}",
                            action="approve" if e["status"] == "approved" else "reject",
                            reason="source evals", evidence={})
        e["decision_id"] = d["id"]
    p = root / sc.HOSTS_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"hosts": hosts}), encoding="utf-8")
    return p


def _ok(host):
    return {"host": host, "status": "approved", "failed": [], "publisher": "KMK",
            "decision_id": "d1", "evals": [{"eval": "publisher", "passed": True, "snippet": "KMK"}]}


def _bad(host, failed=("kind", "trust_chain"), **kw):
    return {"host": host, "status": "rejected", "failed": list(failed), "publisher": None,
            "decision_id": "d2", "evals": [{"eval": f, "passed": False, "snippet": "x"} for f in failed], **kw}


# ---------- the rows ----------

def test_approved_and_not_used_rows_in_plain_words(tmp_path):
    _hosts(tmp_path, **{"www.kmk.org": _ok("www.kmk.org"), "shop.example": _bad("shop.example")})
    rows = {r["host"]: r for r in sc.rows(tmp_path)}
    assert rows["www.kmk.org"]["text"] == "www.kmk.org approved (evals passed)"
    assert rows["shop.example"]["text"] == "shop.example not used: failed kind, trust chain"
    assert rows["www.kmk.org"]["overrule"] == {"approve": False, "label": "Overrule: don't use it"}
    assert rows["shop.example"]["overrule"] == {"approve": True, "label": "Overrule: use it"}


def test_overruled_rows_say_it_was_the_user(tmp_path):
    _hosts(tmp_path, **{
        "a.example": {**_bad("a.example"), "overruled": {"approve": True, "reason": "r", "at": "t"}},
        "b.example": {**_ok("b.example"), "overruled": {"approve": False, "reason": "r", "at": "t"}}})
    rows = {r["host"]: r for r in sc.rows(tmp_path)}
    assert rows["a.example"]["text"] == "a.example used: you overruled the evals"
    assert rows["b.example"]["text"] == "b.example not used: you overruled the evals"
    assert rows["a.example"]["overrule"]["approve"] is False      # the call can be undone
    assert rows["b.example"]["overrule"]["approve"] is True


def test_forum_has_no_use_it_overrule(tmp_path):
    """PLANT: a question-only host (a forum) never proves a fact: no 'use it' link."""
    _hosts(tmp_path, **{"forum.example": _bad("forum.example", question_only=True)})
    row = sc.rows(tmp_path)[0]
    assert row["overrule"] is None and "forum" in row["text"]


def test_no_results_file_no_rows(tmp_path):
    assert sc.rows(tmp_path) == []


# ---------- the stop card ----------

def test_stop_card_list_uses_eval_results_and_keeps_pending_hosts(tmp_path):
    _hosts(tmp_path, **{"www.kmk.org": _ok("www.kmk.org"), "shop.example": _bad("shop.example")})
    apps = [{"host": "www.kmk.org", "term": "Akkreditierung"}, {"host": "shop.example", "term": "ECTS"},
            {"host": "new.example", "term": "Modul"}]
    out = {r["host"]: r for r in sc.stop_rows(apps, sc.rows(tmp_path))}
    assert out["www.kmk.org"]["text"] == "www.kmk.org approved (evals passed)"
    assert out["shop.example"]["text"] == "shop.example not used: failed kind, trust chain"
    assert out["new.example"]["text"] == ("new.example: not used yet, waiting for the source checks. "
                                          "It could explain “Modul”.")
    assert out["new.example"]["overrule"] is None                 # nothing evaluated to overrule


def test_card_html_shows_the_rows_text_escaped():
    from app import exception_view
    html = exception_view._term_research_html({"approvals": [
        {"host": "x.example", "text": "x.example not used: failed <kind>"}]})
    assert "x.example not used: failed &lt;kind&gt;" in html and "waiting for" not in html


# ---------- the overrule ----------

def test_overrule_writes_a_user_decision_and_flips_the_row(tmp_path):
    _hosts(tmp_path, **{"shop.example": _bad("shop.example")})
    sc.overrule(tmp_path, "shop.example", approve=True)
    assert sc.rows(tmp_path)[0]["text"] == "shop.example used: you overruled the evals"
    log = [json.loads(x) for x in (tmp_path / "data/decisions/_sources.jsonl").read_text().splitlines()]
    assert log[-1]["who"] == "user" and log[-1]["action"] == "approve"
    assert log[-1]["overrules"] == log[0]["id"]


def test_overrule_never_touches_the_code_folder(tmp_path):
    _hosts(tmp_path, **{"shop.example": _bad("shop.example")})
    before = se.APPROVALS_PATH.read_text() if se.APPROVALS_PATH.exists() else None
    sc.overrule(tmp_path, "shop.example", approve=True)
    assert (se.APPROVALS_PATH.read_text() if se.APPROVALS_PATH.exists() else None) == before


# ---------- the editable eval list ----------

def _cfg_text():
    return (REPO / "config/source_evals.yaml").read_text(encoding="utf-8")


def test_eval_list_is_an_editable_rule_file():
    assert rulesdb.EDITABLE["source_evals"] == "config/source_evals.yaml"


def test_edit_is_saved_and_logged(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/source_evals.yaml").write_text(_cfg_text(), encoding="utf-8")
    data = yaml.safe_load(_cfg_text())
    data["evals"] = [e for e in data["evals"] if e["id"] != "trust_chain"]
    new = yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    rec = rulesdb.save_rule_file(tmp_path, "source_evals", new, "", tmp_path / "log.jsonl")
    assert "trust_chain" in rec["diff"]
    assert yaml.safe_load((tmp_path / "config/source_evals.yaml").read_text())["evals"] == data["evals"]
    assert json.loads((tmp_path / "log.jsonl").read_text())["key"] == "source_evals"


@pytest.mark.parametrize("change, why", [
    (lambda d: d["evals"].append({"id": "vibes"}), "unknown evals"),
    (lambda d: d.update(evals=[]), "at least one eval"),
    (lambda d: d["publisher"].update(address="(unclosed"), "address"),
    (lambda d: d["publisher"]["legal_forms"].append("e\\.(V"), "legal_forms"),
    (lambda d: d.pop("approval"), "approval"),
    (lambda d: d["evals"].append({"description": "no id"}), "needs an id"),
    (lambda d: d["evals"].append(dict(d["evals"][0])), "listed twice"),
    (lambda d: d["kind"]["reject"].update(blog=""), "non-empty"),
    (lambda d: d["approval"].update(tier=True), "tier"),
    (lambda d: d["impressum"]["link_words"].append("Impr(essum"), "impressum"),
])
def test_plant_a_broken_edit_is_refused_and_nothing_written(tmp_path, change, why):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/source_evals.yaml").write_text(_cfg_text(), encoding="utf-8")
    data = yaml.safe_load(_cfg_text())
    change(data)
    with pytest.raises(ValueError, match=why):
        rulesdb.save_rule_file(tmp_path, "source_evals", yaml.safe_dump(data, allow_unicode=True),
                               "", tmp_path / "log.jsonl")
    assert (tmp_path / "config/source_evals.yaml").read_text() == _cfg_text()
    assert not (tmp_path / "log.jsonl").exists()


def test_real_config_is_valid():
    rulesdb._validate("source_evals", _cfg_text())


# ---------- the tab renders both parts ----------

def test_source_checks_tab_renders_list_and_hosts(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    import shutil
    shutil.copytree(REPO / "config", tmp_path / "config")
    shutil.copytree(REPO / "docs", tmp_path / "docs",
                    ignore=shutil.ignore_patterns("mockups", "screenshots", "*.png"))
    for d in ("sources", "facts", "keywords", "runs", "pages", "decisions"):
        (tmp_path / "data" / d).mkdir(parents=True, exist_ok=True)
    _hosts(tmp_path, **{"www.kmk.org": _ok("www.kmk.org"), "shop.example": _bad("shop.example")})
    monkeypatch.setenv("WORKBENCH_ROOT", str(tmp_path))
    at = AppTest.from_file(str(REPO / "app/main.py"), default_timeout=120)
    at.query_params["screen"] = "rules"
    at.run()
    assert not at.exception, at.exception
    assert "Source checks" in [t.label for t in at.tabs]
    text = " ".join(str(e.value) for e in at.get("html")) + " ".join(m.value for m in at.markdown)
    assert "publisher" in text and "trust chain" in text.lower()                 # the eval list
    assert "www.kmk.org approved (evals passed)" in text
    assert "shop.example not used: failed kind, trust chain" in text
    keys = [b.key for b in at.button]
    assert "sc-overrule-shop.example" in keys and "sc-overrule-www.kmk.org" in keys
    assert "edit_source_evals" in keys
    at.button(key="sc-overrule-shop.example").click().run()
    assert not at.exception, at.exception
    assert {r["host"]: r["text"] for r in sc.rows(tmp_path)}["shop.example"] == \
        "shop.example used: you overruled the evals"
    log = (tmp_path / "data/decisions/_sources.jsonl").read_text()
    assert '"who": "user"' in log


def test_stop_card_shows_results_and_one_overrule_per_evaluated_host(root):  # noqa: F811
    """The page's stop card: approved / not used per host; an Overrule only for evaluated hosts."""
    rp = root / "data/pages" / SLUG / "report.json"
    rep = json.loads(rp.read_text())
    rep["stop_card"] = {"title": "Not released", "action": {"button": "rebuild", "label": "Rebuild"},
                        "approvals": [{"host": "shop.example", "term": "ECTS"},
                                      {"host": "new.example", "term": "Modul"}]}
    rp.write_text(json.dumps(rep))
    _hosts(root, **{"shop.example": _bad("shop.example")})
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    text = " ".join(str(e.value) for e in at.get("html"))
    assert "shop.example not used: failed kind, trust chain" in text
    assert "new.example: not used yet, waiting for the source checks" in text
    keys = [b.key for b in at.button]
    assert "pd-sc-overrule-shop.example" in keys and "pd-sc-overrule-new.example" not in keys


def test_same_host_for_two_terms_is_one_row_one_button(tmp_path):
    """PLANT: a host listed for two terms gave two buttons with the same key (a crash)."""
    apps = [{"host": "new.example", "term": "ECTS"}, {"host": "new.example", "term": "Modul"}]
    out = sc.stop_rows(apps, [])
    assert len(out) == 1 and "“ECTS”, “Modul”" in out[0]["text"]


def test_stop_card_overrule_click_logs_the_users_call(root):  # noqa: F811
    rp = root / "data/pages" / SLUG / "report.json"
    rep = json.loads(rp.read_text())
    rep["stop_card"] = {"title": "Not released", "action": {"button": "rebuild", "label": "Rebuild"},
                        "approvals": [{"host": "shop.example", "term": "ECTS"},
                                      {"host": "shop.example", "term": "Modul"}]}
    rp.write_text(json.dumps(rep))
    _hosts(root, **{"shop.example": _bad("shop.example")})
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    at.button(key="pd-sc-overrule-shop.example").click().run()
    assert not at.exception, at.exception
    assert sc.rows(root)[0]["text"] == "shop.example used: you overruled the evals"


def test_forum_row_in_the_tab_has_no_button(tmp_path, monkeypatch):
    import shutil
    from streamlit.testing.v1 import AppTest
    shutil.copytree(REPO / "config", tmp_path / "config")
    shutil.copytree(REPO / "docs", tmp_path / "docs",
                    ignore=shutil.ignore_patterns("mockups", "screenshots", "*.png"))
    for d in ("sources", "facts", "keywords", "runs", "pages", "decisions"):
        (tmp_path / "data" / d).mkdir(parents=True, exist_ok=True)
    _hosts(tmp_path, **{"forum.example": _bad("forum.example", question_only=True)})
    monkeypatch.setenv("WORKBENCH_ROOT", str(tmp_path))
    at = AppTest.from_file(str(REPO / "app/main.py"), default_timeout=120)
    at.query_params["screen"] = "rules"
    at.run()
    assert not at.exception, at.exception
    assert "forum.example not used: a forum" in " ".join(str(e.value) for e in at.get("html"))
    assert not [b for b in at.button if "forum.example" in (b.key or "")]
