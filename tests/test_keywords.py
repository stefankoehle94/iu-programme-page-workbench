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
