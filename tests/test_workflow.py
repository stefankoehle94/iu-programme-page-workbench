"""app.workflow: steps, page progress, adding a programme to the YAML."""
import json

import pytest
import yaml

from app.workflow import add_programme, load_steps, page_progress
from pipeline.fetch import write_snapshot

KEYS = ["define", "research", "facts", "seo", "write"]
SOURCES_CFG = {"tiers": {"1": {"domains": ["www.ok.test"]}}, "blocked": {"domains": []}}
PROG = {"slug": "x", "name": "X-Kurs"}
HTML = "<html><body><p>Hallo</p></body></html>"


def steps(built=()):
    return [{"id": i + 1, "key": k, "name": k, "phase": "1", "built": k in built}
            for i, k in enumerate(KEYS)]


def snap(tmp_path, url, slug, role="hub"):
    return write_snapshot(tmp_path / "src", url, HTML, "2026-12-01T00:00:00Z", 1,
                          {"programme": slug, "role": role})


def progress(tmp_path, built=("define", "research", "facts", "write")):
    return page_progress(PROG, steps(built), tmp_path / "src", tmp_path / "facts", tmp_path / "pages")


# ---------- steps ----------

def test_load_steps_real_file():
    s = load_steps()
    assert [x["id"] for x in s] == list(range(1, 6))
    assert [x["key"] for x in s] == KEYS
    assert all(x["name"] and x["phase"] and isinstance(x["built"], bool) for x in s)


# ---------- progress ----------

def test_progress_shape(tmp_path):
    p = progress(tmp_path)
    assert (p["slug"], p["name"]) == ("x", "X-Kurs")
    assert list(p["steps"]) == KEYS


def test_progress_define_done_and_missing_name(tmp_path):
    assert progress(tmp_path)["steps"]["define"] == "done"
    p = page_progress({"slug": "x", "name": ""}, steps(("define",)), tmp_path, tmp_path, tmp_path)
    assert p["steps"]["define"] != "done"


def test_progress_research_todo_done_failed(tmp_path):
    assert progress(tmp_path)["steps"]["research"] == "todo"
    d = snap(tmp_path, "https://www.ok.test/a/x/", "x")
    assert progress(tmp_path)["steps"]["research"] == "done"
    (d / "text.txt").unlink()
    assert progress(tmp_path)["steps"]["research"] == "failed"


def test_progress_plant_other_programme_snapshot_not_counted(tmp_path):
    """PLANT: a snapshot of another programme must not count as research for x."""
    snap(tmp_path, "https://www.ok.test/a/other/", "other")
    assert progress(tmp_path)["steps"]["research"] == "todo"


def test_progress_plant_other_programme_broken_not_counted(tmp_path):
    """PLANT: a broken snapshot of another programme must not make x failed."""
    d = snap(tmp_path, "https://www.ok.test/a/other/", "other")
    (d / "text.txt").unlink()
    snap(tmp_path, "https://www.ok.test/a/x/", "x")
    assert progress(tmp_path)["steps"]["research"] == "done"


def test_progress_facts_and_write(tmp_path):
    assert progress(tmp_path)["steps"]["facts"] == "todo"
    assert progress(tmp_path)["steps"]["write"] == "todo"
    (tmp_path / "facts").mkdir()
    (tmp_path / "facts" / "x.json").write_text(json.dumps({"facts": []}))
    (tmp_path / "pages" / "x").mkdir(parents=True)
    (tmp_path / "pages" / "x" / "default.html").write_text("<html></html>")
    s = progress(tmp_path)["steps"]
    assert s["facts"] == "done" and s["write"] == "done"


def test_progress_not_built(tmp_path):
    s = progress(tmp_path, built=("define", "research"))["steps"]
    assert s["facts"] == "not_built" and s["write"] == "not_built"
    assert s["seo"] == "not_built"


def test_progress_other_steps_todo_when_built(tmp_path):
    assert progress(tmp_path, built=KEYS)["steps"]["seo"] == "todo"


# ---------- add_programme ----------

