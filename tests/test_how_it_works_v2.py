"""How it works v2 (the user 2026-12-06): the removable case block, the agent table, the evals
per create step, the left-to-right pictures, the checks list and the trust list. Behaviour and
drift only, never pinned wording: every named module must exist, every agent and step must be
covered, every number comes from config, and the case doc labels every claim."""
import re
from pathlib import Path

import pytest
import yaml

from app import how_view, loop_view
from pipeline import create, extract
from pipeline.build import agents as build_agents
from pipeline.build import fix_loop
from pipeline.util import load_yaml
from tests.test_sixth_programme import root  # noqa: F401
from tests.test_how_view import _run, _text, _doc_sections

ROOT = Path(__file__).resolve().parents[1]
BUILD = load_yaml(ROOT / "config" / "build.yaml")
MODELS = load_yaml(ROOT / "config" / "models.yaml")
SETTINGS = load_yaml(ROOT / "config" / "settings.yaml")
LABELS = ("[built]", "[being built]", "[planned]", "[given]")
PATH = re.compile(r"\b((?:docs|config|pipeline|app|tests|transcripts)/[\w./-]*\w|LEARNINGS\.md)")


def _exists(path: str) -> bool:
    return (ROOT / path).exists()


# ---- the agent table is complete and sourced ----

def test_every_agent_has_job_why_evals_and_a_failure_line():
    keys = set(loop_view.AGENT_NODE)
    for table in (loop_view.AGENT_JOB, loop_view.AGENT_WHY, loop_view.AGENT_EVALS, loop_view.AGENT_FAILS):
        assert set(table) == keys
    for row in how_view.agent_rows(MODELS["agents"]):
        assert row["job"] != how_view.NR and row["why"] != how_view.NR, row["agent"]
        assert row["evals"] and row["failure"] != how_view.NR and row["failure_in"], row["agent"]


def missing_paths(rows) -> list[str]:
    """Every module or file an agent row names (evals and failure handler) that does not exist."""
    return [p for r in rows for p in [*(p for _, p in r["evals"]), r["failure_in"]] if not _exists(p)]


def test_every_module_an_agent_row_names_exists():
    assert missing_paths(how_view.agent_rows(MODELS["agents"])) == []


def test_plant_a_renamed_eval_module_is_caught(monkeypatch):
    monkeypatch.setitem(loop_view.AGENT_EVALS, "judge", [("x", "pipeline/build/gone.py")])
    assert missing_paths(how_view.agent_rows(MODELS["agents"])) == ["pipeline/build/gone.py"]


def test_the_agent_table_has_one_row_per_agent_with_the_failure_file():
    rows = how_view.agent_table(how_view.agent_rows(MODELS["agents"]))
    assert [r[how_view.AGENT_COLUMNS[0]] for r in rows] == [loop_view.AGENT_PLAIN[a] for a in loop_view.AGENT_NODE]
    assert all(set(r) == set(how_view.AGENT_COLUMNS) for r in rows)
    for r, src in zip(rows, how_view.agent_rows(MODELS["agents"])):
        assert src["failure_in"] in r["When it fails"]


def test_the_agent_without_its_own_eval_says_so():
    fresh = {r["agent"]: r for r in how_view.agent_rows(MODELS["agents"])}["fresh_check"]
    assert "no test of its own" in fresh["evals"][0][0]


def test_failure_lines_read_the_real_pauses(monkeypatch):
    monkeypatch.setattr(build_agents, "RETRY_PAUSE_S", 77)
    monkeypatch.setattr(extract, "PAUSE_S", 55)
    rows = {r["agent"]: r["failure"] for r in how_view.agent_rows(MODELS["agents"])}
    assert "77 s" in rows["writer"] and "55 s" in rows["extractor"]


def test_extractor_waits_the_published_pause(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "PAUSE_S", 5)
    assert extract.Extractor(lambda **k: None, "m", tmp_path).pause_s == 5


def test_agents_retry_once_then_raise_like_the_table_says(monkeypatch):
    """The table says one retry, then the build ends: the code does exactly that."""
    monkeypatch.setattr(build_agents.time, "sleep", lambda s: None)
    calls = []

    def runner(**kw):
        calls.append(1)
        return None
    with pytest.raises(build_agents.AnswerError):
        build_agents.write(runner, "m", {})
    assert len(calls) == 2


# ---- evals per create step ----

