"""DataForSEO search-volume provider with a hard budget (tests written first, 2026-12-02).

No test touches the network: an autouse fixture makes every httpx call raise. Credentials in
tests are the fake pair test-login / test-pass-123. Planted errors are built inline and marked
PLANTED with what they plant.
"""
import json

import httpx
import pytest

from pipeline import decisions as decisions_mod
from pipeline.decisions import load_decisions
from pipeline.keywords.dataforseo import (Budget, DataForSEOProvider, VolumeCache,
                                          estimate_cost, load_credentials)
from pipeline.keywords.volume import NoVolumeProvider, apply_volumes
from pipeline.keywords import run_for_programme
from pipeline.keywords.service import run_keywords
from tests.test_keywords_service import (ALLOWED, FACTS, PROG, SECTION_KEYS, TEMPLATES, NOW,
                                         faq_html)  # noqa: F401  (fixtures reused below)
from tests.test_keywords_service import facts_path, sources  # noqa: F401  (pytest fixtures)

LOGIN, PASSWORD = "test-login", "test-pass-123"
PRICE = {"per_task": 0.012, "per_keyword": 0.00012}
URL = "https://api.dataforseo.test/v3/keywords_data/google_ads/search_volume/live"
CFG = {"endpoint": URL, "location_code": 2276, "language_code": "de", "price_usd": PRICE,
       "max_keyword_chars": 80, "max_keyword_words": 10}
TODAY = "2026-12-02"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network in tests")
    monkeypatch.setattr(httpx, "post", boom)
    monkeypatch.setattr(httpx, "get", boom)
    monkeypatch.setattr(httpx.Client, "send", boom)


# ---------- helpers ----------

def api_response(volumes, cost=0.0131, status=20000, task_status=20000):
    """volumes: {keyword: volume or None}. Mirrors the shape named in the spec."""
    items = [{"keyword": k.lower(), "keyword_info": {"search_volume": v,
                                                       "monthly_searches": [{"year": 2026, "month": 11, "search_volume": v}]}}
             for k, v in volumes.items()]
    return {"status_code": status, "cost": cost,
            "tasks": [{"status_code": task_status, "result": [{"items": items}]}]}


class Spy:
    """Fake transport. Records every call; answers from `volumes` (missing keys -> no item)."""
    def __init__(self, volumes=None, cost=0.0131, **kw):
        self.calls, self.volumes, self.cost, self.kw = [], volumes or {}, cost, kw

    def __call__(self, url, payload, auth):
        self.calls.append({"url": url, "payload": payload, "auth": auth})
        asked = payload[0]["keywords"]
        vols = {k: self.volumes[k] for k in asked if k in self.volumes}
        return api_response(vols, cost=self.cost, **self.kw)


class Raising:
    def __init__(self):
        self.calls = 0

    def __call__(self, url, payload, auth):
        self.calls += 1
        raise RuntimeError("connection reset")


def make(tmp_path, transport, *, creds=(LOGIN, PASSWORD), total=0.50, per_run=0.10, dry_run=False,
         max_age=30, today=TODAY, spent=0.0):
    tmp_path.mkdir(parents=True, exist_ok=True)
    ledger = tmp_path / "ledger.jsonl"
    if spent:
        ledger.write_text(json.dumps({"at": "2026-12-01", "cost_usd": spent, "estimate_usd": spent,
                                      "n_keywords": 1, "note": ""}) + "\n", encoding="utf-8")
    budget = Budget(ledger, total, per_run)
    cache = VolumeCache(tmp_path / "cache", max_age, 2276, "de")
    return DataForSEOProvider(CFG, creds, budget, cache, transport=transport, today=today,
                              dry_run=dry_run)


def tree_text(root):
    return "\n".join(p.read_text(encoding="utf-8") for p in root.rglob("*") if p.is_file())


# ---------- estimate_cost ----------

def test_estimate_cost_zero_keywords_is_zero():
    assert estimate_cost(0, PRICE) == 0.0


def test_estimate_cost_twenty_keywords():
    assert estimate_cost(20, PRICE) == 0.0144


# ---------- load_credentials ----------

def test_credentials_from_env_file(tmp_path):
    f = tmp_path / ".env"
    f.write_text(f"DATAFORSEO_LOGIN={LOGIN}\nDATAFORSEO_PASSWORD={PASSWORD}\n", encoding="utf-8")
    assert load_credentials([f], environ={}) == (LOGIN, PASSWORD)


