"""Freshness loop (pipeline/refresh.py): page re-checks, targeted rebuilds, volume spend guard."""
from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pipeline.decisions import load_decisions
from pipeline.keywords.dataforseo import VolumeCache
from pipeline.refresh import last_checked, load_refresh_config, promote_version, run_refresh

NOW = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)
LOC, LANG = 2276, "de"
PLANTED = Path(__file__).parent / "planted_errors" / "refresh"
FETCH = ["-m", "pipeline.run", "fetch"]


def planted(name):
    spec = importlib.util.spec_from_file_location(name, PLANTED / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def make_cfg(**over):
    cfg = {"auto_refresh": True, "programmes": {}, "pages_max_age_hours": 24, "volumes_max_age_days": 30,
           "volume_refresh": {"approved": False, "approve_usd": None},
           "state_file": "data/refresh/last_checked.json", "runs_dir": "data/runs"}
    cfg.update(over)
    return cfg


class Runner:
    def __init__(self, fetch_output="", create_exit=None, root=None, page_writes=None):
        self.calls, self.fetch_output = [], fetch_output
        self.create_exit = create_exit or {}
        self.root, self.page_writes = root, page_writes or {}   # slug -> (html, page_json_obj)

    def __call__(self, args):
        self.calls.append(list(args))
        if args[:3] == FETCH:
            return 0, self.fetch_output
        slug = args[args.index("--programme") + 1]
        if slug in self.page_writes:
            html, pj = self.page_writes[slug]
            d = self.root / "data" / "pages" / slug
            d.mkdir(parents=True, exist_ok=True)
            (d / "default.html").write_text(html, encoding="utf-8")
            (d / "page.json").write_text(json.dumps(pj), encoding="utf-8")
        return self.create_exit.get(slug, 0), ""

    @property
    def fetches(self):
        return [c for c in self.calls if c[:3] == FETCH]

    @property
    def creates(self):
        return [c for c in self.calls if c[:3] == ["-m", "pipeline.run", "create"]]

    def create_for(self, slug):
        return [c for c in self.creates if c[c.index("--programme") + 1] == slug]


class World:
    def __init__(self, tmp_path):
        self.root, self.cache_dir = tmp_path / "repo", tmp_path / "cache"
        self.root.mkdir()
        self.cfg = make_cfg()
        self.slugs = ["prog-a", "prog-b"]
        self.sources = {"src-a1": {"url": "https://x.test/a", "programme": "prog-a"},
                        "src-b1": {"url": "https://x.test/b", "programme": "prog-b"},
                        "src-iu": {"url": "https://x.test/iu"}}
        for sid, m in self.sources.items():
            self.write(f"data/sources/{sid}/meta.json",
                       {**m, "fetched_at": "2026-12-01", "hash": "h", "tier": 1})
        for s in self.slugs:
            self.write(f"data/facts/{s}.json", {"facts": []})
            self.write(f"data/keywords/{s}.json", {"keywords": []})
        self.checked_ago(hours=48)

    def write(self, rel, obj):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj), encoding="utf-8")

    def checked_ago(self, hours, only=None):
        srcs = {sid: iso(NOW - timedelta(hours=hours)) for sid in self.sources
                if only is None or sid in only}
        self.write(self.cfg["state_file"], {"sources": srcs, "programmes": {}})

    def state(self):
        return json.loads((self.root / self.cfg["state_file"]).read_text())

    def facts(self, slug, facts):
        self.write(f"data/facts/{slug}.json", {"facts": facts})

    def keyword(self, slug, kw, age_days):
        self.write(f"data/keywords/{slug}.json",
                   {"keywords": [{"keyword": kw, "volume_source": "dataforseo"}]})
        fetched = (NOW - timedelta(days=age_days)).date().isoformat()
        VolumeCache(self.cache_dir, 30, LOC, LANG).put(kw, 100, [], fetched)

    def run(self, runner, **kw):
        return run_refresh(cfg=self.cfg, root=self.root, runner=runner, now=NOW,
                           slugs=self.slugs, cache_dir=self.cache_dir,
                           volume_cfg={"location_code": LOC, "language_code": LANG}, **kw)

    def write_page(self, slug, html, pj):
        d = self.root / "data" / "pages" / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / "default.html").write_text(html, encoding="utf-8")
        (d / "page.json").write_text(json.dumps(pj), encoding="utf-8")

    def page(self, slug, name="default.html"):
        return (self.root / "data" / "pages" / slug / name).read_text(encoding="utf-8")

    def versions(self, slug):
        v = self.root / "data" / "pages" / slug / "versions"
        return sorted(x.name for x in v.iterdir()) if v.exists() else []

    def decisions(self, slug):
        return load_decisions(self.root / "data" / "decisions", slug)


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


