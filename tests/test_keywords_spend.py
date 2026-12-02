"""Spend approval through the decision log (tests written first, 2026-12-02).

The user approves a paid keyword-volume call in the Workbench UI; the pipeline never spends
without a usable approval in data/decisions/<slug>.jsonl. pipeline/keywords/spend.py does not
exist yet when these tests are written: every test must fail because the feature is missing.
No test touches the network. Planted errors are built inline and marked PLANTED.
"""
import json
import shutil

import httpx
import pytest
import yaml

from pipeline import decisions as decisions_mod
from pipeline.decisions import append_decision, load_decisions, open_exceptions
from pipeline.fetch import write_snapshot
from pipeline.keywords import run_for_programme
from pipeline.keywords.candidates import ROOT
from pipeline.keywords.dataforseo import norm
from tests.test_keywords_dataforseo import LOGIN, PASSWORD, URL, Spy, make, tree_text  # noqa: F401
from tests.test_keywords_service import FACTS, faq_html  # noqa: F401

SUBJECT = "search_volume_spend"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network in tests")
    monkeypatch.setattr(httpx, "post", boom)
    monkeypatch.setattr(httpx, "get", boom)
    monkeypatch.setattr(httpx.Client, "send", boom)


def spend():
    """Imported inside each test so a missing module fails that test, not the whole file."""
    import pipeline.keywords.spend as s
    return s


class SpyAll(Spy):
    """Answers every asked keyword with volume 100."""
    def __call__(self, url, payload, auth):
        self.volumes = {k: 100 for k in payload[0]["keywords"]}
        return super().__call__(url, payload, auth)


def plan_of(keywords=("a b", " C  d "), estimate=0.0131):
    return {"endpoint": URL, "requested": len(keywords), "cached": 0, "to_fetch": list(keywords),
            "too_long": [], "estimate_usd": estimate, "spent_usd": 0.02, "total_cap_usd": 0.5,
            "per_run_cap_usd": 0.05, "remaining_usd": 0.48, "would_send": True,
            "block_reason": None}


def requests_in(dec_dir, slug="x"):
    return [d for d in load_decisions(dec_dir, slug)
            if d["subject"] == SUBJECT and d["action"] in ("exception", "hold")]


# ---------- request_approval ----------

def test_request_approval_logs_exception_or_hold_with_evidence(tmp_path):
    rec = spend().request_approval(tmp_path, "x", plan_of())
    assert rec["who"] == "pipeline" and rec["step"] == "seo" and rec["subject"] == SUBJECT
    if "spend_approval" in decisions_mod.EXCEPTION_KINDS:
        assert rec["action"] == "exception" and rec["exception_kind"] == "spend_approval"
    else:
        assert rec["action"] == "hold"
    ev = rec["evidence"]
    assert ev["keywords"] == ["a b", "c d"]                 # normalised
    assert ev["estimate_usd"] == 0.0131 and ev["spent_usd"] == 0.02
    assert ev["total_cap_usd"] == 0.5 and ev["per_run_cap_usd"] == 0.05 and ev["endpoint"] == URL
    assert "0.0131" in rec["reason"] or "0.013" in rec["reason"]    # the dollar amount, in words
    assert load_decisions(tmp_path, "x") == [rec]


def test_request_approval_nothing_to_fetch_returns_none_and_writes_nothing(tmp_path):
    assert spend().request_approval(tmp_path, "x", plan_of(keywords=())) is None
    assert load_decisions(tmp_path, "x") == []
    assert not (tmp_path / "x.jsonl").exists()


def test_planted_request_not_duplicated_for_same_keywords_and_estimate(tmp_path):
    # PLANTED: asking twice for the same thing would flood the user's inbox.
    first = spend().request_approval(tmp_path, "x", plan_of())
    again = spend().request_approval(tmp_path, "x", plan_of(keywords=("A B", "c d")))
    assert again["id"] == first["id"]
    assert len(load_decisions(tmp_path, "x")) == 1