def test_credentials_environ_wins_over_file(tmp_path):
    f = tmp_path / ".env"
    f.write_text("DATAFORSEO_LOGIN=file-login\nDATAFORSEO_PASSWORD=file-pass\n", encoding="utf-8")
    env = {"DATAFORSEO_LOGIN": LOGIN, "DATAFORSEO_PASSWORD": PASSWORD}
    assert load_credentials([f], environ=env) == (LOGIN, PASSWORD)


def test_credentials_first_file_with_both_keys_wins(tmp_path):
    a, b = tmp_path / "a.env", tmp_path / "b.env"
    a.write_text(f"DATAFORSEO_LOGIN={LOGIN}\n", encoding="utf-8")       # only one key
    b.write_text(f"DATAFORSEO_LOGIN=b-login\nDATAFORSEO_PASSWORD=b-pass\n", encoding="utf-8")
    assert load_credentials([a, b], environ={}) == ("b-login", "b-pass")


def test_planted_credentials_password_missing_in_file(tmp_path):
    # PLANTED: env file has the login but no password -> must be None, not a half pair.
    f = tmp_path / ".env"
    f.write_text(f"DATAFORSEO_LOGIN={LOGIN}\n", encoding="utf-8")
    assert load_credentials([f], environ={}) is None


def test_planted_credentials_empty_value(tmp_path):
    # PLANTED: password key present but empty.
    f = tmp_path / ".env"
    f.write_text(f"DATAFORSEO_LOGIN={LOGIN}\nDATAFORSEO_PASSWORD=\n", encoding="utf-8")
    assert load_credentials([f], environ={}) is None


def test_planted_credentials_no_files_no_environ(tmp_path):
    # PLANTED: nothing anywhere.
    assert load_credentials([tmp_path / "missing.env"], environ={}) is None


# ---------- Budget ----------

def test_budget_spent_zero_without_file(tmp_path):
    assert Budget(tmp_path / "none.jsonl", 0.5, 0.1).spent() == 0


def test_budget_records_and_sums(tmp_path):
    b = Budget(tmp_path / "l.jsonl", 0.5, 0.1)
    b.record(0.0131, 0.0144, 20, "run a")
    b.record(0.01, 0.01, 5)
    assert b.spent() == pytest.approx(0.0231)
    line = json.loads((tmp_path / "l.jsonl").read_text().splitlines()[0])
    assert {"at", "cost_usd", "estimate_usd", "n_keywords", "note"} <= set(line)
    assert line["cost_usd"] == 0.0131 and line["n_keywords"] == 20


def test_budget_ok_returns_none(tmp_path):
    assert Budget(tmp_path / "l.jsonl", 0.5, 0.1).block_reason(0.0144) is None


def test_planted_budget_over_total(tmp_path):
    # PLANTED: 0.49 already spent, cap 0.50, estimate 0.0144 -> total cap would be passed.
    b = Budget(tmp_path / "l.jsonl", 0.50, 0.10)
    b.record(0.49, 0.49, 100)
    assert "total" in b.block_reason(0.0144)


def test_planted_budget_over_per_run(tmp_path):
    # PLANTED: estimate above the per-run cap.
    assert "per-run" in Budget(tmp_path / "l.jsonl", 0.50, 0.01).block_reason(0.0144)


# ---------- VolumeCache ----------

def test_cache_roundtrip_case_insensitive(tmp_path):
    c = VolumeCache(tmp_path / "c", 30, 2276, "de")
    c.put("X-Kurs Kosten", 90, [{"month": 1}], "2026-12-01")
    hit = c.get("x-kurs kosten", TODAY)
    assert hit == {"volume": 90, "monthly": [{"month": 1}], "fetched_at": "2026-12-01"}


def test_cache_miss_is_none(tmp_path):
    assert VolumeCache(tmp_path / "c", 30, 2276, "de").get("nope", TODAY) is None


def test_cache_no_data_is_a_hit(tmp_path):
    c = VolumeCache(tmp_path / "c", 30, 2276, "de")
    c.put("selten", None, [], "2026-12-01")
    hit = c.get("selten", TODAY)
    assert hit is not None and hit["volume"] is None


def test_cache_too_old_is_miss(tmp_path):
    c = VolumeCache(tmp_path / "c", 30, 2276, "de")
    c.put("alt", 10, [], "2026-10-01")
    assert c.get("alt", TODAY) is None


