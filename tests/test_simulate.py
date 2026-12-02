"""Phase 7: visitor simulator, run file writing and the simulated-data report."""
import json
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from pipeline.tracking.events import append_events, clean_event, load_tracking_config, read_events
from pipeline.tracking.report import summary
from pipeline.tracking.simulate import section_keys, simulate, write_run

ROOT = Path(__file__).resolve().parent.parent
PLANTED = ROOT / "tests" / "planted_errors"
SLUG = "test-prog"
SECTIONS = {"default": ["hero", "cost", "career", "next_step"], "control": []}
FMT = "%Y-%m-%dT%H:%M:%SZ"


@pytest.fixture(scope="module")
def tcfg():
    return load_tracking_config()


@pytest.fixture(scope="module")
def scfg():
    return yaml.safe_load((ROOT / "config" / "simulation.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def events(scfg, tcfg):
    return simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=7, visits=500)


def by_view(events):
    views = {}
    for e in events:
        views.setdefault(e["view_id"], []).append(e)
    return views


def test_section_keys_in_document_order():
    """section_keys returns data-section values in the order they appear."""
    html = '<div data-section="b">x</div><p><section data-section="a"></section></p><i data-section="c"></i>'
    assert section_keys(html) == ["b", "a", "c"]


def test_section_keys_empty_when_none():
    """A page without markers gives an empty list."""
    assert section_keys("<p>hello</p>") == []


def test_every_event_is_simulated_with_run_id(events):
    """Every event says simulated true and carries the run id."""
    assert events
    assert all(e["simulated"] is True and e["run_id"] == f"sim-{SLUG}-seed7" for e in events)


def test_every_event_passes_clean_event(events, tcfg):
    """Re-cleaning each event changes nothing, so only allowed keys are used."""
    for e in events:
        raw = {k: v for k, v in e.items() if k not in ("ts", "simulated", "run_id")}
        if raw["intent"] == "none":
            del raw["intent"]  # the browser sends no intent; clean_event turns that into none
        again = clean_event(raw, tcfg, known_slugs={SLUG}, ts=e["ts"], simulated=True, run_id=e["run_id"])
        assert again == e


def test_same_seed_same_events(scfg, tcfg):
    """The same seed gives an identical list and identical JSON lines."""
    a = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=3, visits=100)
    b = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=3, visits=100)
    assert a == b
    assert [json.dumps(x, sort_keys=True) for x in a] == [json.dumps(x, sort_keys=True) for x in b]


def test_different_seed_different_events(scfg, tcfg):
    """A different seed gives a different list."""
    a = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=3, visits=100)
    b = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=4, visits=100)
    assert a != b


def test_seed_and_visits_default_from_config(scfg, tcfg):
    """Without seed and visits, the config values are used."""
    out = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS)
    assert out[0]["run_id"] == f"sim-{SLUG}-seed{scfg['seed']}"
    assert len({e["view_id"] for e in out}) == scfg["visits"]


def test_all_event_types_appear(events, tcfg):
    """Every configured event type shows up in a 500-visit run."""
    assert {e["event"] for e in events} == set(tcfg["event_types"])


def test_both_variants_appear(events):
    """Both default and control are seen."""
    assert {e["variant"] for e in events} == {"default", "control"}


def test_every_event_has_intent_and_variant(events):
    """No event lacks an intent or a variant."""
    assert all(e.get("intent") and e.get("variant") for e in events)


def test_no_section_events_on_control(events):
    """The control page has no section markers, so no section_reached there."""
    assert not [e for e in events if e["event"] == "section_reached" and e["variant"] == "control"]


def test_section_events_use_given_sections(events):
    """section_reached only names sections that were passed in."""
    got = {e["section"] for e in events if e["event"] == "section_reached"}
    assert got and got <= set(SECTIONS["default"])


def test_scroll_depths_only_from_config(events, tcfg):
    """Scroll depths are always one of the configured values."""
    depths = {e["depth"] for e in events if e["event"] == "scroll_depth"}
    assert depths and depths <= set(tcfg["scroll_depths"])


def test_ts_non_decreasing_iso_and_after_start(events, scfg):
    """Timestamps are ISO, never go back, and start at or after the config start."""
    stamps = [datetime.strptime(e["ts"], FMT) for e in events]
    assert stamps == sorted(stamps)
    assert stamps[0] >= datetime.strptime(scfg["start"], FMT)


def test_intents_are_exactly_the_configured_ones(events, scfg):
    """The simulator uses the config's visitor intents and invents none."""
    assert {e["intent"] for e in events} == {v["intent"] for v in scfg["visitor_types"]}


def test_at_most_one_page_view_and_one_cta_per_view(events):
    """Each view has at most one page_view and at most one cta_click."""
    for evs in by_view(events).values():
        kinds = [e["event"] for e in evs]
        assert kinds.count("page_view") <= 1 and kinds.count("cta_click") <= 1


def test_cta_only_after_min_depth(events, scfg):
    """A cta_click happens only in views that scrolled to the variant's cta_min_depth."""
    types = {v["intent"]: v for v in scfg["visitor_types"]}
    clicks = 0
    for evs in by_view(events).values():
        if not any(e["event"] == "cta_click" for e in evs):
            continue
        clicks += 1
        variant, intent = evs[0]["variant"], evs[0]["intent"]
        need = types[intent][variant]["cta_min_depth"]
        reached = max([e["depth"] for e in evs if e["event"] == "scroll_depth"], default=0)
        assert reached >= need
    assert clicks > 0


