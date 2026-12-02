"""Workbench v3 (approved 2026-12-02): IU look from ONE token source, plain-link sidebar,
the automated 'How it works' diagram."""
import re

import pytest

from app.theme import load_tokens, nav_html, workbench_css
from app.workflow import how_it_works_html

CSS = """:root {
  --text: #111111;   /* gray-1000 */
  --muted: #222222;
  --bg: #ffffff;
  --gray-50: #f0f0f0;
  --gray-200: #dddddd;
  --accent: #00ff00;
  --accent-light: #ccffcc;
  --font: "Source Sans Pro", sans-serif;
}
body { color: var(--text); }"""


@pytest.fixture
def css(tmp_path):
    p = tmp_path / "page.css"
    p.write_text(CSS, encoding="utf-8")
    return p


def test_tokens_come_from_the_page_css(css):
    t = load_tokens(css)
    assert t["accent"] == "#00ff00" and t["font"].startswith('"Source Sans Pro"')
    assert "body" not in t                               # only the :root block


def test_plant_changed_token_changes_the_workbench(css, tmp_path):
    """PLANT: Design system swaps the accent -> the Workbench follows, nothing hard-coded."""
    before = workbench_css(load_tokens(css))
    css.write_text(CSS.replace("#00ff00", "#ff00ff"), encoding="utf-8")
    after = workbench_css(load_tokens(css))
    assert "#00ff00" in before and "#ff00ff" in after and "#00ff00" not in after


def test_no_hard_coded_colour_outside_the_token_block(css):
    out = workbench_css(load_tokens(css))
    rules = out.split("/*wb-tokens-end*/", 1)[1]
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", rules)


def test_missing_token_file_still_renders_and_says_so(tmp_path):
    t = load_tokens(tmp_path / "nope.css")
    assert t["_source"].startswith("fallback")
    assert "--wb-accent" in workbench_css(t)


def test_real_page_css_has_the_tokens_we_need():
    t = load_tokens()
    for k in ("text", "bg", "accent", "accent-light", "gray-50", "font"):
        assert t.get(k), k


# ---- sidebar: plain links, no "Screen" label, no radios (Stefan's rule) ----

SCREENS = {"pages": "Pages", "workspace": "Page workspace", "how": "How it works"}


def test_nav_is_links_not_radios():
    out = nav_html(SCREENS, "workspace", "soziale-arbeit")
    assert out.count("<a ") == 3 and "radio" not in out and "<input" not in out
    assert "Screen" not in out


def test_nav_marks_the_open_screen_once():
    out = nav_html(SCREENS, "how", "x")
    assert out.count("wb-nav-on") == 1
    assert "wb-nav-on" in out.split("How it works")[0].rsplit("<a ", 1)[1]


def test_nav_links_keep_the_page_and_escape_it():
    out = nav_html(SCREENS, "pages", "a&b")
    assert "?screen=workspace&amp;page=a%26b" in out


# ---- How it works: automated flow ----

def test_diagram_has_four_boxes_user_at_start_and_publish():
    out = how_it_works_html({"writer": "sonnet-x", "judge": "opus-y"})
    boxes = out.split("wb-box")[1:]
    assert len(boxes) == 4
    assert "The user" in boxes[0] and "The user" in boxes[-1]
    assert "Agents" in boxes[1] and "Agents" in boxes[2]


def test_every_box_names_only_steps_that_exist():
    """Control 2026-12-02: each box names the real strip steps, and only those."""
    from app.workflow import FLOW, LOOP_STEPS, load_steps
    keys = {s["key"] for s in load_steps()}
    used = [k for box in FLOW for k in box["steps"]] + list(LOOP_STEPS)
    assert set(used) <= keys
    assert sorted(used) == sorted(keys)                  # every step appears exactly once


def test_box_titles_use_the_strip_short_names():
    from app.workflow import FLOW, load_steps
    short = {s["key"]: s["short"] for s in load_steps()}
    out = how_it_works_html({})
    for box in FLOW:
        for k in box["steps"]:
            assert short[k] in out