# ---------- provider: plan ----------

def test_plan_shape_and_no_transport_call(tmp_path):
    spy = Spy({"a": 1})
    p = make(tmp_path, spy)
    plan = p.plan(["a", "b"])
    assert plan["endpoint"] == URL and plan["requested"] == 2 and plan["cached"] == 0
    assert plan["to_fetch"] == ["a", "b"] and plan["too_long"] == []
    assert plan["estimate_usd"] == estimate_cost(2, PRICE)
    assert plan["spent_usd"] == 0 and plan["total_cap_usd"] == 0.50 and plan["per_run_cap_usd"] == 0.10
    assert plan["remaining_usd"] == pytest.approx(0.50)
    assert plan["would_send"] is True and plan["block_reason"] is None
    assert spy.calls == []


def test_plan_counts_cached_and_too_long(tmp_path):
    p = make(tmp_path, Spy())
    p.cache.put("a", 5, [], "2026-12-01")
    plan = p.plan(["a", "b", "w " * 11])
    assert plan["cached"] == 1 and plan["to_fetch"] == ["b"] and len(plan["too_long"]) == 1


def test_plan_nothing_to_fetch_has_no_block_reason(tmp_path):
    p = make(tmp_path, Spy())
    p.cache.put("a", 5, [], "2026-12-01")
    plan = p.plan(["a"])
    assert plan["would_send"] is False and plan["block_reason"] is None and plan["estimate_usd"] == 0


def test_plan_reasons(tmp_path):
    assert make(tmp_path, Spy(), creds=None).plan(["a"])["block_reason"] == "no credentials"
    assert make(tmp_path / "d", Spy(), dry_run=True).plan(["a"])["block_reason"] == "dry run"
    over = make(tmp_path / "o", Spy(), total=0.50, spent=0.49).plan(["a"] * 1)
    assert "total" in over["block_reason"] and over["would_send"] is False


# ---------- provider: lookup, known good ----------

def test_one_call_for_n_keywords(tmp_path):
    spy = Spy({f"k{i}": 10 + i for i in range(20)})
    p = make(tmp_path, spy)
    got = p.lookup([f"k{i}" for i in range(20)])
    assert len(spy.calls) == 1
    call = spy.calls[0]
    assert call["url"] == URL and call["auth"] == (LOGIN, PASSWORD)
    assert call["payload"] == [{"keywords": [f"k{i}" for i in range(20)],
                                "location_code": 2276, "language_code": "de"}]
    assert got == {f"k{i}": 10 + i for i in range(20)}
    assert p.answered == set(got)


def test_response_cost_is_recorded_and_summed(tmp_path):
    p = make(tmp_path, Spy({"a": 1}, cost=0.0131))
    p.lookup(["a"])
    p.budget.record(0.01, 0.01, 1)
    assert p.budget.spent() == pytest.approx(0.0231)
    lines = [json.loads(l) for l in (tmp_path / "ledger.jsonl").read_text().splitlines()]
    assert lines[0]["note"].startswith("pending")             # counted before the call
    assert lines[1]["actual_usd"] == 0.0131 and lines[1]["n_keywords"] == 1


def test_second_lookup_comes_from_cache_free(tmp_path):
    spy = Spy({"a": 7, "b": 8})
    p = make(tmp_path, spy)
    p.lookup(["a", "b"])
    spent = p.budget.spent()
    got = p.lookup(["a", "b"])
    assert len(spy.calls) == 1 and got == {"a": 7, "b": 8}
    assert p.budget.spent() == spent


def test_cache_older_than_max_age_is_refetched(tmp_path):
    spy = Spy({"a": 9})
    p = make(tmp_path, spy, max_age=30)
    p.cache.put("a", 1, [], "2026-10-01")
    assert p.lookup(["a"]) == {"a": 9}
    assert len(spy.calls) == 1


def test_missing_item_is_none_and_cached_as_hit(tmp_path):
    spy = Spy({"a": 5})                      # "b" has no item in the response
    p = make(tmp_path, spy)
    assert p.lookup(["a", "b"]) == {"a": 5, "b": None}
    assert p.answered == {"a", "b"}
    assert p.cache.get("b", TODAY) is not None
    p.lookup(["a", "b"])
    assert len(spy.calls) == 1


