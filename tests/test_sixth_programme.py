"""Part 1 step 3 (approved by the user via Control 2026-12-02): every Workbench screen renders
for a made-up 6th programme that no code knows. Data lives in a temporary copy (WORKBENCH_ROOT);
the programme exists only in its config and files, never in code."""
import json
import shutil
from pathlib import Path

import pytest
import yaml
from streamlit.testing.v1 import AppTest

REPO = Path(__file__).resolve().parents[1]
MAIN = str(REPO / "app" / "main.py")
SLUG, NAME = "zz-musterfach", "Musterfach Testkunde"


def _gate(name, status, kind="gate", issues=()):
    return {"name": name, "kind": kind, "status": status, "passed": status == "pass",
            "issues": list(issues), "checked": f"{name} input"}


@pytest.fixture
def root(tmp_path, monkeypatch):
    shutil.copytree(REPO / "config", tmp_path / "config")
    shutil.copytree(REPO / "docs", tmp_path / "docs",                 # Rules screen documents
                    ignore=shutil.ignore_patterns("mockups", "screenshots", "*.png"))
    progs = yaml.safe_load((tmp_path / "config/programmes.yaml").read_text())
    progs["programmes"] = [{"slug": SLUG, "name": NAME, "degree": "B.A.",
                            "hub_url": "https://example.org/musterfach/"}]
    (tmp_path / "config/programmes.yaml").write_text(yaml.safe_dump(progs, allow_unicode=True))
    pages = tmp_path / "data/pages" / SLUG
    pages.mkdir(parents=True)
    (pages / "default.html").write_text("<html><body><h1>Musterfach studieren</h1><p>Du lernst.</p>"
                                        "</body></html>", encoding="utf-8")
    (pages / "report.json").write_text(json.dumps({
        "status": "exception", "built_at": "2026-12-02T10:00:00+00:00", "kept_round": 2,
        "decision": {"status": "exception", "reason": "keywords below minimum"},
        "rounds": [{"score": {"total": 70}, "gates": [_gate("keyword_minimum", "fail", issues=["50 % < 75 %"])],
                    "diagnosis": [{"kind": "gate", "name": "keyword_minimum", "cause": "50 % < 75 %"}]},
                   {"score": {"total": 72}, "gates": [_gate("keyword_minimum", "fail", issues=["60 % < 75 %"]),
                                                      _gate("du", "pass"),
                                                      _gate("external_framing", "not_run", issues=["not run: none"])],
                    "diagnosis": [{"kind": "gate", "name": "keyword_minimum", "cause": "60 % < 75 %"}]}]}))
    (pages / "tree.json").write_text(json.dumps({"programme": SLUG, "pages": [
        {"request_id": f"{SLUG}__overview", "page_type": "overview", "scope": "", "label": f"Bachelor {NAME}",
         "path": f"data/pages/{SLUG}/default.html", "status": "exception", "score": 72.0},
        {"request_id": f"{SLUG}__study_model__vollzeit", "page_type": "study_model", "scope": "vollzeit",
         "label": "Vollzeit", "path": f"data/pages/{SLUG}/study_model/vollzeit/default.html"}]}))
    dec = tmp_path / "data/decisions"
    dec.mkdir(parents=True)
    from pipeline.decisions import append_decision
    append_decision(dec, SLUG, step="write", subject=f"page:{SLUG}__overview", action="exception",
                    exception_kind="hard_fail_3x", reason="Keyword minimum still failing after 3 rounds",
                    evidence={"request_id": f"{SLUG}__overview"})
    for d in ("sources", "facts", "keywords", "runs", "cache/llm"):
        (tmp_path / "data" / d).mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("WORKBENCH_ROOT", str(tmp_path))
    return tmp_path


def _run(**qp):
    at = AppTest.from_file(MAIN, default_timeout=60)
    for k, v in qp.items():
        at.query_params[k] = v
    at.run()
    assert not at.exception, at.exception
    return at


def _text(at) -> str:
    parts = []
    for kind in ("html", "markdown", "caption", "header", "subheader", "title", "expander", "text"):
        for el in at.get(kind):
            for attr in ("body", "value", "label"):
                v = getattr(el.proto, attr, None) if hasattr(el, "proto") else None
                if isinstance(v, str):
                    parts.append(v)
    return "\n".join(parts)


def test_overview_lists_the_new_programmes_page(root):
    t = _text(_run(screen="pages"))
    assert NAME in t and "Keyword minimum still failing" in t




def test_page_detail_groups_checks_and_explains_each_failure(root):
    """Reset checklist 15: six groups in a fixed order, a failed group opens, each failed check
    has its three lines and one action."""
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    groups = [e for e in at.expander if e.proto.label[:1] in "✕○!✓"]
    seo = next(e for e in groups if "SEO & keywords" in e.proto.label)
    assert seo.proto.label.startswith("✕") and seo.proto.expanded
    assert all(not e.proto.expanded for e in groups if not e.proto.label.startswith("✕"))
    t = _text(at)
    assert "✕ 1 failed" in t and "○ " in t                          # compact summary line
    assert "Lighthouse" in t and "Outside-world framing" in t        # every check on every page
    assert "What the agents tried" in t and "What you can do" in t




def test_overview_has_waits_first_and_one_row_per_programme(root):
    at = _run(screen="pages")
    subs = [h.proto.body for h in at.subheader]
    assert subs[0].startswith("Waits for you")
    t = _text(at)
    assert "<th>Overview page</th>" in t and NAME in t         # one row per programme
    assert "Type" not in [s.proto.label for s in at.selectbox]  # the grouped table's filter is gone


@pytest.mark.parametrize("screen", ["how", "rules", "system"])
def test_other_screens_render(root, screen):
    _run(screen=screen)