def test_request_with_different_keywords_or_estimate_is_a_new_request(tmp_path):
    first = spend().request_approval(tmp_path, "x", plan_of())
    other_kw = spend().request_approval(tmp_path, "x", plan_of(keywords=("a b", "e f")))
    other_est = spend().request_approval(tmp_path, "x", plan_of(keywords=("a b", "e f"),
                                                                estimate=0.02))
    assert len({first["id"], other_kw["id"], other_est["id"]}) == 3
    assert len(requests_in(tmp_path)) == 3


def test_planted_answered_request_is_not_deduped_against(tmp_path):
    # PLANTED: once the user answered (and the approval was used), the same plan needs a new ask.
    req = spend().request_approval(tmp_path, "x", plan_of())
    app = spend().approve(tmp_path, "x", 0.05, ["a b", "c d"], request_id=req["id"])
    spend().mark_used(tmp_path, "x", app, 0.0131)
    new = spend().request_approval(tmp_path, "x", plan_of())
    assert new["id"] != req["id"]


# ---------- approve ----------

def test_approve_writes_user_decision_and_closes_the_request(tmp_path):
    req = spend().request_approval(tmp_path, "x", plan_of())
    rec = spend().approve(tmp_path, "x", 0.05, [" A B", "c  d"], request_id=req["id"])
    assert rec["who"] == "user" and rec["step"] == "seo" and rec["subject"] == SUBJECT
    assert rec["action"] == "approve_spend" and rec["overrules"] == req["id"]
    assert rec["evidence"]["amount_usd"] == 0.05 and rec["evidence"]["keywords"] == ["a b", "c d"]
    # the caps the user saw are remembered (approval is void if they change)
    assert rec["evidence"]["total_cap_usd"] == req["evidence"]["total_cap_usd"]
    decs = load_decisions(tmp_path, "x")
    assert req["id"] not in {e["id"] for e in open_exceptions(decs)}


def test_approve_without_request_id_still_works(tmp_path):
    rec = spend().approve(tmp_path, "x", 0.02, ["a"])
    assert rec["action"] == "approve_spend" and "overrules" not in rec


@pytest.mark.parametrize("amount", [0, -0.01])
def test_planted_approve_bad_amount_raises_and_writes_nothing(tmp_path, amount):
    # PLANTED: an approval of $0 or less must never exist (it could read as "approved").
    with pytest.raises(ValueError):
        spend().approve(tmp_path, "x", amount, ["a"])
    assert load_decisions(tmp_path, "x") == []


def test_planted_approve_empty_keywords_raises(tmp_path):
    # PLANTED: an approval for nothing is not an approval.
    with pytest.raises(ValueError):
        spend().approve(tmp_path, "x", 0.05, [])
    assert load_decisions(tmp_path, "x") == []


# ---------- usable_approval / mark_used ----------

def test_usable_approval_matches_subset_and_amount_at_least_estimate(tmp_path):
    app = spend().approve(tmp_path, "x", 0.0131, ["a b", "c d", "e f"])
    got = spend().usable_approval(tmp_path, "x", ["C D", "a b"], 0.0131)
    assert got["id"] == app["id"]


def test_planted_approval_smaller_than_estimate_is_not_usable(tmp_path):
    # PLANTED: approved $0.01, the call would cost $0.0131.
    spend().approve(tmp_path, "x", 0.01, ["a b"])
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131) is None


def test_planted_approval_for_other_keywords_is_not_usable(tmp_path):
    # PLANTED: the user approved "a b"; the call would also send "z z".
    spend().approve(tmp_path, "x", 0.05, ["a b"])
    assert spend().usable_approval(tmp_path, "x", ["a b", "z z"], 0.0131) is None
    assert spend().usable_approval(tmp_path, "x", ["z z"], 0.0131) is None


def test_planted_pipeline_written_approve_spend_is_ignored(tmp_path):
    # PLANTED: only the user can approve; a who=pipeline "approve_spend" must not unlock money.
    append_decision(tmp_path, "x", step="seo", subject=SUBJECT, action="approve_spend",
                    reason="self-approved", who="pipeline",
                    evidence={"amount_usd": 5.0, "keywords": ["a b"]})
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131) is None