def test_keyword_match_is_case_insensitive(tmp_path):
    spy = Spy({"x-kurs kosten": 70})         # API lowercases
    p = make(tmp_path, spy)
    assert p.lookup(["X-Kurs Kosten"]) == {"X-Kurs Kosten": 70}


def test_api_error_status_records_cost_and_returns_none(tmp_path):
    spy = Spy({"a": 5}, status=40501, task_status=40501, cost=0.0)
    p = make(tmp_path, spy)
    assert p.lookup(["a"]) == {"a": None}
    assert [e["kind"] for e in p.events] == ["api_error"]
    assert (tmp_path / "ledger.jsonl").exists()
    assert p.cache.get("a", TODAY) is None
    assert "a" not in p.answered


def test_task_level_error_is_api_error_too(tmp_path):
    spy = Spy({"a": 5}, task_status=40400)
    p = make(tmp_path, spy)
    assert p.lookup(["a"]) == {"a": None}
    assert p.events[0]["kind"] == "api_error"


def test_cost_falls_back_to_estimate_when_not_a_number(tmp_path):
    spy = Spy({"a": 5}, cost=None)
    p = make(tmp_path, spy)
    p.lookup(["a"])
    assert p.budget.spent() == pytest.approx(estimate_cost(1, PRICE))


# ---------- provider: lookup, planted ----------

def test_planted_over_total_budget_sends_nothing(tmp_path):
    # PLANTED: 0.49 spent, cap 0.50, estimate 0.0144 -> must not call the API.
    spy = Spy({f"k{i}": 1 for i in range(20)})
    p = make(tmp_path, spy, total=0.50, spent=0.49)
    kws = [f"k{i}" for i in range(20)]
    got = p.lookup(kws)
    assert spy.calls == [] and got == {k: None for k in kws}
    assert "total" in p.plan(kws)["block_reason"]
    assert [e["kind"] for e in p.events] == ["budget_cap"]
    assert p.budget.spent() == pytest.approx(0.49)


def test_planted_per_run_cap_sends_nothing(tmp_path):
    # PLANTED: many keywords, tiny per-run cap.
    spy = Spy()
    p = make(tmp_path, spy, per_run=0.001)
    kws = [f"k{i}" for i in range(50)]
    assert p.lookup(kws) == {k: None for k in kws}
    assert spy.calls == []
    assert "per-run" in p.plan(kws)["block_reason"]
    assert p.events[0]["kind"] == "budget_cap"


def test_planted_no_credentials_sends_nothing(tmp_path):
    # PLANTED: credentials None.
    spy = Spy({"a": 1})
    p = make(tmp_path, spy, creds=None)
    assert p.lookup(["a"]) == {"a": None}
    assert spy.calls == []
    assert [e["kind"] for e in p.events] == ["no_credentials"]
    assert not (tmp_path / "ledger.jsonl").exists()


@pytest.mark.parametrize("bad", ["viel", -3, 90.0, True])
def test_planted_bad_volume_refused_and_not_paid_twice(tmp_path, bad):
    # PLANTED: API returns a volume that is not a non-negative int. It is refused (no number
    # reaches the file) but the paid answer is cached as "no data", so a re-run costs $0.
    spy = Spy({"a": bad, "b": 4})
    p = make(tmp_path, spy)
    assert p.lookup(["a", "b"]) == {"a": None, "b": 4}
    assert "bad_value" in [e["kind"] for e in p.events]
    assert p.cache.get("a", TODAY)["volume"] is None
    p.lookup(["a", "b"])
    assert len(spy.calls) == 1


def test_planted_transport_exception_assumes_charged(tmp_path):
    # PLANTED: the transport blows up; we cannot know if we were charged.
    t = Raising()
    p = make(tmp_path, t)
    assert p.lookup(["a", "b"]) == {"a": None, "b": None}
    assert t.calls == 1                                       # never retries
    line = json.loads((tmp_path / "ledger.jsonl").read_text().splitlines()[0])
    assert line["cost_usd"] == estimate_cost(2, PRICE)
    assert "unknown, assumed charged" in line["note"]
    assert p.cache.get("a", TODAY) is None and p.cache.get("b", TODAY) is None
    assert [e["kind"] for e in p.events] == ["api_error"]


