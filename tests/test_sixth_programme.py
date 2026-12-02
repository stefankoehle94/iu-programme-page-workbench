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


def test_workspace_tree_and_programme_node(root):
    t = _text(_run(screen="workspace", page=SLUG))
    assert NAME in t and "pages blocked" in t


def test_page_detail_shows_its_checks_failed_first(root):
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    titles = [e.proto.label for e in at.expander if e.proto.label[:1] in "✕○!✓"]
    assert titles and titles[0].startswith("✕ Keyword minimum")     # only failures open
    t = _text(at)
    assert "✕ 1 failed" in t and "○ " in t                          # compact summary line
    assert "Lighthouse" in t and "Outside-world framing" in t        # every check on every page


def test_plant_unbuilt_page_of_new_programme_reads_not_run(root):
    """PLANT: a page the agents haven't built must show 'not run', never passed checks."""
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__study_model__vollzeit")
    t = _text(at)
    summary = t.split("wb-checksum")[1].split("</div>")[0]
    assert "not run" in summary and "✓" not in summary
    assert "not built" in t or "waits for your decision" in t        # never "released"


def test_overview_has_waits_first_and_pages_grouped(root):
    at = _run(screen="pages")
    subs = [h.proto.body for h in at.subheader]
    assert subs[0].startswith("Waits for you")
    assert any(e.proto.label.startswith(f"**{NAME}**") for e in at.expander)


@pytest.mark.parametrize("screen", ["how", "rules", "system"])
def test_other_screens_render(root, screen):
    _run(screen=screen)


def test_plant_broken_page_list_shows_a_banner_and_turns_rebuild_off(root):
    """PLANT (review): a damaged registry showed the old pages as if all was well."""
    (root / "data/registry").mkdir(parents=True, exist_ok=True)
    (root / f"data/registry/{SLUG}.json").write_text("{broken")
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert any("can't be read" in e.proto.body for e in at.error)
    rebuild = next(b for b in at.button if b.label == "Rebuild this page")
    assert rebuild.disabled
    at = _run(screen="pages")
    assert any("can't be read" in e.proto.body for e in at.error)
