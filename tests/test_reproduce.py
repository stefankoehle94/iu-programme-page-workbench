"""Phase 10 reproducibility check: run twice, the second run changes nothing except the
timestamps and time-derived ids listed in config/reproduce.yaml."""
import json

from pipeline.reproduce import check, diff_states, load_config, state

CFG = {"watch": ["data/x/*.json", "data/x/*.jsonl", "data/x/*.html"],
       "ignore_keys": ["at", "id"]}


def write(root, name, text):
    p = root / "data" / "x" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_only_timestamps_changed_is_reproducible(tmp_path):
    write(tmp_path, "a.json", json.dumps({"v": 1, "at": "t1", "n": {"at": "t1", "id": "d_1"}}))
    s1 = state(tmp_path, CFG)
    write(tmp_path, "a.json", json.dumps({"n": {"id": "d_2", "at": "t2"}, "at": "t2", "v": 1}))
    assert diff_states(s1, state(tmp_path, CFG)) == []


def test_plant_changed_value_is_named_with_its_path(tmp_path):
    write(tmp_path, "a.json", json.dumps({"facts": [{"value": "199 €"}]}))
    s1 = state(tmp_path, CFG)
    write(tmp_path, "a.json", json.dumps({"facts": [{"value": "235 €"}]}))
    d = diff_states(s1, state(tmp_path, CFG))
    assert len(d) == 1 and "data/x/a.json" in d[0] and "facts[0].value" in d[0]


def test_plant_new_and_removed_files_are_named(tmp_path):
    write(tmp_path, "a.json", "{}")
    s1 = state(tmp_path, CFG)
    (tmp_path / "data" / "x" / "a.json").unlink()
    write(tmp_path, "b.html", "<p>x</p>")
    d = diff_states(s1, state(tmp_path, CFG))
    assert any("added" in x and "b.html" in x for x in d)
    assert any("removed" in x and "a.json" in x for x in d)


def test_plant_extra_decision_line_is_a_change(tmp_path):
    """A second run that appends a new decision is not reproducible (the log grows)."""
    line = json.dumps({"subject": "s", "action": "accept", "at": "t1", "id": "d_1"})
    write(tmp_path, "d.jsonl", line + "\n")
    s1 = state(tmp_path, CFG)
    write(tmp_path, "d.jsonl", line + "\n" + line.replace("t1", "t2") + "\n")
    d = diff_states(s1, state(tmp_path, CFG))
    assert d and "d.jsonl" in d[0] and "lines" in d[0]


def test_plant_html_change_is_named(tmp_path):
    write(tmp_path, "p.html", "<p>Preis 199 €</p>")
    s1 = state(tmp_path, CFG)
    write(tmp_path, "p.html", "<p>Preis 235 €</p>")
    assert diff_states(s1, state(tmp_path, CFG))


def test_check_runs_twice_and_reports(tmp_path):
    runs = []

    def run_once():
        runs.append(1)
        write(tmp_path, "a.json", json.dumps({"v": 1, "at": f"t{len(runs)}"}))

    out = check(tmp_path, CFG, run_once)
    assert len(runs) == 2 and out["reproducible"] is True and out["differences"] == []


def test_check_fails_when_the_second_run_differs(tmp_path):
    """PLANT: a model answer that is not cached changes the page on run 2."""
    runs = []

    def run_once():
        runs.append(1)
        write(tmp_path, "p.html", f"<p>Text {len(runs)}</p>")

    out = check(tmp_path, CFG, run_once)
    assert out["reproducible"] is False and "p.html" in out["differences"][0]


def test_real_config_watches_the_outputs_and_keeps_fetched_at():
    cfg = load_config()
    assert "data/pages/*/*.html" in cfg["watch"] and "data/decisions/*.jsonl" in cfg["watch"]
    assert "fetched_at" not in cfg["ignore_keys"] and "id" not in cfg["ignore_keys"]


# ---- review 2026-12-02 ----

def test_plant_nothing_compared_is_not_run_never_reproducible(tmp_path):
    out = check(tmp_path, CFG, lambda: None)
    assert out["reproducible"] is None and out["files"] == 0 and "not run" in out["note"]


def test_plant_redownloaded_page_is_caught_by_fetched_at(tmp_path):
    cfg = load_config()
    meta = tmp_path / "data" / "sources" / "src_x" / "meta.json"
    meta.parent.mkdir(parents=True)
    meta.write_text(json.dumps({"url": "u", "fetched_at": "t1", "hash": "h"}))
    s1 = state(tmp_path, cfg)
    meta.write_text(json.dumps({"url": "u", "fetched_at": "t2", "hash": "h"}))
    d = diff_states(s1, state(tmp_path, cfg))
    assert d and "fetched_at" in d[0]


def test_plant_changed_fact_id_is_caught(tmp_path):
    """ids are ignored only where they come from a decision's time (the decision log)."""
    cfg = load_config()
    f = tmp_path / "data" / "facts" / "x.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"facts": [{"id": "f_1"}]}))
    s1 = state(tmp_path, cfg)
    f.write_text(json.dumps({"facts": [{"id": "f_2"}]}))
    assert diff_states(s1, state(tmp_path, cfg))


def test_decision_ids_are_ignored_in_the_log_only(tmp_path):
    cfg = load_config()
    f = tmp_path / "data" / "decisions" / "x.jsonl"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"subject": "s", "id": "d_1", "at": "t1"}) + "\n")
    s1 = state(tmp_path, cfg)
    f.write_text(json.dumps({"subject": "s", "id": "d_2", "at": "t2"}) + "\n")
    assert diff_states(s1, state(tmp_path, cfg)) == []


def test_real_config_watches_sources_and_the_model_cache():
    w = load_config()["watch"]
    assert "data/sources/*/meta.json" in w and "data/cache/llm/*/*.json" in w
