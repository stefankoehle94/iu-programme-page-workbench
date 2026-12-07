"""How it works opens first, shows the case answer and explains the build loop from code/config
(the user 2026-12-06). Behaviour only: section titles come from the file, tiers and numbers from
config, never pinned wording."""
import re
from pathlib import Path

import pytest
import yaml
from streamlit.testing.v1 import AppTest

from app import how_view, loop_view, theme
from pipeline.build import fix_loop
from pipeline.util import load_yaml
from tests.test_sixth_programme import root  # noqa: F401

NR = "not recorded"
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


def test_how_it_works_is_first_in_the_sidebar(root):  # noqa: F811
    at = _run()
    html = "".join(str(e.value) for e in at.sidebar.get("html"))
    assert html.index("screen=how") < min(html.index(f"screen={k}") for k in
                                          ("pages", "workspace", "rules", "system"))


def test_nav_html_follows_the_dict_order():
    html = theme.nav_html({"b": "B", "a": "A"}, "b", None)
    assert html.index("screen=b") < html.index("screen=a")


# ---- case slides ----

def _doc_sections():
    body = (ROOT / "docs" / "case_slides.md").read_text("utf-8")
    return [m.strip() for m in re.findall(r"^## (.+)$", body, re.M)]


def _slide_titles_on_screen(at):
    return [h.value for h in at.subheader]


def test_case_slides_are_seven_in_the_planned_order():
    slides = how_view.case_slides(ROOT / "docs" / "case_slides.md")
    assert [t for t, _, _ in slides] == _doc_sections() and len(slides) == 7
    assert all(b.strip() for _, b, _ in slides)


def test_missing_or_unreadable_case_doc_is_none(tmp_path):
    assert how_view.case_slides(tmp_path / "nope.md") is None
    bad = tmp_path / "bad.md"
    bad.write_bytes(b"\xff\xfe\x00bad")
    assert how_view.case_slides(bad) is None
    empty = tmp_path / "empty.md"
    empty.write_text("   ", "utf-8")
    assert how_view.case_slides(empty) is None


def test_screen_opens_on_slide_one_with_back_disabled(root):  # noqa: F811
    at = _run(screen="how")
    assert how_view.case_slides()[0][0] in _slide_titles_on_screen(at)
    assert not any(t in _slide_titles_on_screen(at) for t, _, _ in how_view.case_slides()[1:])
    assert at.button(key="case_back").disabled and not at.button(key="case_next").disabled
    assert "1 / 7" in _text(at)


def test_next_and_back_walk_the_slides_and_stop_at_the_ends(root):  # noqa: F811
    slides = how_view.case_slides()
    at = _run(screen="how")
    for i in range(1, 7):
        at.button(key="case_next").click().run()
        assert slides[i][0] in _slide_titles_on_screen(at) and f"{i + 1} / 7" in _text(at)
    assert at.button(key="case_next").disabled and not at.button(key="case_back").disabled
    at.button(key="case_back").click().run()
    assert slides[5][0] in _slide_titles_on_screen(at) and "6 / 7" in _text(at)


def test_a_stale_slide_index_is_clamped(root):  # noqa: F811
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.query_params["screen"] = "how"
    at.session_state["case_slide"] = 99
    at.run()
    assert not at.exception and "7 / 7" in _text(at)


def test_labels_and_source_paths_are_hidden_on_the_screen(root):  # noqa: F811
    slides = how_view.case_slides()
    raw = "\n".join(b for _, b, _ in slides)
    assert "[built]" in raw and "docs/" in raw                    # they stay in the file
    at = _run(screen="how")
    for i, (_, body, _) in enumerate(slides):
        shown = how_view.slide_text(body)
        assert shown in _text(at) and body not in _text(at)
        assert not re.search(r"\[(built|being built|planned|given)\]", shown)
        assert not re.search(r"\([^()]*\b(?:docs|config|pipeline|app)/", shown)
        if i < 6:
            at.button(key="case_next").click().run()


def test_slide_text_strips_labels_and_paths_only():
    body = "- A claim. **[built]** (docs/a.md, config/b.yaml)\n- Keep (this) **[planned]**\n  - sub"
    assert how_view.slide_text(body) == "- A claim.\n- Keep (this)\n  - sub"