CONFIG = "# keep me\nprogrammes:\n  - slug: old\n    name: Old\n    degree: B.A.\n    hub_url: https://www.ok.test/old/\n"


@pytest.fixture
def cfg(tmp_path):
    p = tmp_path / "programmes.yaml"
    p.write_text(CONFIG, encoding="utf-8")
    return p


def add(cfg, slug="x", name="X-Kurs", url="https://www.ok.test/x/"):
    return add_programme(cfg, slug, name, "B.A.", url, SOURCES_CFG)


def test_add_ok_keeps_comment_and_lists_slug(cfg):
    rec = add(cfg)
    assert rec["slug"] == "x"
    assert "# keep me" in cfg.read_text(encoding="utf-8")
    slugs = [p["slug"] for p in yaml.safe_load(cfg.read_text(encoding="utf-8"))["programmes"]]
    assert slugs == ["old", "x"]


def test_add_empty_hub_url_allowed(cfg):
    add(cfg, url="")
    assert "x" in cfg.read_text(encoding="utf-8")


@pytest.mark.parametrize("kwargs", [
    {"slug": "Bad Slug"},                       # PLANT: bad slug
    {"slug": "old"},                            # PLANT: duplicate slug
    {"name": ""},                               # PLANT: empty name
    {"url": "https://evil.test/x/"},            # PLANT: host not allowed
    {"url": "http://www.ok.test/x/"},           # PLANT: not https
])
def test_add_plant_rejected_file_unchanged(cfg, kwargs):
    """PLANT: bad slug, duplicate slug, empty name, blocked host, http URL."""
    with pytest.raises(ValueError):
        add(cfg, **kwargs)
    assert cfg.read_text(encoding="utf-8") == CONFIG


def test_plant_slug_with_newline_rejected(cfg):
    """PLANT: 'x\\n' must not pass the slug rule."""
    with pytest.raises(ValueError):
        add(cfg, slug="x\n")
    assert cfg.read_text(encoding="utf-8") == CONFIG


def test_plant_programmes_not_last_block(tmp_path):
    """PLANT: if another block follows programmes:, refuse instead of corrupting the file."""
    p = tmp_path / "p.yaml"
    text = CONFIG + "other:\n  - a\n"
    p.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        add(p)
    assert p.read_text(encoding="utf-8") == text


def test_every_step_has_one_word_label_and_hover_text():
    """Overview table: one-word header per step, full explanation on hover (Stefan, 2026-12-02)."""
    from app.workflow import load_steps
    for s in load_steps():
        assert s.get("short") and " " not in s["short"].strip(), s
        assert len(s.get("hint", "")) > 20, s


# ---- progress strip (approved mockup 2026-12-02) ----

def _strip(status, lines, exceptions=()):
    from app.workflow import load_steps, progress_strip_html
    return progress_strip_html("soziale-arbeit", load_steps(), status, lines, set(exceptions))


def test_strip_has_8_clickable_chips():
    from app.workflow import load_steps
    steps = load_steps()
    html = _strip({s["key"]: "done" for s in steps}, {})
    for s in steps:
        assert f"?page=soziale-arbeit&amp;step={s['key']}" in html or \
               f"?page=soziale-arbeit&step={s['key']}" in html
        assert s["short"] in html


def test_strip_marks_exception_step_amber():
    from app.workflow import load_steps
    steps = load_steps()
    html = _strip({s["key"]: "done" for s in steps}, {}, exceptions={"facts"})
    chip = html.split("step=facts")[1].split("</a>")[0]
    assert "wb-exc" in chip


def test_strip_shows_one_line_per_step_and_dashed_unbuilt():
    from app.workflow import load_steps
    steps = load_steps()
    status = {s["key"]: ("not_built" if s["key"] == "seo" else "done") for s in steps}
    html = _strip(status, {"facts": "57 accepted · 2 gaps"})
    assert "57 accepted · 2 gaps" in html
    assert "wb-nb" in html.split("step=seo")[1].split("</a>")[0]


def test_strip_escapes_text():
    from app.workflow import load_steps
    html = _strip({s["key"]: "done" for s in load_steps()}, {"facts": "<script>x</script>"})
    assert "<script>x" not in html


