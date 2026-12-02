"""'Why this page' box (Stefan, 2026-12-02): reads data/pages/<slug>/rationale.json, written by
the page builder. Never empty, never green without input: a missing file is 'not run'."""
import json

import pytest

from app.rationale import load_rationale

FULL = {
    "tldr": ["Built for people who want to study Soziale Arbeit next to their job.",
             "Main keyword: 'soziale arbeit studieren' (1,900 searches a month).",
             "Price and duration are on top: the two questions people ask first.",
             "57 facts, each from IU's own pages; 2 gaps left off the page.",
             "All hard checks pass; score 77.9 is below 80, so not released."],
    "keywords": [{"keyword": "soziale arbeit studieren", "where": "title, h1",
                  "volume": 1900, "reason": "highest volume, commercial intent"}],
    "sections": [{"section": "Kosten", "why": "asked first in IU's FAQ"}],
    "facts": [{"field": "price", "value": "ab 199 € / Monat", "source": "iu.de programme page"}],
    "decisions": [{"subject": "release", "action": "hold", "reason": "score 77.9 < 80"}],
    "checks": [{"name": "du", "status": "pass", "why": "no 'Sie' found"}],
}


def write(tmp_path, data, raw=None):
    d = tmp_path / "x"
    d.mkdir()
    (d / "rationale.json").write_text(raw if raw is not None else json.dumps(data),
                                      encoding="utf-8")


def test_plant_missing_file_is_not_run_never_empty(tmp_path):
    """PLANT: no rationale yet -> 'not run', with what is missing; never an empty green box."""
    r = load_rationale("x", tmp_path)
    assert r["status"] == "not_run"
    assert r["missing"].startswith("no rationale yet")
    assert r["tldr"] == [] and r["parts"] == {}


@pytest.mark.parametrize("raw", ["{broken", "[1, 2]", "\"text\""])
def test_plant_broken_file_is_not_run(tmp_path, raw):
    write(tmp_path, None, raw)
    r = load_rationale("x", tmp_path)
    assert r["status"] == "not_run" and "rationale.json" in r["missing"]


def test_plant_file_without_tldr_is_not_run(tmp_path):
    """The box's always-visible part has nothing to say -> not run, not a blank box."""
    write(tmp_path, {**FULL, "tldr": []})
    r = load_rationale("x", tmp_path)
    assert r["status"] == "not_run" and "TL;DR" in r["missing"]


def test_full_file_gives_five_tldr_lines_and_every_part(tmp_path):
    write(tmp_path, FULL)
    r = load_rationale("x", tmp_path)
    assert r["status"] == "ok" and len(r["tldr"]) == 5
    assert list(r["parts"]) == ["keywords", "sections", "facts", "decisions", "checks"]
    assert r["parts"]["keywords"][0]["keyword"] == "soziale arbeit studieren"


def test_tldr_capped_at_five_and_text_accepted(tmp_path):
    write(tmp_path, {"tldr": "one line\ntwo\nthree\nfour\nfive\nsix"})
    assert load_rationale("x", tmp_path)["tldr"] == ["one line", "two", "three", "four", "five"]


def test_missing_part_is_named_not_hidden(tmp_path):
    """A part the builder did not write shows as missing in the full report."""
    write(tmp_path, {"tldr": ["a"], "keywords": []})
    r = load_rationale("x", tmp_path)
    assert r["parts"]["keywords"] == [] and r["parts"]["facts"] is None
    assert r["missing_parts"] == ["keywords", "sections", "facts", "decisions", "checks"]


def test_string_rows_become_rows(tmp_path):
    write(tmp_path, {"tldr": ["a"], "sections": ["Kosten: asked first"]})
    assert load_rationale("x", tmp_path)["parts"]["sections"] == [{"text": "Kosten: asked first"}]


# ---- review 2026-12-02 ----

@pytest.mark.parametrize("tldr", [42, {"a": 1}])
def test_plant_tldr_of_wrong_type_is_not_run(tmp_path, tldr):
    write(tmp_path, {"tldr": tldr})
    assert load_rationale("x", tmp_path)["status"] == "not_run"


def test_more_than_five_tldr_lines_is_said_not_hidden(tmp_path):
    write(tmp_path, {"tldr": [f"line {i}" for i in range(7)]})
    r = load_rationale("x", tmp_path)
    assert len(r["tldr"]) == 5 and r["tldr_more"] == 2


@pytest.mark.parametrize("bad", [{"keyword": "x"}, 7])
def test_plant_part_of_wrong_type_is_missing_not_one_row(tmp_path, bad):
    write(tmp_path, {"tldr": ["a"], "keywords": bad})
    r = load_rationale("x", tmp_path)
    assert r["parts"]["keywords"] is None and "keywords" in r["missing_parts"]


def test_nested_values_become_text(tmp_path):
    write(tmp_path, {"tldr": ["a"], "keywords": [{"keyword": "x", "volume": {"n": 5}}]})
    row = load_rationale("x", tmp_path)["parts"]["keywords"][0]
    assert all(isinstance(v, (str, int, float, type(None))) for v in row.values())


def test_non_utf8_file_is_not_run(tmp_path):
    d = tmp_path / "x"
    d.mkdir()
    (d / "rationale.json").write_bytes(b"\xff\xfe{")
    assert load_rationale("x", tmp_path)["status"] == "not_run"


def test_plant_markdown_in_tldr_is_shown_as_text():
    """PLANT: an image or link in a TL;DR line must not render (no request on page open)."""
    from app.rationale import tldr_markdown
    out = tldr_markdown(["![x](http://evil.test/p.png) and [link](http://evil.test)", "<script>"])
    assert "![x](" not in out and "](http" not in out and "<script>" not in out