def test_every_graphic_key_in_the_doc_is_drawn():
    keys = [g for _, _, g in how_view.case_slides() if g]
    assert keys and set(keys) <= set(how_view.GRAPHICS)
    for make in how_view.GRAPHICS.values():
        items = make()
        assert len(items) >= 3 and all(k in {"you", "agent", "planned"} for _, _, k in items)


def test_the_how_picture_follows_the_code(monkeypatch):
    from pipeline import create
    steps = dict((t, sub) for t, sub, _ in how_view.GRAPHICS["how"]())["AI helpers research"]
    for s in create.STEP_ORDER:
        assert (create.STEP_LABEL[s] in steps) == (s != "write"), s
    monkeypatch.setattr(create, "STEP_ORDER", ("research", "facts", "write"))      # plant: a step goes
    steps = dict((t, sub) for t, sub, _ in how_view.GRAPHICS["how"]())["AI helpers research"]
    assert "Images" not in steps and "Facts" in steps
    loop = dict((t, sub) for t, sub, _ in how_view.GRAPHICS["how"]())["AI helpers write and check"]
    assert "writer" in loop and "reviser" in loop


def test_the_journey_picture_reads_the_stages_from_config():
    spec = how_view.load_yaml(how_view.ROOT / "config" / "personalisation.yaml")
    items = how_view.GRAPHICS["journey"]()
    assert [t.lower() for t, _, _ in items] == list(spec["stages"])
    rules = spec["signals"]["stage_rules"]
    for key in [*rules["start"], *rules["moves_up"]]:              # every channel/event has words
        assert key in how_view.ENTRY_WORDS, key
    for rule in spec["stages"].values():
        assert rule["secondary"] in how_view.SECOND_WORDS
    deciding = dict((t, s) for t, s, _ in items)["Deciding"]
    assert "an email" in deciding and "Studienplatz sichern" in deciding


def test_flow_html_escapes_text():
    html = how_view.flow_html([("<b>x</b>", "a & b", "agent"), ("y", "z", "planned")])
    assert "<b>x</b></b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html and "a &amp; b" in html
    assert "wb-nb" in html and html.count("wb-arrow") == 1


def test_a_slide_shows_its_picture_and_an_unknown_key_none(root, monkeypatch, tmp_path):  # noqa: F811
    def flows(at):
        return sum('class="wb-slideflow"' in str(h.proto.body) for h in at.get("html"))
    at = _run(screen="how")
    assert flows(at) == 0                                           # slide 1 has no picture
    at.button(key="case_next").click().run()                        # slide 2 has the "how" picture
    assert flows(at) == 1
    doc = tmp_path / "s.md"
    doc.write_text("## One\ngraphic: nope\n- text\n", "utf-8")
    assert how_view.case_slides(doc) == [("One", "- text", "nope")]
    monkeypatch.setattr(how_view, "CASE_DOC", doc)
    assert flows(_run(screen="how")) == 0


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


def test_shipped_proof_file_parses():
    assert NR not in how_view.proof_line()


def test_proof_line_says_what_kind_of_run_it_was(tmp_path):
    def line(run):
        f = tmp_path / f"{run}.yaml"
        d = {"date": "2030-01-02", "cases": 3, "old": {"calls": 1, "cost_usd": 1, "fixed": 1,
                                                       "of": 1, "rounds": 1},
             "new": {"calls": 1, "cost_usd": 1, "fixed": 1, "of": 1, "rounds": 1}}
        if run:
            d["run"] = run
        f.write_text(yaml.safe_dump(d), "utf-8")
        return how_view.proof_line(f)
    assert "real AI calls" in line("live")
    assert "real AI calls" not in line("simulated") and "simulated" in line("simulated")
    assert "real AI calls" not in line(None)


def test_costs_show_as_plain_text_not_latex(root):  # noqa: F811
    at = _run(screen="how")
    md = "\n".join(m.value for m in at.markdown)
    p = load_yaml(ROOT / "docs" / "loop_proof.yaml")
    cost = f"{p['new']['cost_usd']:.2f}"
    assert f"\\${cost}" in md and not re.search(r"(?<!\\)\$" + re.escape(cost), md)


