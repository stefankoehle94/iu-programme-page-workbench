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
    """The user after Rebuild (2026-12-03): only the user's decisions show as Needs you; the
    rest sits under "The agents handle these" (collapsed), passed checks under "Passed"."""
    import json
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep["open_checks"] = [{"name": "keyword_minimum", "status": "fail", "owner": "keywords",
                           "why_not_fixed": "2 keywords have no backing fact",
                           "accept_evidence": {"check": "keyword_minimum", "inputs": "fp"},
                           "user_action": {"label": "Accept the missing keywords as skipped",
                                           "button": "accept_keyword_skip"}}]
    (page / "report.json").write_text(json.dumps(rep))
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    assert not any(e.proto.label[:1] in "✕○!✓" for e in at.expander)   # words, no icons (R5)
    t = _text(at)
    assert "wb-tag-needs'>Failed<" in t and "1 failed" in t and "Not run<" in t   # summary line
    line = next(h.proto.body for h in at.html if "wb-check-line" in h.proto.body and "Keywords on the page" in h.proto.body)
    assert "Needs you" in line
    assert "<b>Recommendation:</b>" in t and "<b>What's missing:</b>" in t
    agents = next(e for e in at.expander if e.proto.label.startswith("The agents handle these"))
    assert not agents.proto.expanded
    cat = yaml.safe_load((root / "config/build.yaml").read_text())["checks"]
    assert cat["lighthouse"]["label"] in t and cat["external_framing"]["label"] in t   # every check
    assert "What the agents tried" in t and "<summary>Read more</summary>" in t
    keys = {b.key for b in at.button} | {getattr(b, "key", None) for b in at.get("link_button")}
    assert "fc-keyword_minimum" in keys                    # R10: a user decision has its button
    assert "fc-external_framing" not in keys               # not run: the agents' work, no button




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




def _with_open_checks(root, items, h1=None):
    p = root / "data/pages" / SLUG / "report.json"
    rep = json.loads(p.read_text())
    rep["open_checks"] = items
    if h1:
        rep["h1"] = h1
    p.write_text(json.dumps(rep))


def test_open_checks_from_the_report_drive_the_buttons(root):
    """Control 2026-12-03: each failed-check row shows the report's own action as a button."""
    _with_open_checks(root, [
        {"name": "keyword_minimum", "group": "SEO & keywords", "status": "fail", "owner": "keywords",
         "tried": [{"round": 1, "agent": "writer", "status": "fail", "issues": 2}], "changed": "2 issue(s) over 1 round(s)",
         "why_not_fixed": "some keywords could not be placed: 60 % < 75 %",
         "user_action": {"label": "Accept the missing keywords as skipped", "button": "accept_keyword_skip"},
         "also": [], "keywords": [{"keyword": "musterfach fernstudium", "why": "not at its target"}]},
        {"name": "readability", "group": "Readability", "status": "fail", "owner": "writer", "tried": [],
         "changed": "40 → 45 (target 50)", "why_not_fixed": "the rounds ran out",
         "user_action": {"label": "Accept this readability", "button": "accept_readability"}, "also": []}],
        h1={"h1": "Musterfach studieren", "subline": "Bachelor · B.A."})
    at = _run(screen="workspace", page=SLUG)
    labels = [b.proto.label for b in at.button]
    assert "Accept the missing keywords as skipped" in labels and "Accept this readability" in labels
    t = _text(at)
    assert "<dt>Page heading</dt><dd>Musterfach studieren · Bachelor · B.A.</dd>" in t   # under Read more about this page
    assert "musterfach fernstudium" in t                   # the missing keyword, with its reason


def test_accept_keyword_skip_writes_a_user_decision(root):
    _with_open_checks(root, [
        {"name": "keyword_minimum", "status": "fail", "owner": "keywords", "tried": [],
         "why_not_fixed": "x", "also": [],
         "user_action": {"label": "Accept the missing keywords as skipped", "button": "accept_keyword_skip"}}])
    at = _run(screen="workspace", page=SLUG)
    next(b for b in at.button if b.proto.label == "Accept the missing keywords as skipped").click().run()
    from pipeline.decisions import load_decisions
    d = [x for x in load_decisions(root / "data/decisions", SLUG) if x.get("action") == "accept"]
    assert d and d[-1]["who"] == "user" and d[-1]["subject"] == "check:keyword_minimum"


def test_plant_accept_records_the_report_fingerprint_once(root):
    """Control 2026-12-03: the build honours an accept made for these inputs
    (pipeline/build/accepted.py); the decision carries the report's accept_evidence."""
    _with_open_checks(root, [
        {"name": "keyword_minimum", "status": "fail", "owner": "keywords", "tried": [],
         "why_not_fixed": "x", "also": [],
         "accept_evidence": {"check": "keyword_minimum", "inputs": "sha256:abc"},
         "user_action": {"label": "Accept the missing keywords as skipped", "button": "accept_keyword_skip"}}])
    at = _run(screen="workspace", page=SLUG)
    assert "does not read it yet" not in _text(at)
    btn = lambda: next(b for b in at.button if b.proto.label == "Accept the missing keywords as skipped")
    btn().click().run()
    assert btn().disabled                                   # a second click can't log it twice
    from pipeline.decisions import load_decisions
    acc = [x for x in load_decisions(root / "data/decisions", SLUG) if x.get("action") == "accept"]
    assert len(acc) == 1
    assert acc[0]["evidence"] == {"check": "keyword_minimum", "inputs": "sha256:abc",
                                  "page": f"{SLUG}__overview"}


def test_an_accept_for_older_inputs_does_not_block_a_new_one(root):
    _with_open_checks(root, [
        {"name": "keyword_minimum", "status": "fail", "owner": "keywords", "tried": [],
         "why_not_fixed": "x", "also": [],
         "accept_evidence": {"check": "keyword_minimum", "inputs": "sha256:new"},
         "user_action": {"label": "Accept the missing keywords as skipped", "button": "accept_keyword_skip"}}])
    from pipeline.decisions import append_decision
    append_decision(root / "data/decisions", SLUG, step="seo", subject="check:keyword_minimum",
                    action="accept", who="user", reason="old",
                    evidence={"check": "keyword_minimum", "inputs": "sha256:old", "page": f"{SLUG}__overview"})
    at = _run(screen="workspace", page=SLUG)
    assert not next(b for b in at.button if b.proto.label == "Accept the missing keywords as skipped").disabled


def test_report_bug_logs_it_and_shows_the_text_to_copy(root):
    _with_open_checks(root, [
        {"name": "no_proof_on_page", "status": "fail", "owner": "pipeline", "tried": [],
         "why_not_fixed": "a source line is on the page", "also": [],
         "user_action": {"label": "Report it to the pipeline team", "button": "report_bug"}}])
    at = _run(screen="workspace", page=SLUG)
    next(b for b in at.button if b.proto.label == "Report it to the pipeline team").click().run()
    from pipeline.decisions import load_decisions
    d = [x for x in load_decisions(root / "data/decisions", SLUG) if x.get("action") == "report_bug"]
    assert d and d[-1]["who"] == "user" and d[-1]["subject"] == "check:no_proof_on_page"
    code = " ".join(c.proto.code_text for c in at.code)
    assert "no_proof_on_page" in code and f"{SLUG}__overview" in code and "source line is on the page" in code