# 1 -------------------------------------------------------------------------
def test_stale_source_fetches_exactly_once(w):
    """Sources older than 24h trigger exactly one fetch call."""
    r = Runner()
    w.run(r)
    assert len(r.fetches) == 1


def test_fresh_state_no_fetch_no_create(w):
    """When everything was checked 1h ago, nothing is fetched or rebuilt."""
    w.checked_ago(hours=1)
    r = Runner()
    w.run(r)
    assert r.fetches == [] and r.creates == []


def test_missing_state_counts_as_stale(w):
    """A source with no last_checked at all is stale and gets fetched."""
    w.write(w.cfg["state_file"], {"sources": {"src-a1": iso(NOW)}, "programmes": {}})
    r = Runner()
    w.run(r)
    assert len(r.fetches) == 1


# 2 -------------------------------------------------------------------------
def test_unchanged_hash_no_create_and_all_skip(w):
    """PLANTED: no CHANGED line means no rebuild and a skip decision per slug."""
    p = planted("unchanged_hash")
    r = Runner(p.FETCH_OUTPUT)
    w.run(r)
    assert r.creates == []
    for s in w.slugs:
        d = [x for x in w.decisions(s) if x["subject"] == f"refresh:{s}"]
        assert [x["action"] for x in d] == ["skip"]
        assert d[0]["step"] == "research" and d[0]["who"] == "pipeline"


# 3 -------------------------------------------------------------------------
def test_changed_page_rebuilds_only_its_programme(w):
    """PLANTED+GOOD: a change on prog-a's page rebuilds prog-a and never prog-b."""
    p = planted("other_programme_change")
    r = Runner(p.FETCH_OUTPUT)
    res = w.run(r)
    assert r.create_for("prog-a") == [["-m", "pipeline.run", "create", "--programme", "prog-a"]]
    assert r.create_for(p.FORBIDDEN_REBUILD) == []
    assert res["rebuilt"] == ["prog-a"]
    assert [x["action"] for x in w.decisions("prog-a")] == ["rebuild"]
    assert [x["action"] for x in w.decisions("prog-b")] == ["skip"]


# 4 -------------------------------------------------------------------------
def test_changed_iu_wide_source_rebuilds_all(w):
    """A changed source without a programme rebuilds every slug."""
    r = Runner("CHANGED src-iu: hash differs\n")
    res = w.run(r)
    assert len(r.create_for("prog-a")) == 1 and len(r.create_for("prog-b")) == 1
    assert sorted(res["rebuilt"]) == ["prog-a", "prog-b"]


# 5 -------------------------------------------------------------------------
@pytest.mark.parametrize("variant", planted("expired_volume_unapproved").VOLUME_REFRESH_VARIANTS)
def test_expired_volume_unapproved_raises_exception_no_spend(w, variant):
    """PLANTED: old volumes without approval or cap never pass --volume; they raise stale_data."""
    w.cfg["volume_refresh"] = variant
    w.keyword("prog-a", "Beispiel Studium", age_days=45)
    r = Runner()
    w.run(r)
    assert all("--volume" not in c for c in r.calls)
    exc = [d for d in w.decisions("prog-a") if d["action"] == "exception"]
    assert len(exc) == 1
    assert exc[0]["exception_kind"] == "stale_data" and exc[0]["step"] == "research"
    assert "older than 30 days" in exc[0]["reason"]
    assert "beispiel studium" in json.dumps(exc[0]["evidence"]).lower()
    assert "45" in json.dumps(exc[0]["evidence"])


def test_reason_uses_configured_age(w):
    """The exception reason quotes the configured number of days, not a fixed 30."""
    w.cfg["volumes_max_age_days"] = 10
    w.keyword("prog-a", "kw eins", age_days=15)
    w.run(Runner())
    exc = [d for d in w.decisions("prog-a") if d["action"] == "exception"]
    assert exc and "older than 10 days" in exc[0]["reason"]