def _steps_without_evals():
    return [s for s in create.STEP_ORDER if not loop_view.STEP_EVALS.get(s)]


def test_every_create_step_has_evals_and_every_path_exists():
    assert _steps_without_evals() == []
    for label, evals in how_view.step_eval_rows():
        assert evals, label
        for name, what, path, when in evals:
            assert name and what and _exists(path), (label, name)
            assert when in loop_view.WHEN or when.startswith("when "), (label, when)


def test_plant_a_new_step_without_evals_is_caught(monkeypatch):
    monkeypatch.setattr(create, "STEP_ORDER", (*create.STEP_ORDER, "zzz"))
    assert _steps_without_evals() == ["zzz"]


def test_each_step_node_lists_its_evals_and_its_gate():
    dot = loop_view.overview_dot(None)
    labels = {k: loop_view.GATE_PLAIN.get(v, v) for k, v in SETTINGS["step_gates"]["labels"].items()}
    for step in create.STEP_ORDER:
        line = next(x for x in dot.splitlines() if x.strip().startswith(f'"step:{step}" ['))
        assert all(e[0].split()[0] in line for e in loop_view.STEP_EVALS[step]), step
        if step in labels:
            assert labels[step] in re.sub(r"(\\n)+\s*", " ", line)


def test_plant_an_eval_changes_the_picture(monkeypatch):
    monkeypatch.setitem(loop_view.STEP_EVALS, "images", [("PLANTEDEVAL", "x", "app/main.py", "x")])
    assert "PLANTEDEVAL" in loop_view.overview_dot(None)


# ---- the loop picture: only real moves, left to right ----

def _pairs(dot):
    return [(a, b) for a, b, _ in re.findall(r'"([^"]+)" -> "([^"]+)"(?: \[([^\]]*)\])?', dot)]


def undrawn_moves(edges, drawn) -> list:
    """Moves of the loop that are neither drawn nor merged into a drawn arrow."""
    moves = [(a, b) for a, b, _ in edges if a != "start"]
    return [m for m in moves if m not in drawn and loop_view.MERGED.get(m) not in drawn]


def invented_arrows(edges, drawn) -> list:
    """Drawn arrows that are neither a move of the loop nor the target of a merge."""
    moves = {(a, b) for a, b, _ in edges}
    return [d for d in drawn if d not in moves and d not in loop_view.MERGED.values()
            and d != ("done", "open")]


def test_loop_picture_draws_or_merges_every_move_and_invents_none():
    drawn = _pairs(loop_view.loop_dot(None))
    assert undrawn_moves(fix_loop.LOOP_EDGES, drawn) == []
    assert invented_arrows(fix_loop.LOOP_EDGES, drawn) == []
    assert len(drawn) == len(set(drawn)) < len(fix_loop.LOOP_EDGES)       # merged: fewer arrows


def test_plant_a_new_move_must_be_drawn_or_merged(monkeypatch):
    edges = (*fix_loop.LOOP_EDGES, ("write", "keep_best", "x"))
    assert undrawn_moves(edges, _pairs(loop_view.loop_dot(None))) == [("write", "keep_best")]
    drawn = [*_pairs(loop_view.loop_dot(None)), ("write", "guard")]
    assert invented_arrows(fix_loop.LOOP_EDGES, drawn) == [("write", "guard")]


def test_every_merge_names_a_real_move_and_a_drawn_arrow():
    moves = {(a, b) for a, b, _ in fix_loop.LOOP_EDGES}
    drawn = _pairs(loop_view.loop_dot(None))
    for src, target in loop_view.MERGED.items():
        assert src in moves and target in drawn


def test_loop_picture_reads_left_to_right_with_short_labels_and_the_bold_cycle():
    dot = loop_view.loop_dot(None)
    assert "rankdir=LR" in dot and "invis" not in dot
    for line in dot.splitlines():
        m = re.search(r'-> "[^"]+" \[label="([^"]*)"', line)
        if m:
            assert len(m.group(1).split()) <= 4, m.group(1)
    for a, b in loop_view.LOOP_CYCLE:
        assert next(x for x in dot.splitlines() if f'"{a}" -> "{b}"' in x).count("penwidth") == 1


def test_layout_hints_name_only_real_nodes():
    assert set(loop_view.LOOP_BRANCHES) <= set(fix_loop.LOOP_STEPS)
    assert {tuple(e) for e in loop_view.LOOP_CYCLE} <= {(a, b) for a, b, _ in fix_loop.LOOP_EDGES}