def test_planted_used_approval_is_not_usable_again(tmp_path):
    # PLANTED: one approval pays for one call.
    app = spend().approve(tmp_path, "x", 0.05, ["a b"])
    used = spend().mark_used(tmp_path, "x", app, 0.0131)
    assert used["who"] == "pipeline" and used["action"] == "spend_used"
    assert used["overrules"] == app["id"] and used["evidence"] == {"cost_usd": 0.0131}
    assert used["subject"] == SUBJECT and used["step"] == "seo"
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131) is None


def test_usable_approval_none_without_any_log(tmp_path):
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131) is None


# ---------- run_for_programme (temp root, fake transport) ----------

@pytest.fixture
def root(tmp_path, monkeypatch):
    r = tmp_path / "repo"
    (r / "config").mkdir(parents=True)
    for f in ("build.yaml", "keyword_templates.yaml", "keyword_volume.yaml"):
        shutil.copy(ROOT / "config" / f, r / "config" / f)
    progs = yaml.safe_load((ROOT / "config" / "programmes.yaml").read_text(encoding="utf-8"))
    progs["programmes"].append({"slug": "x", "name": "X-Kurs", "degree": "B.A.",
                                "hub_url": "https://example.test/x"})
    (r / "config" / "programmes.yaml").write_text(yaml.safe_dump(progs, allow_unicode=True),
                                                  encoding="utf-8")
    (r / "data" / "facts").mkdir(parents=True)
    (r / "data" / "facts" / "x.json").write_text(
        json.dumps({"programme": "x", "facts": FACTS}), encoding="utf-8")
    write_snapshot(r / "data" / "sources", "https://example.test/x",
                   faq_html("Wie hoch ist die Gebühr im X-Kurs?"), "2026-12-01", 1,
                   extra={"programme": "x"})
    import pipeline.keywords.dataforseo as dfs
    monkeypatch.setattr(dfs, "load_credentials", lambda files, environ=None: (LOGIN, PASSWORD))
    monkeypatch.setattr(dfs, "main_checkout", lambda root: r)
    return r


def use_spy(monkeypatch, spy):
    import pipeline.keywords.dataforseo as dfs
    monkeypatch.setattr(dfs, "_httpx_transport", spy)
    return spy


def caps_of(root):
    v = yaml.safe_load((root / "config" / "keyword_volume.yaml").read_text(encoding="utf-8"))
    return {"total_cap_usd": v["total_cap_usd"], "per_run_cap_usd": v["per_run_cap_usd"]}


def dec_dir(root):
    return root / "data" / "decisions"


def dry(root):
    return run_for_programme("x", volume="dry-run", root=root)["dry_run"]


def keyword_file(root):
    return json.loads((root / "data" / "keywords" / "x.json").read_text(encoding="utf-8"))


def test_setup_has_something_to_fetch(root, monkeypatch):
    use_spy(monkeypatch, SpyAll())
    assert len(dry(root)["to_fetch"]) >= 2          # sanity: the fixture is meaningful


def test_planted_live_without_approval_sends_nothing_logs_request_writes_file(root, monkeypatch):
    # PLANTED: a live run with no approval in the log must not spend; it asks and goes on free.
    spy = use_spy(monkeypatch, SpyAll())
    out = run_for_programme("x", volume="live", root=root)
    assert spy.calls == []
    reqs = requests_in(dec_dir(root))
    assert len(reqs) == 1
    assert reqs[0]["evidence"]["keywords"] == [norm(k) for k in dry(root)["to_fetch"]]
    assert (root / "data" / "keywords" / "x.json").exists() and out["programme"] == "x"
    assert all(k["volume"] is None for k in keyword_file(root)["keywords"])
    assert not (root / "data" / "keywords" / "volume_spend.jsonl").exists()


def test_live_with_matching_approval_one_call_spend_used_volumes_in_file(root, monkeypatch):
    spy = use_spy(monkeypatch, SpyAll(cost=0.0131))
    plan = dry(root)
    kws = [norm(k) for k in plan["to_fetch"]]
    app = spend().approve(dec_dir(root), "x", 0.05, kws, caps=caps_of(root))
    run_for_programme("x", volume="live", root=root)
    assert len(spy.calls) == 1
    assert sorted(spy.calls[0]["payload"][0]["keywords"]) == sorted(kws)
    used = [d for d in load_decisions(dec_dir(root), "x") if d["action"] == "spend_used"]
    assert len(used) == 1 and used[0]["overrules"] == app["id"]
    assert used[0]["evidence"]["cost_usd"] == 0.0131
    assert any(k["volume"] == 100 for k in keyword_file(root)["keywords"])