def test_expired_volume_approved_adds_volume_flags(w):
    """With approval and cap 0.1 the single create call carries --volume live --approve-usd 0.1."""
    w.cfg["volume_refresh"] = {"approved": True, "approve_usd": 0.1}
    w.keyword("prog-a", "kw eins", age_days=45)
    r = Runner()
    w.run(r)
    assert r.create_for("prog-a") == [["-m", "pipeline.run", "create", "--programme", "prog-a",
                                       "--volume", "live", "--approve-usd", "0.1"]]
    assert r.create_for("prog-b") == []


def test_volume_and_page_change_one_create_call(w):
    """A programme with both a changed page and old volumes gets one create call."""
    w.cfg["volume_refresh"] = {"approved": True, "approve_usd": 0.1}
    w.keyword("prog-a", "kw eins", age_days=45)
    r = Runner("CHANGED src-a1: x\n")
    w.run(r)
    assert len(r.create_for("prog-a")) == 1
    assert "--volume" in r.create_for("prog-a")[0]


def test_fresh_volume_nothing_happens(w):
    """PLANTED: a 5-day-old volume with approval spends nothing and logs no exception."""
    p = planted("fresh_volume")
    w.cfg["volume_refresh"] = {"approved": True, "approve_usd": 0.1}
    w.keyword("prog-a", "kw eins", age_days=p.AGE_DAYS)
    r = Runner()
    w.run(r)
    assert r.creates == []
    assert not [d for d in w.decisions("prog-a") if d["action"] == "exception"]


def test_volume_without_cache_entry_is_not_stale(w):
    """A keyword with no cache entry has nothing to refresh and is not flagged."""
    w.write("data/keywords/prog-a.json",
            {"keywords": [{"keyword": "nie geholt", "volume_source": "dataforseo"}]})
    r = Runner()
    w.run(r)
    assert r.creates == []
    assert not [d for d in w.decisions("prog-a") if d["action"] == "exception"]


def test_non_dataforseo_keyword_ignored(w):
    """Keywords whose volume did not come from dataforseo are never treated as stale."""
    w.write("data/keywords/prog-a.json",
            {"keywords": [{"keyword": "kw eins", "volume_source": "manual"}]})
    VolumeCache(w.cache_dir, 30, LOC, LANG).put("kw eins", 1, [], "2020-01-01")
    r = Runner()
    w.run(r)
    assert r.creates == []


# 6 -------------------------------------------------------------------------
def test_expired_fact_rebuilds_programme(w):
    """A fact with valid_until yesterday rebuilds that programme only."""
    w.facts("prog-a", [{"id": "f-old", "valid_until": (NOW - timedelta(days=1)).date().isoformat()}])
    r = Runner()
    w.run(r)
    assert len(r.create_for("prog-a")) == 1 and r.create_for("prog-b") == []
    ev = w.decisions("prog-a")[0]["evidence"]
    assert "f-old" in json.dumps(ev)


def test_future_valid_until_no_rebuild(w):
    """PLANTED: a fact valid until tomorrow does not trigger a rebuild."""
    p = planted("future_valid_until")
    w.facts("prog-a", [{"id": "f-ok", "valid_until":
                        (NOW + timedelta(days=p.VALID_UNTIL_OFFSET_DAYS)).date().isoformat()}])
    r = Runner()
    w.run(r)
    assert r.creates == []


# 7 -------------------------------------------------------------------------
def test_failed_source_keeps_old_last_checked(w):
    """A FAILED source keeps its old timestamp; the others move to now."""
    old = iso(NOW - timedelta(hours=48))
    r = Runner("FAILED https://x.test/b: timeout\n")
    w.run(r)
    s = w.state()["sources"]
    assert s["src-b1"] == old
    assert s["src-a1"] == iso(NOW) and s["src-iu"] == iso(NOW)


def test_failed_source_listed_in_run(w):
    """The run result lists the failed source."""
    res = w.run(Runner("FAILED https://x.test/b: timeout\n"))
    assert "src-b1" in json.dumps(res["failed"])


# 8 -------------------------------------------------------------------------
def test_force_fetches_when_fresh(w):
    """force=True fetches even when every source was just checked."""
    w.checked_ago(hours=1)
    r = Runner()
    w.run(r, force=True)
    assert len(r.fetches) == 1