def test_nodes_stay_narrow_so_the_pictures_fit_the_column():
    for dot in (loop_view.loop_dot(None), loop_view.overview_dot(None)):
        for line in dot.splitlines():
            m = re.match(r'\s+"[^"]+" \[label="([^"]*)"', line)
            if m:
                assert max(len(x) for x in m.group(1).split("\\n")) <= 30, m.group(1)


# ---- the checks list ----

WHY = load_yaml(ROOT / "config" / "check_why.yaml")


def why_problems(checks: dict, why: dict) -> list[str]:
    """Visible rows without a why, and why keys that are no visible row."""
    visible = {k for k, r in checks.items() if not r.get("hidden_unless_fail")}
    return [f"missing: {k}" for k in sorted(visible - set(why))] + \
           [f"orphan: {k}" for k in sorted(set(why) - visible)]


def test_every_visible_check_has_a_why_and_no_why_is_orphaned():
    assert why_problems(BUILD["checks"], WHY) == []
    assert why_problems({"a": {}, "b": {"hidden_unless_fail": True}}, {"b": "x", "c": "y"}) == \
        ["missing: a", "orphan: b", "orphan: c"]


def test_every_why_names_files_that_exist_and_no_relative_words():
    for key, text in WHY.items():
        assert str(text).strip(), key
        assert all(_exists(p) for p in PATH.findall(text)), key
        assert not re.search(r"\b(above|below)\b", text), key


def test_the_why_texts_are_not_in_the_gated_build_yaml():
    from pipeline.build import prompt_gate
    assert "config/build.yaml" in prompt_gate.GATED
    assert not any("why" in r for r in BUILD["checks"].values())


def test_checks_are_grouped_by_the_tier_the_loop_ranks_them_in():
    groups, hidden = how_view.check_rows(BUILD)
    assert [t for t, _ in groups] == [t for t in BUILD["loop"]["tiers"] if t in {g for g, _ in groups}]
    shown = {r["name"] for _, rows in groups for r in rows}
    visible = {how_view.PLAIN_CHECK_NAMES.get(k, r["label"]) for k, r in BUILD["checks"].items()
               if not r.get("hidden_unless_fail")}
    assert shown == visible
    assert hidden == sum(1 for r in BUILD["checks"].values() if r.get("hidden_unless_fail"))
    assert all(r["why"] != how_view.NR for _, rows in groups for r in rows)


def test_plant_a_row_takes_the_highest_tier_among_its_checks():
    cfg = {"loop": {"tiers": ["hard_gate", "seo"], "default_tier": "seo",
                    "checks": {"a": {"tier": "seo"}, "b": {"tier": "hard_gate"}}},
           "checks": {"r": {"label": "R", "members": ["a", "b"], "ui_line": "u"},
                      "h": {"label": "H", "members": ["a"], "hidden_unless_fail": True}}}
    groups, hidden = how_view.check_rows(cfg, {"r": "w"})
    assert groups == [("hard_gate", [{"name": "R", "what": "u", "why": "w"}])] and hidden == 1


def test_a_check_without_a_why_says_not_recorded():
    cfg = {"loop": {"tiers": ["seo"], "checks": {}}, "checks": {"r": {"label": "R", "members": ["r"]}}}
    assert how_view.check_rows(cfg, {})[0][0][1][0]["why"] == how_view.NR


# ---- why you can trust it ----

def test_every_trust_line_names_modules_that_exist():
    rows = how_view.trust_rows(BUILD, MODELS)
    assert rows and all(mods for _, mods in rows)
    for _text_, mods in rows:
        assert all(_exists(m) for m in mods), mods


def test_trust_numbers_come_from_config():
    settings = {"evals": {"gate_on_change": True, "judge_min_pass_rate": 0.77},
                "chat_evals": {"pass_rate": 0.66}}
    text = " ".join(t for t, _ in how_view.trust_rows(
        BUILD, MODELS, settings, {"min_precision": 0.55, "min_recall": 0.44}))
    for n in ("77 %", "66 %", "55 %", "44 %"):
        assert n in text
    off = " ".join(t for t, _ in how_view.trust_rows(BUILD, MODELS, {"evals": {"gate_on_change": False}}))
    assert "switched off" in off