def test_md_escapes_the_dollar_sign():
    assert how_view._md("$5 and $6") == "\\$5 and \\$6"


def test_trust_and_rules_are_on_the_screen(root):  # noqa: F811
    text = _text(_run(screen="how"))
    models = load_yaml(ROOT / "config" / "models.yaml")["agents"]
    assert models["judge"] in text and models["writer"] in text
    rules = how_view.rules_md(BUILD)
    assert how_view.tier_name(fix_loop.HARD) in rules and rules.split("\n")[0] in text


def test_rules_name_all_three_undo_cases_and_the_hard_tier():
    rules = how_view.rules_md(BUILD)
    assert how_view.tier_name(fix_loop.HARD) in rules
    assert "fixing none" in rules and "equal or higher" in rules


def test_trust_hard_gates_are_the_hard_tier_not_the_first_tier():
    cfg = {"loop": {"tiers": ["facts", "hard_gate"],
                    "checks": {"zz_first": {"tier": "facts"}, "yy_hard": {"tier": "hard_gate"}}}}
    gate = how_view.trust_items(cfg, {})[0]
    assert how_view.check_name("yy_hard") in gate and how_view.check_name("zz_first") not in gate


def test_no_double_punctuation_after_a_step_label(root):  # noqa: F811
    text = _text(_run(screen="how"))
    assert "?." not in text and ".." not in text.replace("...", "")


def test_step_line_adds_a_full_stop_only_when_needed():
    assert how_view.step_line("A?", "why") == "**A?** why"
    assert how_view.step_line("A", "why") == "**A.** why"


def test_loop_edge_labels_are_short_enough_for_the_picture():
    assert max(len(l) for _, _, l in fix_loop.LOOP_EDGES if l) <= 55


def test_trust_items_use_config_models_and_hard_gates():
    items = " ".join(how_view.trust_items(BUILD, {"agents": {"writer": "W-model", "judge": "J-model"}}))
    assert "W-model" in items and "J-model" in items
    hard = [n for n, d in BUILD["loop"]["checks"].items() if d["tier"] == "hard_gate"]
    assert len(hard) >= 5 and all(how_view.check_name(n) in items for n in hard)


def test_dynamic_text_is_markdown_escaped():
    cfg = {"loop": {"tiers": ["hard_gate"], "checks": {"<b>x</b>": {"tier": "hard_gate"}}}}
    md = how_view.tiers_md(cfg)
    assert "<b>" not in md and "\\<b\\>" in md


FIRST_PERSON = re.compile(r"\b(we|our|ours|us|I|my)\b", re.I)


def first_person_lines(texts, allowed=()) -> list[str]:
    """Lines that speak as 'we' or 'I' (the user 2026-12-07: "there is no we, there is no I").
    `allowed` are quotes kept word for word (IU's own principles)."""
    out = []
    for text in texts:
        for line in str(text).splitlines():
            if FIRST_PERSON.search(line.replace("(I)", "")) and not any(q in line for q in allowed):
                out.append(line.strip())
    return out


def _principles():
    brief = (how_view.ROOT / "docs" / "principles.md").read_text("utf-8")
    return re.findall(r"^\d\. (.+)$", brief.split("## Our rules")[0], re.M)


def test_how_it_works_speaks_neutrally(root):  # noqa: F811
    at = _run(screen="how")
    texts = [e.value for kind in ("title", "subheader", "caption", "markdown") for e in at.get(kind)]
    for title, body, graphic in how_view.case_slides():
        texts += [title, how_view.slide_text(body)]
        if graphic:
            texts += [" ".join(item) for item in how_view.GRAPHICS[graphic]()]
    texts += [loop_view.loop_dot(), loop_view.overview_dot()]
    assert first_person_lines(texts, allowed=_principles()) == []


def test_plant_a_we_line_is_caught():
    assert first_person_lines(["What we add: SEO.", "Added: SEO.", "1. We never invent a fact."],
                              allowed=["We never invent a fact."]) == ["What we add: SEO."]
