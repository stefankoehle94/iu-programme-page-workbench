"""Code-review fixes on the page tree (2026-12-02). Offline, fake runner."""
import json

import pytest

from pipeline.build import command
from pipeline.build.gates import check_keyword_placement
from pipeline.build.loop import fact_box
from pipeline.checks.text import status
from tests.test_page_tree import (EchoRunner, TREE_LAYERS, TSLUG, _layers_file,  # noqa: F401
                                  troot)


# ---- 1. one page's crash or bad entry doesn't stop the tree; 8. scopes are validated ----

def test_planted_crash_on_one_page_still_builds_the_others(troot, monkeypatch):
    real = command.build

    def flaky(slug, runner, *, request=None, **kw):
        if request is not None and request.get("scope") == TREE_LAYERS[2]["scope"]:
            raise RuntimeError("planted crash")
        return real(slug, runner, request=request, **kw)
    monkeypatch.setattr(command, "build", flaky)
    _layers_file(troot, TSLUG, TREE_LAYERS)
    rows = command.build_tree(TSLUG, EchoRunner(), root=troot)
    errors = [r for r in rows if r.get("error")]
    assert len(errors) == 1 and "planted crash" in errors[0]["error"]
    built = [r for r in rows if r.get("code") in (0, 1)]
    assert len(built) == len(rows) - 1                      # every other page was built


def test_planted_unsafe_scope_in_the_tree_is_an_error_row_never_a_write(troot):
    bad = TREE_LAYERS[:2] + [{"layer": "variant", "scope": "fernstudium/../../x",
                              "url": "u", "model": "Fernstudium"}]
    _layers_file(troot, TSLUG, bad)
    rows = command.build_tree(TSLUG, EchoRunner(), root=troot)
    err = [r for r in rows if r.get("error")]
    assert err and "scope" in err[0]["error"]
    assert not (troot / "data" / "x").exists()


# ---- 2. links to a page that wasn't built are reported ----

def test_planted_link_to_a_page_that_was_not_built_is_reported(troot, monkeypatch):
    real = command.build

    def no_variant(slug, runner, *, request=None, **kw):
        if request is not None and request.get("page_type") == "variant":
            raise RuntimeError("planted: not built")
        return real(slug, runner, request=request, **kw)
    monkeypatch.setattr(command, "build", no_variant)
    _layers_file(troot, TSLUG, TREE_LAYERS)
    rows = command.build_tree(TSLUG, EchoRunner(), root=troot)
    sm = next(r for r in rows if r["page_type"] == "study_model")
    assert sm.get("broken_links"), sm                       # its links to the variants are dead


def test_a_complete_tree_has_no_broken_links(troot):
    _layers_file(troot, TSLUG, TREE_LAYERS)
    rows = command.build_tree(TSLUG, EchoRunner(), root=troot)
    assert all(not r.get("broken_links") for r in rows)


# ---- 3. --tree exits non-zero when a page crashed ----

def test_run_tree_returns_1_when_a_page_crashed(monkeypatch):
    from pipeline import llm
    from pipeline.run import main
    monkeypatch.setattr(command, "build_tree", lambda slug, runner, **k: [
        {"request_id": "a", "page_type": "overview", "scope": "", "code": 1, "summary": "s"},
        {"request_id": "b", "page_type": "variant", "scope": "x/y", "code": None,
         "summary": "crashed", "error": "boom"}])
    monkeypatch.setattr(llm, "cached_runner", lambda *a, **k: (lambda **kw: {}))
    assert main(["build", "--programme", "psychologie", "--tree"]) == 1


# ---- 4. the model-word rule only acts on words that come from the model name ----

KMAP = {"keywords": [{"keyword": "testfach studium", "priority": "primary", "target": "title"},
                     {"keyword": "testfach", "priority": "primary_variant", "target": "h1"}]}


def test_planted_overview_with_a_shorter_variant_keeps_todays_result():
    html = "<html><head><title>Testfach Studium</title></head><body><h1>Testfach</h1></body></html>"
    assert status(check_keyword_placement({}, html, KMAP)) == "pass"


# ---- 6. the overview never shows a variant's value as the study model's ----

def test_planted_overview_with_variant_prices_only_shows_no_model_price():
    reg = {"price_kind": "regular"}
    facts = [{"id": "f_a", "field": "price", "model": "Fernstudium", "value": "299 €",
              "scope": "fernstudium/120-ects-de", "evidence": reg},
             {"id": "f_b", "field": "price", "model": "Fernstudium", "value": "399 €",
              "scope": "fernstudium/180-ects-de", "evidence": reg}]
    cfg = {"fact_box": {"fields": ["price"]}, "price_label": {"fields": ["price"], "regular": "R"}}
    assert fact_box(facts, cfg, {}) == []
    cfg["page_meta"] = {"scope": "fernstudium/180-ects-de"}
    assert [e["value"] for e in fact_box(facts, cfg, {})] == ["399 €"]