def test_the_check_eval_count_is_the_catalogue_size():
    text = " ".join(t for t, _ in how_view.trust_rows(BUILD, MODELS))
    assert f"each of the {len(BUILD['checks'])} checks" in text


# ---- the case block can be removed ----

def test_case_block_switch_reads_settings():
    assert SETTINGS["how_it_works"]["case_block"] is True
    assert how_view.case_block_enabled({"how_it_works": {"case_block": False}}) is False
    assert how_view.case_block_enabled({"how_it_works": {"case_block": True}}) is True
    assert how_view.case_block_enabled({}) is True and how_view.case_block_enabled(None) is True
    for odd in ("false", "no", 0, None):          # only a real false hides the block
        assert how_view.case_block_enabled({"how_it_works": {"case_block": odd}}) is True, odd


def _with_case_block(monkeypatch, on: bool):
    import pipeline.util as u
    real = u.load_yaml

    def patched(path, *a, **k):
        data = real(path, *a, **k)
        if Path(path).name == "settings.yaml" and isinstance(data, dict):
            data = {**data, "how_it_works": {"case_block": on}}
        return data
    monkeypatch.setattr(u, "load_yaml", patched)


def test_screen_shows_the_case_block_when_on_and_all_of_it_goes_when_off(root, monkeypatch):  # noqa: F811
    _with_case_block(monkeypatch, True)
    on = _text(_run(screen="how"))
    assert how_view.case_slides()[0][0] in on
    _with_case_block(monkeypatch, False)
    off = _text(_run(screen="how"))
    assert how_view.case_slides()[0][0] not in off and not any(h in off for h in _doc_sections())
    assert how_view.INPUT_TITLE in off and "Why you can trust it" in off


def test_screen_shows_checks_agents_and_evals(root):  # noqa: F811
    text = _text(_run(screen="how"))
    groups, _ = how_view.check_rows(BUILD)
    for tier, rows in groups:
        assert how_view.tier_name(tier) in text
        assert all(how_view._md(r["name"]) in text and how_view._md(r["why"]) in text for r in rows)
    for label, evals in how_view.step_eval_rows():
        assert how_view._md(label) in text and all(how_view._md(e[2]) in text and how_view._md(e[3]) in text for e in evals)
    for _, mods in how_view.trust_rows(BUILD, MODELS):
        assert all(how_view._md(m) in text for m in mods)


# ---- the case doc: every claim labelled, every named file real ----

def _doc():
    return (ROOT / "docs" / "case_slides.md").read_text("utf-8")


def items_of(body: str) -> list[str]:
    """The list items of one section body, an item with its indented continuation lines."""
    items, cur = [], None
    for line in body.splitlines():
        if re.match(r"^(- |\d+\. )", line):
            cur = [line]
            items.append(cur)
        elif cur is not None and (line.startswith("  ") or not line.strip()):
            cur.append(line)
        elif cur is not None:
            cur = None
    return ["\n".join(i) for i in items]


MAX_BULLETS = 4                       # per slide, top level (sub-bullets are free)


def claim_items(sections) -> list[tuple[str, str]]:
    return [(h, it) for h, body in sections for it in items_of(body)]


def unlabelled_items(sections) -> list[str]:
    """Claims without one of the four labels."""
    return [it for _, it in claim_items(sections) if not any(lab in it for lab in LABELS)]


def unplanned_items(sections) -> list[str]:
    """[planned] claims that name no file that exists."""
    return [it for _, it in claim_items(sections)
            if "[planned]" in it and not any(_exists(p) for p in PATH.findall(it))]


def _sections():
    return [(t, b) for t, b, _ in how_view.case_slides()]


def _slide(start: str) -> str:
    """A slide's body by the start of its title (slides move; titles say what they hold)."""
    return next(b for t, b in _sections() if t.startswith(start))


def test_every_claim_in_the_case_doc_carries_a_label():
    assert len({h for h, _ in claim_items(_sections())}) == 7
    assert unlabelled_items(_sections()) == []
    assert unlabelled_items([("Slide", "- A claim with no label\n- Another **[built]**")]) \
        == ["- A claim with no label"]


def test_a_planned_claim_names_the_file_that_plans_it():
    assert unplanned_items(_sections()) == []
    assert unplanned_items([("Slide", "- x **[planned]** (docs/nowhere.md)")]) \
        == ["- x **[planned]** (docs/nowhere.md)"]