def test_approval_exactly_the_estimate_is_enough(root, monkeypatch):
    spy = use_spy(monkeypatch, SpyAll())
    plan = dry(root)
    spend().approve(dec_dir(root), "x", plan["estimate_usd"], plan["to_fetch"], caps=caps_of(root))
    run_for_programme("x", volume="live", root=root)
    assert len(spy.calls) == 1


def test_planted_approval_smaller_than_estimate_no_call(root, monkeypatch):
    # PLANTED: approved half the estimate.
    spy = use_spy(monkeypatch, SpyAll())
    plan = dry(root)
    spend().approve(dec_dir(root), "x", plan["estimate_usd"] / 2, plan["to_fetch"], caps=caps_of(root))
    run_for_programme("x", volume="live", root=root)
    assert spy.calls == [] and (root / "data" / "keywords" / "x.json").exists()
    assert len(requests_in(dec_dir(root))) >= 1


def test_planted_approval_for_other_keywords_no_call(root, monkeypatch):
    # PLANTED: the user approved a different keyword list.
    spy = use_spy(monkeypatch, SpyAll())
    spend().approve(dec_dir(root), "x", 0.05, ["something else entirely"], caps=caps_of(root))
    run_for_programme("x", volume="live", root=root)
    assert spy.calls == [] and (root / "data" / "keywords" / "x.json").exists()


def test_planted_pipeline_approval_in_log_no_call(root, monkeypatch):
    # PLANTED: a who=pipeline approve_spend must not unlock a real call.
    spy = use_spy(monkeypatch, SpyAll())
    plan = dry(root)
    append_decision(dec_dir(root), "x", step="seo", subject=SUBJECT, action="approve_spend",
                    reason="self-approved", who="pipeline",
                    evidence={"amount_usd": 5.0, "keywords": [norm(k) for k in plan["to_fetch"]]})
    run_for_programme("x", volume="live", root=root)
    assert spy.calls == []


def test_planted_approval_used_once_cannot_be_reused(root, monkeypatch):
    # PLANTED: after one paid call, the same approval must not pay for a second one.
    spy = use_spy(monkeypatch, SpyAll())
    plan = dry(root)
    spend().approve(dec_dir(root), "x", 0.05, plan["to_fetch"], caps=caps_of(root))
    run_for_programme("x", volume="live", root=root)
    assert len(spy.calls) == 1
    shutil.rmtree(root / "data" / "keywords" / "volume_cache")   # force something to fetch again
    before = len(requests_in(dec_dir(root)))
    run_for_programme("x", volume="live", root=root)
    assert len(spy.calls) == 1                                    # still one
    assert len(requests_in(dec_dir(root))) == before + 1          # a new request instead


def test_per_run_cap_still_blocks_with_a_large_approval(root, monkeypatch):
    cfg_path = root / "config" / "keyword_volume.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    cfg["per_run_cap_usd"] = 0.001
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    spy = use_spy(monkeypatch, SpyAll())
    plan = dry(root)
    spend().approve(dec_dir(root), "x", 100.0, plan["to_fetch"], caps=caps_of(root))
    run_for_programme("x", volume="live", root=root)
    assert spy.calls == []
    assert not [d for d in load_decisions(dec_dir(root), "x") if d["action"] == "spend_used"]


def test_planted_free_run_logs_request_once_not_twice(root, monkeypatch):
    # PLANTED: two free runs with unchanged keywords must leave one request, not two.
    spy = use_spy(monkeypatch, SpyAll())
    run_for_programme("x", volume="none", root=root)
    run_for_programme("x", volume="none", root=root)
    assert spy.calls == []
    assert len(requests_in(dec_dir(root))) == 1