def test_planted_too_long_keywords_not_sent(tmp_path):
    # PLANTED: one keyword over 80 chars, one over 10 words.
    long_chars, long_words = "a" * 81, " ".join(["wort"] * 11)
    spy = Spy({"ok": 3})
    p = make(tmp_path, spy)
    got = p.lookup(["ok", long_chars, long_words])
    sent = spy.calls[0]["payload"][0]["keywords"]
    assert sent == ["ok"]
    assert got == {"ok": 3, long_chars: None, long_words: None}
    assert [e["kind"] for e in p.events].count("too_long") >= 1
    assert long_chars not in p.answered and long_words not in p.answered


def test_planted_dry_run_sends_nothing_writes_nothing(tmp_path):
    # PLANTED: dry run must not call, must not touch the ledger, but still show an estimate.
    spy = Spy({"a": 1})
    p = make(tmp_path, spy, dry_run=True)
    plan = p.plan(["a", "b"])
    assert plan["estimate_usd"] == estimate_cost(2, PRICE) and plan["would_send"] is False
    assert p.lookup(["a", "b"]) == {"a": None, "b": None}
    assert spy.calls == []
    assert not (tmp_path / "ledger.jsonl").exists()
    assert [e["kind"] for e in p.events] == ["dry_run"]


def test_planted_password_never_leaks_from_provider(tmp_path):
    # PLANTED: secret must not show up in ledger, cache files, events or plan.
    p = make(tmp_path, Spy({"a": 1}))
    plan = p.plan(["a"])
    p.lookup(["a"])
    blob = tree_text(tmp_path) + json.dumps(p.events) + json.dumps(plan)
    assert PASSWORD not in blob
    t = make(tmp_path / "e", Raising())
    t.lookup(["a"])
    assert PASSWORD not in tree_text(tmp_path / "e") + json.dumps(t.events)


# ---------- apply_volumes: only ----------

class Answering:
    name = "fake"

    def __init__(self, answered=None):
        self.asked = None
        if answered is not None:
            self.answered = answered

    def lookup(self, keywords):
        self.asked = list(keywords)
        return {k: 5 for k in keywords}


def test_apply_volumes_only_asks_subset():
    prov = Answering()
    out = apply_volumes([{"keyword": "a"}, {"keyword": "b"}], prov, only={"a"})
    assert prov.asked == ["a"]
    assert (out[0]["volume"], out[0]["volume_source"]) == (5, "fake")
    assert (out[1]["volume"], out[1]["volume_source"]) == (None, "none")


def test_apply_volumes_source_none_when_not_answered():
    prov = Answering(answered={"a"})
    out = apply_volumes([{"keyword": "a"}, {"keyword": "b"}], prov)
    assert out[0]["volume_source"] == "fake" and out[1]["volume_source"] == "none"


def test_apply_volumes_default_asks_all():
    prov = Answering()
    apply_volumes([{"keyword": "a"}, {"keyword": "b"}], prov)
    assert prov.asked == ["a", "b"]


# ---------- run_for_programme ----------

def test_planted_run_for_programme_unknown_slug(tmp_path):
    # PLANTED: slug that is not a programme.
    with pytest.raises(ValueError):
        run_for_programme("no-such-programme-xyz")


def test_planted_run_for_programme_bad_volume_mode():
    # PLANTED: volume mode outside none / dry-run / live.
    with pytest.raises(ValueError):
        run_for_programme("x", volume="turbo")


# ---------- run_keywords with the provider ----------

def run(tmp_path, sources, facts_path, provider, **kw):
    return run_keywords(
        PROG, facts_path=facts_path, sources_dir=sources, templates=TEMPLATES,
        section_keys=SECTION_KEYS, allowed_statuses=ALLOWED, provider=provider,
        out_dir=tmp_path / "out", decisions_dir=tmp_path / "dec", now=NOW, **kw)


def vol_decisions(tmp_path):
    return [d for d in load_decisions(tmp_path / "dec", "x")
            if d["step"] == "seo" and d["subject"] == "search_volume"]


def test_run_keywords_writes_dataforseo_volumes(tmp_path, sources, facts_path):
    spy = Spy({"x-kurs studieren": 880, "x-kurs fernstudium": 40})
    p = make(tmp_path, spy)
    doc = run(tmp_path, sources, facts_path, p)
    by = {k["keyword"]: k for k in doc["keywords"]}
    assert by["x-kurs studieren"]["volume"] == 880
    assert by["x-kurs studieren"]["volume_source"] == "dataforseo"
    assert by["x-kurs fernstudium"]["volume"] == 40
    # asked but no data: still answered by the provider, volume None
    no_data = [k for k in doc["keywords"] if k["volume"] is None]
    assert all(k["volume_source"] in ("dataforseo", "none") for k in no_data)
    on_disk = json.loads((tmp_path / "out" / "x.json").read_text(encoding="utf-8"))
    assert on_disk == doc