# 9 -------------------------------------------------------------------------
def test_run_file_keys_and_return_value(w):
    """The run file has the listed keys and equals the returned dict."""
    r = Runner("CHANGED src-a1: x\n")
    res = w.run(r)
    files = list((w.root / w.cfg["runs_dir"]).glob("refresh_*.json"))
    assert len(files) == 1
    assert files[0].name == "refresh_20261202T120000Z.json"
    data = json.loads(files[0].read_text())
    for k in ("at", "fetched", "changed", "failed", "rebuilt", "skipped", "exceptions", "thresholds"):
        assert k in data
    assert data == res
    assert data["fetched"] is True and data["rebuilt"] == ["prog-a"] and data["skipped"] == ["prog-b"]
    assert "src-a1" in json.dumps(data["changed"])


def test_last_checked_after_run(w):
    """last_checked returns now and the rebuild time after a run."""
    w.run(Runner("CHANGED src-a1: x\n"))
    a = last_checked("prog-a", w.root, w.cfg)
    b = last_checked("prog-b", w.root, w.cfg)
    assert a["last_checked"] == iso(NOW) and a["last_rebuilt"] == iso(NOW)
    assert b["last_checked"] == iso(NOW) and b["last_rebuilt"] is None


def test_last_rebuilt_kept_when_skipped(w):
    """A skipped programme keeps its previous last_rebuilt value."""
    w.write(w.cfg["state_file"], {"sources": {}, "programmes": {
        "prog-a": {"last_checked": "2026-11-01T00:00:00Z", "last_rebuilt": "2026-10-01T00:00:00Z"}}})
    w.run(Runner())
    a = last_checked("prog-a", w.root, w.cfg)
    assert a["last_rebuilt"] == "2026-10-01T00:00:00Z" and a["last_checked"] == iso(NOW)


def test_last_checked_unknown_slug(w):
    """An unknown slug gives None for both values."""
    assert last_checked("nope", w.root, w.cfg) == {"last_checked": None, "last_rebuilt": None}


def test_last_checked_no_state_file(tmp_path):
    """No state file at all gives None for both values."""
    assert last_checked("prog-a", tmp_path, make_cfg()) == {"last_checked": None, "last_rebuilt": None}


def test_decision_evidence_has_thresholds_and_exit(w):
    """A rebuild decision records changed sources, thresholds and the create exit code."""
    w.run(Runner("CHANGED src-a1: x\n"))
    ev = w.decisions("prog-a")[0]["evidence"]
    assert "src-a1" in json.dumps(ev) and "create_exit" in ev and ev["create_exit"] == 0
    assert "24" in json.dumps(ev) and "30" in json.dumps(ev)


# 10 ------------------------------------------------------------------------
def test_create_failure_recorded_and_loop_continues(w):
    """A non-zero create exit is recorded and the next slug is still rebuilt."""
    r = Runner("CHANGED src-iu: x\n", create_exit={"prog-a": 2})
    res = w.run(r)
    assert len(r.create_for("prog-b")) == 1
    assert w.decisions("prog-a")[0]["evidence"]["create_exit"] == 2
    assert w.decisions("prog-b")[0]["evidence"]["create_exit"] == 0
    assert isinstance(res, dict)


# config --------------------------------------------------------------------
def test_load_refresh_config_default():
    """The default config has the thresholds and an unapproved volume refresh."""
    cfg = load_refresh_config()
    assert cfg["pages_max_age_hours"] == 24 and cfg["volumes_max_age_days"] == 30
    assert cfg["volume_refresh"]["approved"] is False


def test_load_refresh_config_custom_path(tmp_path):
    """A custom path is read instead of the default."""
    f = tmp_path / "r.yaml"
    f.write_text("pages_max_age_hours: 5\nvolumes_max_age_days: 7\n"
                 "volume_refresh: {approved: false, approve_usd: null}\n"
                 "state_file: s.json\nruns_dir: runs\n", encoding="utf-8")
    assert load_refresh_config(f)["pages_max_age_hours"] == 5