def test_free_run_without_credentials_logs_no_request(root, monkeypatch):
    import pipeline.keywords.dataforseo as dfs
    monkeypatch.setattr(dfs, "load_credentials", lambda files, environ=None: None)
    spy = use_spy(monkeypatch, SpyAll())
    run_for_programme("x", volume="none", root=root)
    assert spy.calls == [] and requests_in(dec_dir(root)) == []


def test_free_run_with_everything_cached_logs_no_request(root, monkeypatch):
    spy = use_spy(monkeypatch, SpyAll())
    plan = dry(root)
    spend().approve(dec_dir(root), "x", 0.05, plan["to_fetch"], caps=caps_of(root))
    run_for_programme("x", volume="live", root=root)             # fills the cache
    n = len(requests_in(dec_dir(root)))
    run_for_programme("x", volume="none", root=root)
    assert len(requests_in(dec_dir(root))) == n and len(spy.calls) == 1


def test_planted_password_never_in_decisions_or_keyword_file(root, monkeypatch):
    # PLANTED: credentials must not leak into the log through requests, approvals or usage.
    use_spy(monkeypatch, SpyAll())
    run_for_programme("x", volume="live", root=root)             # request
    plan = dry(root)
    spend().approve(dec_dir(root), "x", 0.05, plan["to_fetch"], caps=caps_of(root))
    run_for_programme("x", volume="live", root=root)             # spend + spend_used
    text = tree_text(dec_dir(root)) + tree_text(root / "data" / "keywords")
    assert PASSWORD not in text and LOGIN not in text
    assert load_decisions(dec_dir(root), "x")


# ---------- CLI ----------

def test_cli_live_without_approve_usd_is_allowed(monkeypatch):
    import pipeline.keywords.__main__ as cli
    seen = {}

    def fake(slug, volume="none", approve_usd=None, root=None):
        seen.update(slug=slug, volume=volume, approve_usd=approve_usd)
        return {"programme": slug, "keywords": []}
    monkeypatch.setattr(cli, "run_for_programme", fake)
    cli.main(["x", "--volume", "live"])                  # must not raise SystemExit
    assert seen == {"slug": "x", "volume": "live", "approve_usd": None}


# ---------- void approvals (Control rule: older than 7 days, or caps changed) ----------

def test_planted_approval_older_than_7_days_is_void(tmp_path):
    from datetime import datetime, timedelta, timezone
    req = spend().request_approval(tmp_path, "x", plan_of())
    spend().approve(tmp_path, "x", 0.05, ["a b", "c d"], request_id=req["id"])
    later = datetime.now(timezone.utc) + timedelta(days=8)
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131, now=later) is None
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131) is not None


def test_planted_approval_void_when_caps_changed(tmp_path):
    req = spend().request_approval(tmp_path, "x", plan_of())
    spend().approve(tmp_path, "x", 0.05, ["a b", "c d"], request_id=req["id"])
    seen = {k: req["evidence"][k] for k in ("total_cap_usd", "per_run_cap_usd")}
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131, caps=seen) is not None
    changed = {**seen, "total_cap_usd": seen["total_cap_usd"] + 1}
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131, caps=changed) is None


def test_planted_live_run_never_pays_for_keywords_outside_the_approval(root, monkeypatch):
    # PLANTED: approval covers fewer keywords than the shortlist -> those are not sent.
    spy = use_spy(monkeypatch, SpyAll(cost=0.0131))
    kws = [norm(k) for k in dry(root)["to_fetch"]]
    spend().approve(dec_dir(root), "x", 0.05, kws, caps=caps_of(root))
    run_for_programme("x", volume="live", root=root)
    assert set(spy.calls[0]["payload"][0]["keywords"]) <= set(kws)


# ---------- after code review ----------

def test_planted_crash_after_paid_call_still_marks_approval_used(root, monkeypatch):
    # PLANTED: run_keywords raises after the money is spent -> approval must not stay usable.
    spy = use_spy(monkeypatch, SpyAll(cost=0.0131))
    kws = [norm(k) for k in dry(root)["to_fetch"]]
    spend().approve(dec_dir(root), "x", 0.05, kws, caps=caps_of(root))
    import pipeline.keywords.service as svc
    real = svc.validate_keyword_file
    monkeypatch.setattr(svc, "validate_keyword_file", lambda *a, **k: ["boom"])
    with pytest.raises(ValueError):
        run_for_programme("x", volume="live", root=root)
    monkeypatch.setattr(svc, "validate_keyword_file", real)
    assert len(spy.calls) == 1
    assert [d for d in load_decisions(dec_dir(root), "x") if d["action"] == "spend_used"]