def test_box_one_is_define_or_find_not_one_click():
    """PLANT (Stefan): 'Nothing else is needed to start' was false."""
    out = how_it_works_html({})
    first = out.split("wb-box")[1]
    assert "Nothing else is needed" not in out
    assert "existing" in first and "new one" in first and "Create page" in first


def test_numbers_come_from_settings_and_unbuilt_steps_say_so():
    out = how_it_works_html({}, {"target_score": 77, "max_rounds": 5})
    assert "77" in out and "5 rounds" in out
    lane = out.split("wb-loop")[1]
    assert "6 Variants · 7 Personalise (not built yet)" in lane


@pytest.mark.parametrize("pages,shown", [([], False),
                                         ([{"url": "https://x.test/", "fields": ["a"]}], True)])
def test_hand_saved_sentence_only_when_pages_need_it(pages, shown):
    """Control 2026-12-02: the sentence is true only while hand_saved_pages is non-empty."""
    out = how_it_works_html({}, sources={"hand_saved_pages": pages})
    assert ("saved by hand" in out) is shown


def test_track_lane_says_what_is_real():
    """Phase 7+8 merged: tracking and A/B on simulated visitors, fixed winner rule."""
    lane = how_it_works_html({}).split("wb-loop")[1]
    assert "8 Track" in lane and "simulated visitors" in lane and "fixed" in lane
    assert "8 Track (not built yet)" not in lane


def test_built_flags_match_the_code():
    """A step marked built has its code; a step whose code is missing is not built."""
    from pathlib import Path
    from app.workflow import load_steps
    root = Path(__file__).parent.parent
    code = {"research": "pipeline/fetch.py", "facts": "pipeline/fact_decide.py",
            "seo": "pipeline/keywords/service.py", "write": "pipeline/build/loop.py",
            "tracking": "pipeline/experiments/analyse.py"}
    for s in load_steps():
        if s["key"] in code:
            assert s["built"] == (root / code[s["key"]]).exists(), s["key"]
    built = {s["key"]: s["built"] for s in load_steps()}
    assert built["variants"] is False and built["interact"] is False   # section-reorder stand-in only


def test_diagram_shows_exceptions_logging_and_the_loop():
    out = how_it_works_html({})
    assert "Exceptions go to the user" in out and "logged with its reason" in out
    assert "overrule" in out and "Learning loop" in out
    assert "Stefan" not in out


def test_diagram_names_the_models_from_config():
    out = how_it_works_html({"writer": "sonnet-x", "judge": "opus-y", "extractor": "s-z"})
    assert "sonnet-x" in out and "opus-y" in out and "s-z" in out


# ---- navigation from the URL (review 2026-12-02) ----

from app.theme import resolve_nav  # noqa: E402

KEYS = {"pages", "workspace", "how"}
STEPS = {"facts", "seo"}


def test_sidebar_link_keeps_page_and_open_step():
    n = resolve_nav({"screen": "workspace", "page": "x", "step": "seo"}, KEYS, STEPS)
    assert n == {"screen": "workspace", "page": "x", "open_step": "seo", "pid": None, "key": None,
                 "ask": None, "programme": None, "parent": None}


def test_chip_link_without_screen_opens_workspace_and_closing_chip_closes():
    assert resolve_nav({"page": "x", "step": "facts"}, KEYS, STEPS)["screen"] == "workspace"
    assert resolve_nav({"page": "x"}, KEYS, STEPS)["open_step"] is None


@pytest.mark.parametrize("qp", [{}, {"screen": "<junk>"}, {"step": "nope"}])
def test_plant_junk_url_falls_back_safely(qp):
    n = resolve_nav(qp, KEYS, STEPS)
    assert n["screen"] == "pages" and n["open_step"] is None