# auto_refresh switch ----------------------------------------------------------
def test_default_off_no_fetch_no_create_all_skip(w):
    """With auto_refresh off everywhere, nothing runs; the skip goes to the run file only."""
    w.cfg["auto_refresh"] = False
    r = Runner("CHANGED src-iu: x\n")
    res = w.run(r)
    assert r.calls == []
    for s in w.slugs:
        assert w.decisions(s) == []        # planted: no daily noise in the decision log
    assert {x["slug"] for x in res["skipped_off"]} == set(w.slugs)
    assert all(x["reason"] == "auto_refresh off" for x in res["skipped_off"])
    run_file = next((w.root / w.cfg["runs_dir"]).glob("refresh_*.json"))
    assert "auto_refresh off" in run_file.read_text()
    assert res["rebuilt"] == [] and res["fetched"] is False


def test_per_programme_override_on(w):
    """A per-programme true overrides a global false: only that slug is processed."""
    w.cfg["auto_refresh"] = False
    w.cfg["programmes"] = {"prog-a": {"auto_refresh": True}}
    r = Runner("CHANGED src-iu: x\n")
    w.run(r)
    assert len(r.create_for("prog-a")) == 1 and r.create_for("prog-b") == []
    assert w.decisions("prog-b") == []


def test_per_programme_override_off(w):
    """A per-programme false overrides a global true."""
    w.cfg["programmes"] = {"prog-b": {"auto_refresh": False}}
    r = Runner("CHANGED src-iu: x\n")
    w.run(r)
    assert len(r.create_for("prog-a")) == 1 and r.create_for("prog-b") == []
    assert w.decisions("prog-b") == []


def test_disabled_slug_volumes_not_checked(w):
    """Old volumes of a disabled programme raise no exception and cost nothing."""
    w.cfg["programmes"] = {"prog-a": {"auto_refresh": False}}
    w.cfg["volume_refresh"] = {"approved": True, "approve_usd": 0.1}
    w.keyword("prog-a", "kw eins", age_days=45)
    r = Runner()
    w.run(r)
    assert r.create_for("prog-a") == []
    assert not [d for d in w.decisions("prog-a") if d["action"] == "exception"]


def test_manual_only_runs_when_off_and_fetches_programme(w):
    """only='prog-a' runs even when off, always fetches (fresh state) with --programme."""
    w.cfg["auto_refresh"] = False
    w.checked_ago(hours=1)
    r = Runner("CHANGED src-a1: x\n")
    w.run(r, only="prog-a")
    assert r.fetches == [FETCH + ["--programme", "prog-a"]]
    assert len(r.create_for("prog-a")) == 1
    assert w.decisions("prog-b") == []


def test_manual_only_leaves_other_slugs_untouched(w):
    """A manual run writes no decision and no create for other slugs."""
    r = Runner("CHANGED src-iu: x\n")
    w.run(r, only="prog-b")
    assert r.create_for("prog-a") == []
    assert w.decisions("prog-a") == []


# released pages are never silently replaced -------------------------------------
def test_changed_page_kept_as_version_live_untouched(w):
    """A changed rebuild goes to versions/<ts>/; live files stay byte-identical; exception logged."""
    w.write_page("prog-a", "<p>old</p>", {"v": 1})
    r = Runner("CHANGED src-a1: x\n", root=w.root, page_writes={"prog-a": ("<p>new</p>", {"v": 2})})
    w.run(r)
    assert w.page("prog-a") == "<p>old</p>" and json.loads(w.page("prog-a", "page.json")) == {"v": 1}
    assert w.versions("prog-a") == ["20261202T120000Z"]
    vd = w.root / "data" / "pages" / "prog-a" / "versions" / "20261202T120000Z"
    assert (vd / "default.html").read_text() == "<p>new</p>"
    assert json.loads((vd / "page.json").read_text()) == {"v": 2}
    exc = [d for d in w.decisions("prog-a") if d["action"] == "exception"]
    assert len(exc) == 1 and exc[0]["exception_kind"] == "ready_to_publish"
    assert exc[0]["step"] == "research" and exc[0]["subject"] == "refresh:prog-a"
    assert exc[0]["evidence"]["version"] == "20261202T120000Z"


def test_only_page_json_differs_still_a_version(w):
    """A new page.json alone (same html) still counts as changed."""
    w.write_page("prog-a", "<p>same</p>", {"v": 1})
    r = Runner("CHANGED src-a1: x\n", root=w.root, page_writes={"prog-a": ("<p>same</p>", {"v": 2})})
    w.run(r)
    assert w.versions("prog-a") == ["20261202T120000Z"]
    assert json.loads(w.page("prog-a", "page.json")) == {"v": 1}