def test_planted_terminal_approve_usd_run_logs_no_new_request(root, monkeypatch):
    use_spy(monkeypatch, SpyAll(cost=0.0131))
    run_for_programme("x", volume="live", root=root, approve_usd=0.05)
    assert requests_in(dec_dir(root)) == []


def test_planted_approval_without_caps_is_void_when_caps_are_checked(tmp_path):
    spend().approve(tmp_path, "x", 0.05, ["a b"])                 # no request -> no caps known
    caps = {"total_cap_usd": 0.5, "per_run_cap_usd": 0.05}
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131, caps=caps) is None
    spend().approve(tmp_path, "x", 0.05, ["a b"], caps=caps)       # caps given directly
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131, caps=caps) is not None


@pytest.mark.parametrize("bad", ["0.05", None, True, float("nan")])
def test_planted_forged_bad_amount_is_skipped_not_crash(tmp_path, bad):
    from pipeline.decisions import append_decision
    append_decision(tmp_path, "x", step="seo", subject=SUBJECT, action="approve_spend",
                    who="user", reason="forged", evidence={"amount_usd": bad, "keywords": ["a b"]})
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131) is None


def test_planted_older_approval_does_not_revive_after_newer_one_is_used(tmp_path):
    spend().approve(tmp_path, "x", 0.05, ["a b"])                 # A
    b = spend().approve(tmp_path, "x", 0.05, ["a b"])             # B (newest)
    spend().mark_used(tmp_path, "x", b, 0.0131)
    assert spend().usable_approval(tmp_path, "x", ["a b"], 0.0131) is None


def test_planted_second_approval_for_same_request_is_refused(tmp_path):
    # PLANTED: double click from two tabs -> the second approve() must not write a line.
    req = spend().request_approval(tmp_path, "x", plan_of())
    spend().approve(tmp_path, "x", 0.05, ["a b", "c d"], request_id=req["id"])
    before = load_decisions(tmp_path, "x")
    with pytest.raises(ValueError, match="already"):
        spend().approve(tmp_path, "x", 0.05, ["a b", "c d"], request_id=req["id"])
    assert load_decisions(tmp_path, "x") == before


def test_planted_approval_for_unknown_request_is_refused(tmp_path):
    with pytest.raises(ValueError):
        spend().approve(tmp_path, "x", 0.05, ["a b"], request_id="d_doesnotexist")


def test_planted_old_hold_is_upgraded_once_to_exception(tmp_path, monkeypatch):
    # PLANTED: a request written as "hold" before spend_approval existed must become an inbox
    # exception (once) when the kind exists; re-runs must not keep returning the old hold.
    import pipeline.keywords.spend as sp
    monkeypatch.setattr(sp, "EXCEPTION_KINDS", ("budget_cap",))
    hold = sp.request_approval(tmp_path, "x", plan_of())
    assert hold["action"] == "hold"
    monkeypatch.setattr(sp, "EXCEPTION_KINDS", ("budget_cap", "spend_approval"))
    exc = sp.request_approval(tmp_path, "x", plan_of())
    assert exc["action"] == "exception" and exc["exception_kind"] == "spend_approval"
    assert exc["overrules"] == hold["id"] and exc["evidence"] == hold["evidence"]
    n = len(load_decisions(tmp_path, "x"))
    assert sp.request_approval(tmp_path, "x", plan_of())["id"] == exc["id"]
    assert len(load_decisions(tmp_path, "x")) == n
    assert exc["id"] in {e["id"] for e in open_exceptions(load_decisions(tmp_path, "x"))}


# ---------- decline (user: "Skip, ask again in 30 days") ----------