def test_strip_marks_the_open_step():
    from app.workflow import load_steps, progress_strip_html
    steps = load_steps()
    html = progress_strip_html("x", steps, {s["key"]: "done" for s in steps}, {}, set(),
                               open_step="facts")
    chip = html.split("wb-open'")[1].split("</a>")[0]       # the one open chip
    assert "Facts" in chip
    assert html.count("wb-open'") == 1


def test_open_chip_links_to_close_the_others_to_open():
    """Review 2026-12-02: each chip click is a full page load (new app session), so the
    open/closed state lives in the link itself: the open chip's link closes it."""
    from app.workflow import load_steps, progress_strip_html
    steps = load_steps()
    html = progress_strip_html("x", steps, {s["key"]: "done" for s in steps}, {}, set(),
                               open_step="facts")
    facts_chip = html.split("wb-open'")[0].rsplit("<a ", 1)[1]
    assert "step=facts" not in facts_chip and "step='" not in facts_chip   # closes
    assert "?page=x&amp;step=seo'" in html                                  # others open


def test_open_step_param_is_validated():
    """PLANT: a junk ?step= value opens nothing."""
    from app.workflow import load_steps, open_step_from_param
    steps = load_steps()
    assert open_step_from_param("facts", steps) == "facts"
    assert open_step_from_param("", steps) is None
    assert open_step_from_param("<script>", steps) is None

def test_seo_step_done_when_keyword_research_wrote_its_file(tmp_path):
    """Review 2026-12-02: the strip read the legacy config/keywords.yaml and said
    'No keywords yet' although keyword research had picked 16."""
    import json
    from app.workflow import load_steps, page_progress
    kw = tmp_path / "kw"
    kw.mkdir()
    prog = {"slug": "x", "name": "X"}
    steps = load_steps()
    before = page_progress(prog, steps, tmp_path, tmp_path, tmp_path, keywords_dir=kw)
    (kw / "x.json").write_text(json.dumps({"keywords": [{"keyword": "x studieren"}]}))
    after = page_progress(prog, steps, tmp_path, tmp_path, tmp_path, keywords_dir=kw)
    assert before["steps"]["seo"] == "todo" and after["steps"]["seo"] == "done"


def test_track_line_counts_simulated_ab_tests(tmp_path):
    """Step 8 is built (Phase 7+8): its chip says how many A/B tests ran, and that they are
    simulated, never a blank line."""
    import json
    from app.workflow import track_line
    cfg = {"experiments": [{"id": "t1", "slug": "x"}, {"id": "t2", "slug": "x"},
                           {"id": "t9", "slug": "other"}]}
    assert track_line("x", cfg, tmp_path) == "No A/B test run yet"
    (tmp_path / "t1").mkdir()
    (tmp_path / "t1" / "result.json").write_text(json.dumps(
        {"simulated": True, "decision": {"winner": "control"}}), encoding="utf-8")
    assert track_line("x", cfg, tmp_path) == "1 of 2 A/B tests run (simulated)"
    assert track_line("none", cfg, tmp_path) == "No A/B test planned"


def test_research_line_counts_shared_sources():
    from app.workflow import research_line
    sources = [{"programme": "x", "role": "hub"}, {"programme": "x", "role": "model"},
               {"programme": None, "role": "iu_wide"}, {"programme": None, "role": "independent",
                                                         "for_programme": None},
               {"programme": None, "role": "independent", "for_programme": "other"},
               {"programme": "other", "role": "hub"}]
    assert research_line("x", sources) == "2 own pages + 2 shared"


def test_reset_workflow_has_steps_1_to_5_only():
    """Reset 2026-12-02 (approved deletion list): Variants, Personalise and Track are gone."""
    from app.workflow import how_it_works_html
    assert [s["key"] for s in load_steps()] == ["define", "research", "facts", "seo", "write"]
    html = how_it_works_html({}, {"target_score": 80, "max_rounds": 3}, {})
    for word in ("Variants", "Personalise", "Track", "Learning loop"):
        assert word not in html