def test_identical_result_no_version(w):
    """PLANTED: an identical rebuild keeps no version folder and raises no exception."""
    w.write_page("prog-a", "<p>old</p>", {"v": 1})
    r = Runner("CHANGED src-a1: x\n", root=w.root, page_writes={"prog-a": ("<p>old</p>", {"v": 1})})
    w.run(r)
    assert w.versions("prog-a") == []
    assert w.page("prog-a") == "<p>old</p>"
    d = w.decisions("prog-a")
    assert not [x for x in d if x["action"] == "exception"]
    assert "unchanged" in json.dumps(d[0]["evidence"]).lower()


def test_first_build_stays_in_place(w):
    """With no previous page, the new page stays live and no version is made."""
    r = Runner("CHANGED src-a1: x\n", root=w.root, page_writes={"prog-a": ("<p>first</p>", {"v": 1})})
    w.run(r)
    assert w.page("prog-a") == "<p>first</p>"
    assert w.versions("prog-a") == []
    assert not [d for d in w.decisions("prog-a") if d["action"] == "exception"]


def test_promote_version_swaps_it_in(w):
    """promote_version copies the version over the live page and logs a user publish."""
    w.write_page("prog-a", "<p>old</p>", {"v": 1})
    r = Runner("CHANGED src-a1: x\n", root=w.root, page_writes={"prog-a": ("<p>new</p>", {"v": 2})})
    w.run(r)
    out = promote_version("prog-a", "20261202T120000Z", w.root)
    assert isinstance(out, dict)
    assert w.page("prog-a") == "<p>new</p>" and json.loads(w.page("prog-a", "page.json")) == {"v": 2}
    pub = [d for d in w.decisions("prog-a") if d["action"] == "publish"]
    assert len(pub) == 1 and pub[0]["who"] == "user" and pub[0]["step"] == "research"


def test_promote_unknown_version_fails(w):
    """Promoting a version that does not exist raises and leaves the live page alone."""
    w.write_page("prog-a", "<p>old</p>", {"v": 1})
    with pytest.raises(Exception):
        promote_version("prog-a", "20990101T000000Z", w.root)
    assert w.page("prog-a") == "<p>old</p>"


def test_page_rebuild_never_adds_paid_volume_call_without_approval(w):
    """Planted: a page change plus old volumes, not approved -> rebuild runs, but with no --volume (no spend)."""
    w.keyword("prog-a", "kw eins", age_days=45)
    r = Runner(fetch_output="CHANGED src-a1: the page differs from the saved snapshot (needs update)")
    w.run(r)
    calls = r.create_for("prog-a")
    assert len(calls) == 1 and "--volume" not in calls[0] and "--approve-usd" not in calls[0]


# ---- review fixes (code-reviewer 2026-12-02) ------------------------------
CHANGED_A = "CHANGED src-a1: the page differs from the saved snapshot (needs update)"


def _live(w, slug="prog-a"):
    w.write_page(slug, "<p>live</p>", {"v": 1})
    (w.root / "data" / "pages" / slug / "report.json").write_text('{"r": "live"}', encoding="utf-8")


def test_crash_during_rebuild_keeps_live_page(w):
    """Planted: create crashes halfway (page files deleted) -> live page and report are back, no backup left."""
    _live(w)

    def crashing(args):
        if args[:3] == FETCH:
            return 0, CHANGED_A
        (w.root / "data" / "pages" / "prog-a" / "default.html").unlink()
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        w.run(crashing)
    assert w.page("prog-a") == "<p>live</p>" and w.page("prog-a", "report.json") == '{"r": "live"}'
    assert not [v for v in w.versions("prog-a") if v.startswith(".live")]


def test_new_version_keeps_live_report(w):
    """The live report.json stays with the live page; the new report goes with the new version."""
    _live(w)
    r = Runner(fetch_output=CHANGED_A, root=w.root, page_writes={"prog-a": ("<p>new</p>", {"v": 2})})
    w.run(r)
    assert w.page("prog-a", "report.json") == '{"r": "live"}'


