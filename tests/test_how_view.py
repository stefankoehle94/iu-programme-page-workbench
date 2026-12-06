"""How it works opens first, shows the case answer and explains the build loop from code/config
(the user 2026-12-06). Behaviour only: section titles come from the file, tiers and numbers from
config, never pinned wording."""
import re
from pathlib import Path

import pytest
import yaml
from streamlit.testing.v1 import AppTest

from app import how_view, theme
from pipeline.build import fix_loop
from pipeline.util import load_yaml
from tests.test_sixth_programme import root  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
MAIN = str(ROOT / "app" / "main.py")
BUILD = load_yaml(ROOT / "config" / "build.yaml")


def _run(**qp):
    at = AppTest.from_file(MAIN, default_timeout=60)
    for k, v in qp.items():
        at.query_params[k] = v
    at.run()
    assert not at.exception, at.exception
    return at


def _text(at) -> str:
    return "\n".join([m.value for m in at.markdown] + [h.value for h in at.subheader]
                     + [c.value for c in at.caption])


# ---- navigation ----

def test_no_screen_in_the_url_opens_how_it_works(root):  # noqa: F811
    at = _run()
    assert at.session_state["screen"] == "how"


def test_url_to_another_screen_still_works(root):  # noqa: F811
    assert _run(screen="pages").session_state["screen"] == "pages"


def test_how_it_works_is_first_in_the_sidebar():
    screens = {"how": "How it works", "pages": "Overview"}
    html = theme.nav_html(screens, "how", None)
    assert html.index("screen=how") < html.index("screen=pages")


def test_main_lists_how_first():
    src = (ROOT / "app" / "main.py").read_text("utf-8")
    keys = re.search(r"SCREENS = \{(.*?)\}\n", src, re.S).group(1)
    assert keys.lstrip().startswith('"how"')


# ---- case answer ----

def _doc_sections():
    body = (ROOT / "docs" / "case_answer.md").read_text("utf-8")
    return [m.strip() for m in re.findall(r"^## (.+)$", body, re.M)]


def test_case_answer_parses_title_and_every_section():
    title, sections = how_view.case_answer(ROOT / "docs" / "case_answer.md")
    assert title and [h for h, _ in sections] == _doc_sections()
    assert all(b.strip() for _, b in sections)


def test_missing_or_unreadable_case_doc_is_none(tmp_path):
    assert how_view.case_answer(tmp_path / "nope.md") is None
    bad = tmp_path / "bad.md"
    bad.write_bytes(b"\xff\xfe\x00bad")
    assert how_view.case_answer(bad) is None
    empty = tmp_path / "empty.md"
    empty.write_text("   ", "utf-8")
    assert how_view.case_answer(empty) is None


def test_screen_shows_every_section_title_of_the_doc(root):  # noqa: F811
    text = _text(_run(screen="how"))
    for h in _doc_sections():
        assert h in text


def test_screen_with_missing_doc_says_so_once_and_does_not_crash(root, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(how_view, "CASE_DOC", tmp_path / "gone.md")
    at = _run(screen="how")
    text = _text(at)
    assert text.count(how_view.MISSING) == 1
    for h in _doc_sections():
        assert h not in text


# ---- the loop explained ----

def test_loop_why_covers_every_loop_step():
    assert set(fix_loop.LOOP_WHY) == set(fix_loop.LOOP_STEPS)
    assert all(isinstance(v, str) and v.strip() for v in fix_loop.LOOP_WHY.values())


def test_loop_steps_listed_in_loop_order():
    rows = how_view.loop_step_rows()
    assert [k for k, _, _ in rows] == list(fix_loop.LOOP_STEPS)
    assert all(label and why for _, label, why in rows)


def test_tier_order_and_members_match_config():
    rows = how_view.tier_rows(BUILD)
    assert [t for t, _ in rows] == BUILD["loop"]["tiers"]
    for t, checks in rows:
        declared = {n for n, d in BUILD["loop"]["checks"].items() if d["tier"] == t}
        assert {c["name"] for c in checks} == declared


def test_tier_order_follows_a_changed_config():
    cfg = {"loop": {"tiers": ["seo", "hard_gate"], "default_tier": "seo",
                    "checks": {"a": {"tier": "hard_gate"}, "b": {"tier": "seo"}}}}
    assert [t for t, _ in how_view.tier_rows(cfg)] == ["seo", "hard_gate"]


def test_other_approach_is_a_loop_step_with_a_why():
    assert "other_approach" in fix_loop.LOOP_STEPS
    assert fix_loop.LOOP_WHY["other_approach"]


def test_max_rounds_comes_from_settings():
    cfg = load_yaml(ROOT / "config" / "settings.yaml")
    assert str(cfg["max_rounds"]) in how_view.rounds_line(cfg)
    assert "37" in how_view.rounds_line({"max_rounds": 37})


def test_loop_section_is_on_the_screen(root):  # noqa: F811
    at = _run(screen="how")
    text = _text(at)
    for _, label, _ in how_view.loop_step_rows():
        assert label in text
    for t, _ in how_view.tier_rows(BUILD):
        assert how_view.tier_name(t) in text


def test_loop_picture_names_tier_order_guard_labels_and_other_approach():
    from app import loop_view
    dot = loop_view.loop_dot()
    assert "other_approach" in dot
    order = " > ".join(how_view.tier_name(t) for t in BUILD["loop"]["tiers"])
    assert order in dot
    assert "kept" in dot and "undone" in dot


# ---- why you can trust it ----

def test_proof_numbers_come_from_the_file(tmp_path):
    f = tmp_path / "p.yaml"
    f.write_text(yaml.safe_dump({"date": "2030-01-02", "cases": 3, "model": "x",
                                 "old": {"calls": 111, "cost_usd": 9.5, "fixed": 3, "of": 3, "rounds": 7},
                                 "new": {"calls": 222, "cost_usd": 1.25, "fixed": 3, "of": 3, "rounds": 7}}),
                 "utf-8")
    line = how_view.proof_line(f)
    for needle in ("111", "222", "9.50", "1.25", "2030-01-02"):
        assert needle in line


def test_proof_file_missing_says_so(tmp_path):
    assert "not recorded" in how_view.proof_line(tmp_path / "none.yaml")


def test_shipped_proof_file_has_the_agreed_numbers():
    p = load_yaml(ROOT / "docs" / "loop_proof.yaml")
    assert (p["old"]["calls"], p["new"]["calls"]) == (59, 57)
    assert how_view.proof_line()


def test_trust_items_use_config_models_and_hard_gates():
    items = " ".join(how_view.trust_items(BUILD, {"agents": {"writer": "W-model", "judge": "J-model"}}))
    assert "W-model" in items and "J-model" in items
    hard = [n for n, d in BUILD["loop"]["checks"].items() if d["tier"] == "hard_gate"]
    assert len(hard) >= 5 and all(how_view.check_name(n) in items for n in hard)


def test_dynamic_text_is_markdown_escaped():
    cfg = {"loop": {"tiers": ["hard_gate"], "checks": {"<b>x</b>": {"tier": "hard_gate"}}}}
    md = how_view.tiers_md(cfg)
    assert "<b>" not in md and "\\<b\\>" in md