MAX_LINES = 9                           # per slide, top level and sub-bullets together
BULLET = re.compile(r"^\s*(- |\d+\. )", re.M)


def too_long_slides(sections) -> list[str]:
    """Slides with more than MAX_BULLETS top-level bullets or MAX_LINES bullets in all."""
    return [h for h, body in sections
            if len(items_of(body)) > MAX_BULLETS or len(BULLET.findall(body)) > MAX_LINES]


def unlabelled_sub_bullets(sections) -> list[str]:
    """Sub-bullets with a dash (a claim of their own) that carry no label; numbered ones quote
    their parent."""
    return [ln.strip() for _, body in sections for ln in body.splitlines()
            if re.match(r"^\s+- ", ln) and not any(lab in ln for lab in LABELS)
            and not re.search(r"\[(built|being built|planned|given)\]", ln)]


def test_slides_are_short():
    assert too_long_slides(_sections()) == []
    assert too_long_slides([("S", "\n".join(f"- {i}" for i in range(5)))]) == ["S"]
    assert too_long_slides([("S", "- a\n" + "\n".join(f"  - {i}" for i in range(9)))]) == ["S"]


def test_every_sub_bullet_claim_carries_a_label():
    """A sub-bullet is split across lines in the file: its label may sit on the next line."""
    flat = [(h, re.sub(r"\n\s+(?!- |\d+\. )", " ", b)) for h, b in _sections()]
    assert unlabelled_sub_bullets(flat) == []
    assert unlabelled_sub_bullets([("S", "- a [built]\n  - sub with no label")]) == ["- sub with no label"]


def test_the_check_kinds_slide_follows_the_tiers_of_the_config():
    slide = how_view.slide_text(_slide("What gets checked"))
    names = [how_view.tier_name(t) for t in BUILD["loop"]["tiers"]]
    assert [slide.index(n + ":") for n in names] == sorted(slide.index(n + ":") for n in names)


def test_the_principles_slide_lists_all_five_principles():
    """Reworded in a neutral voice (the user 2026-12-07), so: five numbered principles, the same
    number as in the brief."""
    brief = (ROOT / "docs" / "principles.md").read_text("utf-8")
    principles = re.findall(r"^\d\. (.+)$", brief.split("## Our rules")[0], re.M)
    slide = _slide("Principles")
    assert len(principles) == 5 == len(re.findall(r"^  \d\. ", slide, re.M))


def test_no_slide_mentions_langgraph_or_our_answer():
    text = " ".join(b for _, b in _sections()).lower()
    assert "langgraph" not in text and "our answer" not in text and "my answer" not in text


def test_every_file_the_case_doc_names_exists():
    paths = PATH.findall(_doc())
    assert paths
    for p in paths:
        assert _exists(p), p


def test_every_interest_and_top_fact_has_a_plain_label_and_the_journey_slide_shows_them():
    spec = load_yaml(ROOT / "config" / "personalisation.yaml")
    assert set(spec["interests"]) <= set(how_view.INTEREST_LABELS)
    assert set(SETTINGS["top_facts"]) <= set(how_view.TOP_FACT_LABELS)
    shown = how_view.slide_text(_slide("The visitor's journey"))
    for key in spec["interests"]:
        assert how_view.INTEREST_LABELS[key] in shown, key
    for key in spec["stages"]:
        assert key in shown, key
    assert "{" not in shown and "_" not in shown            # no placeholder or raw config key left


def test_plant_an_interest_without_a_label_shows_its_key(monkeypatch):
    monkeypatch.delitem(how_view.INTEREST_LABELS, "cost")
    assert "cost" in how_view.slide_fill()["interests"]
    spec = load_yaml(ROOT / "config" / "personalisation.yaml")
    assert not set(spec["interests"]) <= set(how_view.INTEREST_LABELS)       # what the test above catches


def test_every_check_shown_has_a_plain_name():
    """How it works shows plain names (config/build.yaml labels stay as they are, it is a gated file)."""
    visible = [k for k, r in BUILD["checks"].items() if not r.get("hidden_unless_fail")]
    loop_checks = list(BUILD["loop"]["checks"])
    assert [k for k in visible + loop_checks if k not in how_view.PLAIN_CHECK_NAMES] == []
    assert [k for k in how_view.PLAIN_CHECK_WHAT if k not in visible] == []