def test_failed_rebuild_keeps_change_for_next_run(w):
    """Planted: create fails -> step_failed, change kept; next run (no new CHANGED) rebuilds again."""
    w.run(Runner(fetch_output=CHANGED_A, create_exit={"prog-a": 1}))
    assert any(d.get("exception_kind") == "step_failed" for d in w.decisions("prog-a"))
    assert last_checked("prog-a", w.root, w.cfg)["last_rebuilt"] is None
    r2 = Runner()
    w.run(r2, force=True)
    assert len(r2.create_for("prog-a")) == 1
    r3 = Runner()
    w.run(r3, force=True)
    assert r3.create_for("prog-a") == []


def test_fetch_error_without_failed_lines_stamps_nothing(w):
    """Planted: fetch exits 1 with no FAILED line -> no source counts as checked."""
    before = w.state()["sources"]

    class Bad(Runner):
        def __call__(self, args):
            self.calls.append(list(args))
            return 1, "Traceback: boom"
    w.run(Bad())
    assert w.state()["sources"] == before


def test_manual_check_stamps_only_its_sources(w):
    """A one-off check of prog-a stamps prog-a's and IU-wide sources, not prog-b's."""
    w.cfg["auto_refresh"] = False
    w.run(Runner(), only="prog-a")
    st = w.state()["sources"]
    assert st["src-a1"] == iso(NOW) and st["src-iu"] == iso(NOW) and st["src-b1"] != iso(NOW)


def test_change_while_off_is_rebuilt_when_switched_on(w):
    """A change seen while prog-b is off is remembered and rebuilt once prog-b is switched on."""
    w.cfg["programmes"] = {"prog-b": {"auto_refresh": False}}
    w.run(Runner(fetch_output="CHANGED src-b1: x (needs update)"))
    w.cfg["programmes"] = {}
    r = Runner()
    w.run(r)          # state is fresh now: no fetch, but the remembered change counts
    assert r.fetches == [] and len(r.create_for("prog-b")) == 1


def test_promote_archives_old_page_and_validates(w):
    """promote_version keeps the old page under versions/<stamp>-replaced and refuses bad names."""
    _live(w)
    w.run(Runner(fetch_output=CHANGED_A, root=w.root, page_writes={"prog-a": ("<p>new</p>", {"v": 2})}))
    v = [x for x in w.versions("prog-a") if not x.endswith("-replaced")][0]
    promote_version("prog-a", v, w.root)
    assert w.page("prog-a") == "<p>new</p>"
    assert any(x.endswith("-replaced") for x in w.versions("prog-a"))
    for slug, ver in (("../x", v), ("prog-a", "../../etc"), ("prog-a", "latest")):
        with pytest.raises(Exception):
            promote_version(slug, ver, w.root)


def test_paid_volume_attempt_waits_before_retry(w):
    """Planted: a paid volume refresh that leaves volumes old is not retried the next day."""
    w.cfg["volume_refresh"] = {"approved": True, "approve_usd": 0.1}
    w.keyword("prog-a", "kw eins", age_days=45)
    r1 = Runner()
    w.run(r1)
    assert "--volume" in r1.create_for("prog-a")[0]
    r2 = Runner()
    run_refresh(cfg=w.cfg, root=w.root, runner=r2, now=NOW + timedelta(days=1), slugs=w.slugs,
                cache_dir=w.cache_dir, volume_cfg={"location_code": LOC, "language_code": LANG})
    assert all("--volume" not in c for c in r2.creates)


def test_build_without_page_restores_old_and_says_so(w):
    """create leaves no page -> old page restored and the evidence says so."""
    _live(w)

    class Wipe(Runner):
        def __call__(self, args):
            self.calls.append(list(args))
            if args[:3] == FETCH:
                return 0, CHANGED_A
            (w.root / "data" / "pages" / "prog-a" / "default.html").unlink()
            return 1, ""
    w.run(Wipe())
    assert w.page("prog-a") == "<p>live</p>"
    rb = [d for d in w.decisions("prog-a") if d["action"] == "rebuild"][-1]
    assert "no page" in rb["evidence"]["page"]


def test_unapproved_volume_exception_logged_once(w):
    """The 'volumes older than 30 days' exception is not repeated while it is still open."""
    w.keyword("prog-a", "kw eins", age_days=45)
    w.run(Runner())
    w.run(Runner(), force=True)
    exc = [d for d in w.decisions("prog-a") if d.get("exception_kind") == "stale_data"]
    assert len(exc) == 1