def test_run_keywords_not_asked_keywords_have_none(tmp_path, sources, facts_path):
    spy = Spy({"x-kurs studieren": 880})
    p = make(tmp_path, spy)
    doc = run(tmp_path, sources, facts_path, p, max_keywords=1)
    assert len(spy.calls) == 1 and len(spy.calls[0]["payload"][0]["keywords"]) == 1
    rest = [k for k in doc["keywords"] if k["keyword"] != "x-kurs studieren"]
    assert rest and all(k["volume"] is None and k["volume_source"] == "none" for k in rest)


def test_planted_unbacked_candidates_never_sent(tmp_path, sources, facts_path):
    # PLANTED: "x-kurs kosten" (price fact is needs_review) and "x-kurs dual" (no Dual model)
    # are candidates without usable facts; they must never reach the provider.
    spy = Spy({})
    run(tmp_path, sources, facts_path, make(tmp_path, spy))
    sent = [k.lower() for c in spy.calls for k in c["payload"][0]["keywords"]]
    assert sent, "backed keywords should have been sent"
    assert "x-kurs kosten" not in sent and "x-kurs dual" not in sent


def test_planted_no_credentials_run_has_gap_and_no_volumes(tmp_path, sources, facts_path):
    # PLANTED: provider without credentials inside a full run.
    spy = Spy({"x-kurs studieren": 880})
    doc = run(tmp_path, sources, facts_path, make(tmp_path, spy, creds=None))
    assert spy.calls == []
    assert doc["keywords"] and all(k["volume"] is None for k in doc["keywords"])
    assert all(k["volume_source"] == "none" for k in doc["keywords"])
    gaps = [d for d in vol_decisions(tmp_path) if d["action"] == "gap"]
    assert gaps and gaps[-1]["who"] == "pipeline"


def test_planted_budget_cap_run_is_logged(tmp_path, sources, facts_path):
    # PLANTED: budget already used up -> no call, decision on subject search_volume.
    spy = Spy({"x-kurs studieren": 880})
    doc = run(tmp_path, sources, facts_path, make(tmp_path, spy, total=0.50, spent=0.50))
    assert spy.calls == [] and all(k["volume"] is None for k in doc["keywords"])
    decs = [d for d in vol_decisions(tmp_path) if d["action"] != "gap"]
    assert decs
    if "budget_cap" in decisions_mod.EXCEPTION_KINDS:
        assert any(d["action"] == "exception" and d.get("exception_kind") == "budget_cap" for d in decs)
    else:
        assert any(d["action"] == "hold" for d in decs)


def test_planted_api_error_run_is_held(tmp_path, sources, facts_path):
    # PLANTED: transport raises inside a full run -> hold decision, no volumes, no cache.
    t = Raising()
    doc = run(tmp_path, sources, facts_path, make(tmp_path, t))
    assert t.calls == 1 and all(k["volume"] is None for k in doc["keywords"])
    assert any(d["action"] == "hold" for d in vol_decisions(tmp_path))
    assert not (tmp_path / "cache").exists() or not any((tmp_path / "cache").rglob("*.json"))


def test_planted_password_never_in_run_outputs(tmp_path, sources, facts_path):
    # PLANTED: after a full run the secret is in no file we wrote.
    run(tmp_path, sources, facts_path, make(tmp_path, Spy({"x-kurs studieren": 880})))
    run(tmp_path / "second", sources, facts_path, make(tmp_path / "second", Raising()))
    assert PASSWORD not in tree_text(tmp_path)


# ---------- after code review ----------

class Interrupt:
    def __call__(self, url, payload, auth):
        raise KeyboardInterrupt


def test_planted_interrupted_call_is_already_counted(tmp_path):
    # PLANTED: Ctrl-C during the call. The money must already be in the ledger.
    p = make(tmp_path, Interrupt())
    with pytest.raises(KeyboardInterrupt):
        p.lookup(["a", "b"])
    assert p.budget.spent() == pytest.approx(estimate_cost(2, PRICE))