def test_nav_link_to_workspace_carries_the_open_step():
    out = nav_html(SCREENS, "workspace", "x", open_step="seo")
    assert "?screen=workspace&amp;page=x&amp;step=seo'" in out
    assert "?screen=how&amp;page=x'" in out


def test_no_hard_coded_colour_in_app_main():
    """Every colour comes from the tokens (app/theme.py), never from app/main.py."""
    from pathlib import Path
    src = (Path(__file__).parent.parent / "app" / "main.py").read_text(encoding="utf-8")
    assert not re.findall(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?\b(?![\w-])", src.replace("# noqa", ""))


# ---- sidebar always there (bug, Stefan 2026-12-02: stuck on Page workspace) ----

def test_plant_screen_that_raises_still_has_the_sidebar():
    from app.theme import render_with_nav
    drawn = []

    def boom():
        raise RuntimeError("screen crashed")

    with pytest.raises(RuntimeError):
        render_with_nav(lambda: drawn.append(1), boom)
    assert len(drawn) >= 1


def test_sidebar_is_drawn_before_the_screen_runs():
    """A screen that blocks (a live log) must find the links already on the page."""
    from app.theme import render_with_nav
    order = []
    render_with_nav(lambda: order.append("nav"), lambda: order.append("screen"))
    assert order[0] == "nav" and order[-1] == "nav" and "screen" in order


def test_plant_page_link_keeps_which_page():
    """PLANT (review 2026-12-02): ?pid= from an Overview row was dropped; the workspace opened
    the programme with no sign of the page."""
    n = resolve_nav({"screen": "workspace", "page": "x", "pid": "x__sm__fs"}, KEYS, STEPS)
    assert n["pid"] == "x__sm__fs"
    n = resolve_nav({"screen": "workspace", "page": "x", "key": "study_model:fs"}, KEYS, STEPS)
    assert n["pid"] is None and n["key"] == "study_model:fs"
    assert resolve_nav({"page": "x"}, KEYS, STEPS)["pid"] is None


# ---- design system audit (the user 2026-12-02: "very basic things are not considered") ----

def _lum(hexv):
    h = hexv.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    ch = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    ch = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def _ratio(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_plant_small_grey_text_is_readable_on_every_card_colour():
    """PLANT: muted text on the grey and red cards fell below WCAG 4.5:1."""
    from app.theme import load_tokens, workbench_css
    t = load_tokens()
    css = workbench_css(t)
    import re
    muted = re.search(r"--wb-muted:([^;]+);", css).group(1)
    for bg in ("bg", "gray-50", "error-light", "accent-light", "success-light"):
        assert _ratio(muted, t[bg]) >= 4.5, (bg, muted, t[bg])


def test_plant_font_sizes_follow_the_iu_type_scale():
    """PLANT: 11, 13, 15 and 22 px sat off the IU scale (12, 14, 16, 18, 20, 24, 30, 36)."""
    import re
    from app.theme import RULES
    sizes = {int(x) for x in re.findall(r"(?<![\d.])(\d+)px", " ".join(
        re.findall(r"font(?:-size)?:[^;}]*", RULES)))}
    assert sizes <= {12, 14, 16, 18, 20, 24, 30, 36}, sizes - {12, 14, 16, 18, 20, 24, 30, 36}


def test_plant_keyboard_focus_is_visible():
    from app.theme import RULES
    assert ":focus-visible" in RULES and "outline:2px solid var(--wb-text)" in RULES


def test_plant_button_labels_are_never_cut():
    """PLANT (screenshot 2026-12-02): 'CLOSE AS KNO…' was truncated."""
    from app.theme import RULES
    assert "text-overflow:clip" in RULES and "white-space:normal" in RULES
    assert "white-space:nowrap}" not in RULES.split("[data-testid=stBaseButton-primary]{")[1].split("}")[0] + "}"


def test_link_buttons_look_like_the_other_buttons():
    from app.theme import RULES
    assert "stBaseLinkButton-secondary" in RULES