def test_planted_shares_not_one_raises(tcfg):
    """Visitor shares that do not add up to 1 raise ValueError."""
    bad = yaml.safe_load((PLANTED / "sim_shares_not_one.yaml").read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        simulate(bad, tcfg, slug=SLUG, sections=SECTIONS, seed=1, visits=10)


def test_planted_unknown_intent_raises(tcfg):
    """A visitor intent not in the tracking config raises ValueError."""
    bad = yaml.safe_load((PLANTED / "sim_unknown_intent.yaml").read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        simulate(bad, tcfg, slug=SLUG, sections=SECTIONS, seed=1, visits=10)


def test_write_run_twice_is_byte_identical(tmp_path, events):
    """Writing the same run twice leaves the file unchanged."""
    path = tmp_path / "events.jsonl"
    run_id = events[0]["run_id"]
    write_run(path, events, run_id)
    first = path.read_bytes()
    write_run(path, events, run_id)
    assert path.read_bytes() == first


def test_write_run_keeps_other_runs_and_real_events(tmp_path, scfg, tcfg):
    """Re-writing a run drops its old lines and keeps real events and other runs."""
    path = tmp_path / "events.jsonl"
    real = clean_event(
        {"event": "page_view", "page": SLUG, "variant": "default", "view_id": "real-1"},
        tcfg, known_slugs={SLUG}, ts="2026-11-30T10:00:00Z", simulated=False,
    )
    other = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=9, visits=5)
    old = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=1, visits=5)
    new = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=1, visits=8)
    append_events(path, [real] + other + old)
    write_run(path, new, f"sim-{SLUG}-seed1")
    got = read_events(path)
    assert real in got and all(e in got for e in other)
    mine = [e for e in got if e.get("run_id") == f"sim-{SLUG}-seed1"]
    assert mine == new


def ev(variant, kind, view_id, simulated=True):
    e = {"event": kind, "page": SLUG, "variant": variant, "intent": "none", "view_id": view_id,
         "ts": "2026-12-01T09:00:00Z", "simulated": simulated}
    if kind == "cta_click":
        e["cta_label"] = "x"
    return e


def sample(simulated=True):
    out = [ev("default", "page_view", f"d{i}", simulated) for i in range(3)]
    out += [ev("default", "cta_click", f"d{i}", simulated) for i in range(2)]
    out += [ev("control", "page_view", f"c{i}", simulated) for i in range(5)]
    out += [ev("control", "cta_click", "c0", simulated)]
    return out


def test_summary_first_line_says_simulated():
    """A report with simulated events starts with a SIMULATED warning."""
    assert "SIMULATED" in summary(sample(True)).splitlines()[0]


def test_summary_without_simulated_has_no_warning():
    """A report of real events does not say SIMULATED in its first line."""
    assert "SIMULATED" not in summary(sample(False)).splitlines()[0]


def test_summary_counts_per_variant():
    """The report shows views and CTA clicks for each variant."""
    lines = summary(sample(True)).splitlines()
    d = next(l for l in lines if "default" in l)
    c = next(l for l in lines if "control" in l)
    assert "3" in d.split() and "2" in d.split()
    assert "5" in c.split() and "1" in c.split()


def test_summary_keeps_real_and_simulated_apart():
    """Planted: a mixed file must not add real and simulated views into one number."""
    from pipeline.tracking.report import summary
    base = {"event": "page_view", "page": "p", "variant": "default", "intent": "none"}
    text = summary([{**base, "view_id": "a", "simulated": True},
                    {**base, "view_id": "b", "simulated": False}])
    rows = [line for line in text.splitlines() if line.startswith("p ")]
    assert len(rows) == 2 and any("real" in r for r in rows) and any("simulated" in r for r in rows)


def test_negative_or_zero_visits_rejected(scfg, tcfg):
    """Planted: visits <= 0 is an error, not an empty run that wipes an old one."""
    for bad in (0, -3):
        with pytest.raises(ValueError):
            simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=1, visits=bad)


def test_summary_counts_two_runs_separately(scfg, tcfg):
    """Two seeds reuse view ids; the summary still counts every visit."""
    from pipeline.tracking.report import summary
    a = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=1, visits=50)
    b = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=2, visits=50)
    rows = [l for l in summary(a + b).splitlines() if l.startswith(SLUG)]
    assert sum(int(r.split()[3]) for r in rows) == 100


def test_write_run_waits_for_the_lock(tmp_path, scfg, tcfg):
    """While the server holds the file lock, a simulator run waits and loses no real event."""
    import threading
    import time
    from pipeline.tracking.events import locked
    path = tmp_path / "events.jsonl"
    real = clean_event({"event": "page_view", "page": SLUG, "variant": "default", "view_id": "real-2"},
                       tcfg, known_slugs={SLUG}, ts="2026-11-30T10:00:00Z", simulated=False)
    run = simulate(scfg, tcfg, slug=SLUG, sections=SECTIONS, seed=1, visits=5)
    with locked(path):
        t = threading.Thread(target=write_run, args=(path, run, f"sim-{SLUG}-seed1"))
        t.start()
        time.sleep(0.2)
        assert t.is_alive()  # blocked by the lock
        with path.open("a", encoding="utf-8") as f:  # the server appends meanwhile
            f.write(json.dumps(real) + "\n")
    t.join(5)
    assert real in read_events(path)
    assert not list(tmp_path.glob("*.tmp"))