def test_decline_closes_the_request_and_logs_user_decision(tmp_path):
    req = spend().request_approval(tmp_path, "x", plan_of())
    rec = spend().decline(tmp_path, "x", req["id"])
    assert (rec["who"], rec["action"], rec["overrules"]) == ("user", "decline_spend", req["id"])
    assert rec["evidence"]["keywords"] == req["evidence"]["keywords"]
    assert req["id"] not in {e["id"] for e in open_exceptions(load_decisions(tmp_path, "x"))}


def test_planted_same_keywords_not_asked_again_within_quiet_days(tmp_path):
    from datetime import datetime, timedelta, timezone
    req = spend().request_approval(tmp_path, "x", plan_of())
    spend().decline(tmp_path, "x", req["id"])
    assert spend().request_approval(tmp_path, "x", plan_of(), quiet_days=30) is None
    later = datetime.now(timezone.utc) + timedelta(days=31)
    again = spend().request_approval(tmp_path, "x", plan_of(), quiet_days=30, now=later)
    assert again is not None and again["id"] != req["id"]


def test_changed_keyword_set_asks_at_once_after_decline(tmp_path):
    req = spend().request_approval(tmp_path, "x", plan_of())
    spend().decline(tmp_path, "x", req["id"])
    new = spend().request_approval(tmp_path, "x", plan_of(keywords=("a b", "c d", "e f")),
                                   quiet_days=30)
    assert new is not None


@pytest.mark.parametrize("first", ["approve", "decline"])
@pytest.mark.parametrize("second", ["approve", "decline"])
def test_planted_second_answer_on_closed_request_raises(tmp_path, first, second):
    req = spend().request_approval(tmp_path, "x", plan_of())
    answer = {"approve": lambda: spend().approve(tmp_path, "x", 0.05, ["a b", "c d"],
                                                 request_id=req["id"]),
              "decline": lambda: spend().decline(tmp_path, "x", req["id"])}
    answer[first]()
    before = load_decisions(tmp_path, "x")
    with pytest.raises(ValueError, match="already"):
        answer[second]()
    assert load_decisions(tmp_path, "x") == before


def test_planted_decline_unknown_request_raises(tmp_path):
    with pytest.raises(ValueError):
        spend().decline(tmp_path, "x", "d_doesnotexist")


def test_planted_declined_keywords_never_get_a_number_and_are_marked(root, monkeypatch):
    # PLANTED: after a decline, a free run writes volume None + volume_source "declined"
    # for those keywords (never 0, never a guess) and asks nothing.
    use_spy(monkeypatch, SpyAll())
    run_for_programme("x", volume="none", root=root)
    req = requests_in(dec_dir(root))[-1]
    spend().decline(dec_dir(root), "x", req["id"])
    run_for_programme("x", volume="none", root=root)
    rows = {norm(k["keyword"]): k for k in keyword_file(root)["keywords"]}
    marked = [rows[k] for k in req["evidence"]["keywords"] if k in rows]
    assert marked and all(k["volume"] is None and k["volume_source"] == "declined" for k in marked)
    assert len([r for r in requests_in(dec_dir(root)) if r["id"] != req["id"]
                and r["action"] in ("exception", "hold")
                and r["id"] not in {d.get("overrules") for d in load_decisions(dec_dir(root), "x")}]) == 0


def test_planted_declined_live_run_sends_nothing(root, monkeypatch):
    spy = use_spy(monkeypatch, SpyAll())
    run_for_programme("x", volume="none", root=root)
    spend().decline(dec_dir(root), "x", requests_in(dec_dir(root))[-1]["id"])
    run_for_programme("x", volume="live", root=root)
    assert spy.calls == []


def test_volume_number_with_declined_source_is_flagged():
    from pipeline.keywords.service import validate_keyword_file
    from tests.test_keywords_service import FACTS as F, ALLOWED as A, SECTION_KEYS as S, kw, doc, decision
    d = doc(kw(volume=500, volume_source="declined"))
    probs = validate_keyword_file(d, S, [decision(k["keyword"]) for k in d["keywords"]], F, A)
    assert any("volume" in p for p in probs)


# ---------- decline, after code review ----------