def test_planted_real_cost_far_above_estimate_blocks_next_call(tmp_path):
    # PLANTED: price in config is wrong (real cost 3x estimate) -> no further calls.
    spy = Spy({"a": 1}, cost=estimate_cost(1, PRICE) * 3)
    p = make(tmp_path, spy)
    p.lookup(["a"])
    assert "price check" in p.plan(["b"])["block_reason"]
    p.lookup(["b"])
    assert len(spy.calls) == 1


def test_planted_estimate_above_approved_amount_is_not_sent(tmp_path):
    # PLANTED: the user approved $0.0130, the estimate is higher -> no call.
    spy = Spy({"a": 1})
    p = make(tmp_path, spy)
    p.approved_usd = 0.0001
    p.lookup(["a"])
    assert spy.calls == [] and p.events[0]["kind"] == "budget_cap"
    assert "approved" in p.plan(["a"])["block_reason"]


def test_planted_spaces_and_case_are_one_keyword(tmp_path):
    # PLANTED: " X-Kurs  Kosten " and "x-kurs kosten" are the same keyword: one entry, one answer.
    spy = Spy({"x-kurs kosten": 70})
    p = make(tmp_path, spy)
    got = p.lookup([" X-Kurs  Kosten ", "x-kurs kosten"])
    assert spy.calls[0]["payload"][0]["keywords"] == ["x-kurs kosten"]
    assert got == {" X-Kurs  Kosten ": 70, "x-kurs kosten": 70}


def test_planted_empty_answer_is_not_cached(tmp_path):
    # PLANTED: status OK but no items at all -> not cached as "no data" for 30 days.
    spy = Spy({})
    p = make(tmp_path, spy)
    assert p.lookup(["a"]) == {"a": None}
    assert p.cache.get("a", TODAY) is None and p.events[0]["kind"] == "api_error"


def test_planted_password_not_in_repr_or_plan(tmp_path):
    p = make(tmp_path, Spy())
    assert PASSWORD not in repr(p) and PASSWORD not in str(p.plan(["a"]))


def test_dollar_sign_in_password_is_kept(tmp_path):
    f = tmp_path / ".env"
    f.write_text("DATAFORSEO_LOGIN=l\nDATAFORSEO_PASSWORD=ab$HOME\n", encoding="utf-8")
    assert load_credentials([f], environ={}) == ("l", "ab$HOME")


def test_planted_cache_only_mode_keeps_paid_volumes_and_never_calls(tmp_path):
    # PLANTED: the free default run must not throw away volumes already paid for.
    spy = Spy({"a": 7})
    p = make(tmp_path, spy)
    p.lookup(["a"])
    free = make(tmp_path, spy)
    free.cache_only = True
    assert free.lookup(["a", "b"]) == {"a": 7, "b": None}
    assert len(spy.calls) == 1 and "a" in free.answered and "b" not in free.answered
    assert [e["kind"] for e in free.events] == ["cache_only"]


def test_planted_cache_only_survives_broken_ledger_and_keeps_old_volumes(tmp_path):
    # PLANTED: free mode must not read the ledger (a broken line must not crash it) and must
    # keep a paid volume even after cache_days.
    p = make(tmp_path, Spy({}), max_age=30)
    p.cache.put("a", 12, [], "2026-01-01")                    # older than 30 days
    (tmp_path / "ledger.jsonl").write_text("{broken\n", encoding="utf-8")
    p.cache_only = True
    assert p.lookup(["a"]) == {"a": 12} and "a" in p.answered


def test_planted_broken_cache_file_is_a_miss_not_a_crash(tmp_path):
    c = VolumeCache(tmp_path / "c", 30, 2276, "de")
    c.put("a", 1, [], "2026-12-01")
    next((tmp_path / "c").glob("*.json")).write_text("{half", encoding="utf-8")
    assert c.get("a", TODAY) is None


def test_planted_missing_facts_file_is_a_clear_error(tmp_path):
    # PLANTED: a programme without a facts file must fail with a plain message, not a traceback.
    import shutil
    from pipeline.keywords.candidates import ROOT
    root = tmp_path / "repo"
    (root / "config").mkdir(parents=True)
    for f in ("programmes.yaml", "build.yaml", "keyword_templates.yaml", "keyword_volume.yaml"):
        shutil.copy(ROOT / "config" / f, root / "config" / f)
    with pytest.raises(ValueError, match="facts"):
        run_for_programme("psychologie", root=root)