def test_planted_newer_approval_wins_over_older_decline(tmp_path):
    req = spend().request_approval(tmp_path, "x", plan_of())
    spend().decline(tmp_path, "x", req["id"])
    assert "a b" in spend().declined_keywords(tmp_path, "x")
    req2 = spend().request_approval(tmp_path, "x", plan_of(keywords=("a b", "e f")))
    spend().approve(tmp_path, "x", 0.05, ["a b", "e f"], request_id=req2["id"])
    assert "a b" not in spend().declined_keywords(tmp_path, "x")


def test_planted_answer_on_replaced_hold_id_raises(tmp_path, monkeypatch):
    import pipeline.keywords.spend as sp
    monkeypatch.setattr(sp, "EXCEPTION_KINDS", ("budget_cap",))
    hold = sp.request_approval(tmp_path, "x", plan_of())
    monkeypatch.setattr(sp, "EXCEPTION_KINDS", ("budget_cap", "spend_approval"))
    exc = sp.request_approval(tmp_path, "x", plan_of())
    with pytest.raises(ValueError):
        sp.decline(tmp_path, "x", hold["id"])
    with pytest.raises(ValueError):
        sp.approve(tmp_path, "x", 0.05, ["a b", "c d"], request_id=hold["id"])
    sp.decline(tmp_path, "x", exc["id"])                          # the open one works


def test_planted_new_request_closes_the_older_open_one(tmp_path):
    old = spend().request_approval(tmp_path, "x", plan_of())
    new = spend().request_approval(tmp_path, "x", plan_of(keywords=("a b", "z z")))
    open_ids = {e["id"] for e in open_exceptions(load_decisions(tmp_path, "x"))}
    open_holds = [d for d in requests_in(tmp_path) if d["action"] == "hold" and d["id"] not in
                  {x.get("overrules") for x in load_decisions(tmp_path, "x")}]
    assert old["id"] not in open_ids | {d["id"] for d in open_holds}
    assert new["id"] in open_ids | {d["id"] for d in open_holds}


def test_planted_request_after_decline_covers_only_new_keywords(root, monkeypatch):
    use_spy(monkeypatch, SpyAll())
    run_for_programme("x", volume="none", root=root)
    req = requests_in(dec_dir(root))[-1]
    spend().decline(dec_dir(root), "x", req["id"])
    plan = run_for_programme("x", volume="dry-run", root=root)["dry_run"]
    assert not set(norm(k) for k in plan["to_fetch"]) & set(req["evidence"]["keywords"])


def test_planted_terminal_approve_usd_never_pays_for_declined(root, monkeypatch):
    spy = use_spy(monkeypatch, SpyAll())
    run_for_programme("x", volume="none", root=root)
    req = requests_in(dec_dir(root))[-1]
    spend().decline(dec_dir(root), "x", req["id"])
    run_for_programme("x", volume="live", root=root, approve_usd=0.05)
    sent = {k for c in spy.calls for k in c["payload"][0]["keywords"]}
    assert not sent & set(req["evidence"]["keywords"])


def test_decline_older_than_quiet_days_no_longer_counts(tmp_path):
    from datetime import datetime, timedelta, timezone
    req = spend().request_approval(tmp_path, "x", plan_of())
    spend().decline(tmp_path, "x", req["id"])
    later = datetime.now(timezone.utc) + timedelta(days=31)
    assert spend().declined_keywords(tmp_path, "x", 30, now=later) == set()


def test_malformed_decline_line_is_ignored(tmp_path):
    from pipeline.decisions import append_decision
    append_decision(tmp_path, "x", step="seo", subject=SUBJECT, action="decline_spend",
                    who="user", reason="odd", evidence={"keywords": "not a list"})
    assert spend().declined_keywords(tmp_path, "x") == set()


def test_approve_logs_the_users_typed_reason(tmp_path):
    req = spend().request_approval(tmp_path, "x", plan_of())
    rec = spend().approve(tmp_path, "x", 0.05, ["a b", "c d"], request_id=req["id"],
                          reason="Need volumes before the launch")
    assert rec["reason"] == "Need volumes before the launch"


def test_approve_without_reason_keeps_the_default_text(tmp_path):
    rec = spend().approve(tmp_path, "x", 0.05, ["a b"], reason="   ")
    assert rec["reason"].startswith("The user approved up to $0.0500")
