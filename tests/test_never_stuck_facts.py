"""Never stuck (code audit 2026-12-05, the user: "fail-on-purpose tests so the user/agent never
gets permanently stuck"). Each way a fact-stage run can go wrong is planted here; each must end
in a retry, a fallback, or a logged failure / card the next run or the user can act on. Never a
crash, never a silent hang. No network: fake HTTP, fake subprocess."""
import json
import subprocess
from pathlib import Path

import httpx
import pytest
import yaml

from pipeline import llm
from pipeline.fetch import fetch_all

ROOT = Path(__file__).resolve().parent.parent
CFG = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
A, B = "https://www.iu.de/hochschule/a/", "https://www.iu.de/hochschule/b/"
ROBOTS = "User-agent: *\nAllow: /\n"


def _fetch(tmp_path, handler, urls=(A, B), **kw):
    return fetch_all([], [{"url": u} for u in urls], CFG, tmp_path,
                     transport=httpx.MockTransport(handler), pause_seconds=0,
                     backoff_seconds=0, **kw)


def _ok(url, robots=ROBOTS):
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        return httpx.Response(200, text=f"<p>{req.url}</p>")
    return handler


# ---- fetch ----

def test_fetch_timeout_is_a_logged_failure_and_the_rest_continues(tmp_path):
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        if str(req.url) == A:
            raise httpx.ReadTimeout("slow", request=req)
        return httpx.Response(200, text="<p>b</p>")
    m = _fetch(tmp_path, handler)
    assert m["failures"][0]["url"] == A and "network error" in m["failures"][0]["reason"]
    assert m["iu_wide"][1]["id"]                                   # B still saved
    m2 = _fetch(tmp_path, _ok(A))                                  # next run: retried, fine
    assert all(e["id"] for e in m2["iu_wide"]) and not m2["failures"]


def test_429_is_retried_then_saved(tmp_path):
    calls = []

    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        calls.append(str(req.url))
        return httpx.Response(429 if calls.count(str(req.url)) == 1 else 200, text="<p>x</p>")
    m = _fetch(tmp_path, handler, urls=(A,))
    assert m["iu_wide"][0]["id"] and calls.count(A) == 2


def test_403_is_a_logged_failure(tmp_path):
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return httpx.Response(403, text="no")
    m = _fetch(tmp_path, handler, urls=(A,))
    assert m["failures"] == [{"url": A, "reason": "HTTP 403"}]


def test_robots_refusal_never_requests_the_page(tmp_path):
    asked = []

    def handler(req):
        asked.append(req.url.path)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        return httpx.Response(200, text="<p>x</p>")
    m = _fetch(tmp_path, handler, urls=(A,))
    assert "robots.txt disallows" in m["failures"][0]["reason"] and asked == ["/robots.txt"]


def test_redirect_off_the_allowlist_is_not_followed(tmp_path):
    asked = []

    def handler(req):
        asked.append(str(req.url))
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return httpx.Response(302, headers={"location": "https://evil.example/x"})
    m = _fetch(tmp_path, handler, urls=(A,))
    assert "not allowed" in m["failures"][0]["reason"]
    assert not any("evil.example" in u for u in asked)


@pytest.mark.parametrize("target", ["http://127.0.0.1/admin", "http://[::1]/", "http://10.0.0.5/",
                                    "http://169.254.169.254/latest/meta-data",
                                    "file:///etc/passwd", "http://localhost:8000/"])
def test_redirect_to_a_private_or_non_http_address_is_refused(tmp_path, target):
    asked = []

    def handler(req):
        asked.append(str(req.url))
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return httpx.Response(302, headers={"location": target})
    m = _fetch(tmp_path, handler, urls=(A,))
    assert m["failures"] and m["iu_wide"][0]["id"] is None
    assert all("www.iu.de" in u for u in asked)


def test_listed_private_ip_is_still_refused(tmp_path):
    cfg = {**CFG, "tiers": {**CFG["tiers"], 1: {"domains": ["127.0.0.1"]}}}
    m = fetch_all([], [{"url": "http://127.0.0.1/x"}], cfg, tmp_path,
                  transport=httpx.MockTransport(lambda r: httpx.Response(200, text="x")),
                  pause_seconds=0)
    assert "private or local address" in m["failures"][0]["reason"]


def test_oversized_answer_is_refused(tmp_path, monkeypatch):
    from pipeline import fetch
    monkeypatch.setattr(fetch, "MAX_BYTES", 1000)

    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS)
        return httpx.Response(200, text="x" * 5000)
    m = _fetch(tmp_path, handler, urls=(A,))
    assert "larger than" in m["failures"][0]["reason"]


def test_snapshot_quality_failing_twice_keeps_the_old_snapshot():
    """Planted in tests/test_snapshot_quality.py::test_still_bad_is_not_saved_and_keeps_the_old_snapshot
    (browser fallback also bad -> not saved, logged, the earlier snapshot stays)."""
    import tests.test_snapshot_quality as q
    assert q.test_still_bad_is_not_saved_and_keeps_the_old_snapshot


# ---- extractor ----

def _extractor(tmp_path, answers):
    from pipeline.extract import Extractor
    it = iter(answers)
    ex = Extractor(lambda **kw: next(it), "m", tmp_path)
    return ex


FIELDS = [{"key": "ects", "label": "ECTS", "scope": "model"}]
GOOD = {"facts": [{"field": "ects", "value": "180", "quote": "180 ECTS", "model": None}]}


def test_extractor_bad_json_is_retried_once(tmp_path):
    ex = _extractor(tmp_path, ["not json", GOOD])
    assert ex.extract("s", "180 ECTS", FIELDS)[0]["value"] == "180"


def test_extractor_bad_json_twice_fails_this_source_only(tmp_path):
    ex = _extractor(tmp_path, [{"facts": "x"}, None])
    with pytest.raises(ValueError, match="failed twice"):
        ex.extract("s", "180 ECTS", FIELDS)
    assert not list(tmp_path.glob("*.json"))          # nothing broken is cached


def test_extractor_busy_model_waits_and_retries(tmp_path):
    from pipeline.llm import ClaudeRetryable
    calls = []

    def runner(**kw):
        calls.append(1)
        if len(calls) == 1:
            raise ClaudeRetryable("overloaded")
        return GOOD
    from pipeline.extract import Extractor
    ex = Extractor(runner, "m", tmp_path)
    ex.pause_s = 0
    assert ex.extract("s", "180 ECTS", FIELDS) and len(calls) == 2


# ---- conflict with no rule -> a card with the values to choose from ----

def test_conflict_no_rule_settles_becomes_a_card(tmp_path):
    from tests.test_conflict_rules import A as VA, B as VB, decide, page, raw
    a, b = page(tmp_path, "a", VA), page(tmp_path, "b", VB)
    doc, dec = decide(tmp_path, [raw(a, VA), raw(b, VB)])
    card = next(x for x in dec if x.get("exception_kind") == "unresolved_conflict")
    assert set(card["evidence"]["values"]) == {VA, VB} and len(card["evidence"]["fact_ids"]) == 2


# ---- source evals ----

def test_source_eval_network_error_is_a_rejection_not_a_crash(tmp_path):
    from pipeline import source_evals as se

    def handler(req):
        raise httpx.ConnectError("down", request=req)
    entry = se.evaluate_new_host("https://fbts-ev.de/qr/", {"kind": "term", "key": "x",
                                                            "quote": "x"}, [],
                                 sources_cfg=CFG, out_dir=tmp_path / "e",
                                 path=tmp_path / "a.json", decisions_dir=tmp_path / "d",
                                 transport=httpx.MockTransport(handler), pause_seconds=0,
                                 backoff_seconds=0)
    assert entry["status"] == "rejected" and "technical" in entry["failed"]


# ---- llm.py: the claude subprocess ----

class _Proc:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout, self.stderr, self.returncode = stdout, stderr, returncode


def _run_with(monkeypatch, fn):
    monkeypatch.setattr(subprocess, "run", fn)
    return llm.claude_code_runner(system="s", user="u", schema={}, model="claude-sonnet-5-5")


def test_claude_missing_stops_with_a_clear_action(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("claude")
    with pytest.raises(llm.ClaudeUnavailable, match="not installed"):
        _run_with(monkeypatch, boom)


def test_not_logged_in_plain_text_is_unavailable_not_a_crash(monkeypatch):
    with pytest.raises(llm.ClaudeUnavailable, match="log"):
        _run_with(monkeypatch, lambda *a, **k: _Proc("Invalid API key · Please run /login", "", 1))


def test_timeout_is_retryable(monkeypatch):
    def slow(*a, **k):
        raise subprocess.TimeoutExpired("claude", 1)
    with pytest.raises(llm.ClaudeRetryable):
        _run_with(monkeypatch, slow)


def test_rate_limit_answer_is_retryable(monkeypatch):
    out = json.dumps({"is_error": True, "result": "rate limit reached"})
    with pytest.raises(llm.ClaudeRetryable):
        _run_with(monkeypatch, lambda *a, **k: _Proc(out))


def test_call_uses_an_argument_list_and_stdin_never_a_shell(monkeypatch):
    seen = {}

    def run(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        return _Proc(json.dumps({"structured_output": {"ok": 1}}))
    assert _run_with(monkeypatch, run) == {"ok": 1}
    assert isinstance(seen["cmd"], list) and not seen.get("shell")
    assert seen["input"] == "u" and "u" not in seen["cmd"]          # page text via stdin
    assert not any(k in seen["env"] for k in llm.ACCOUNT_VARS)       # no keys passed on


# ---- cache corruption ----

def test_corrupt_llm_cache_entry_asks_again_and_repairs(tmp_path):
    asked = []

    def runner(**kw):
        asked.append(1)
        return {"ok": 1}
    run = llm.cached_runner(runner, tmp_path)
    key = llm.request_key(system="s", user="u", schema={}, model="m")
    p = tmp_path / key[:2] / f"{key}.json"
    p.parent.mkdir(parents=True)
    p.write_text("{broken", encoding="utf-8")
    assert run(system="s", user="u", schema={}, model="m") == {"ok": 1} and asked == [1]
    assert run(system="s", user="u", schema={}, model="m") == {"ok": 1} and asked == [1]


def test_corrupt_decision_log_is_reported_not_skipped(tmp_path):
    from pipeline.decisions import load_decisions_safe
    (tmp_path / "x.jsonl").write_text('{"a": 1}\n{broken\n', encoding="utf-8")
    rows, why = load_decisions_safe(tmp_path, "x")
    assert rows is None and "line 2" in why


@pytest.mark.parametrize("slug", ["../etc", "a/b", "..", "", "A B", None, "x" * 200])
def test_unsafe_slug_never_becomes_a_path(tmp_path, slug):
    from pipeline.decisions import append_decision, load_decisions
    with pytest.raises(ValueError):
        load_decisions(tmp_path, slug)
    with pytest.raises(ValueError):
        append_decision(tmp_path, slug, step="facts", subject="s", action="a", reason="r",
                        evidence={})
    assert not any(tmp_path.parent.glob("*.jsonl"))


def test_plain_text_not_logged_in_is_never_retried_by_the_agents(monkeypatch):
    """Both audit changes together: llm.py turns the plain-text login answer into
    ClaudeUnavailable, and Build's one retry (pipeline/build/agents.py) retries only
    ClaudeRetryable -> exactly one call, then a clear stop."""
    from pipeline.build import agents
    calls = []

    def run(*a, **k):
        calls.append(1)
        return _Proc("Invalid API key · Please run /login", "", 1)
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(llm.ClaudeUnavailable):
        agents.judge(llm.claude_code_runner, "claude-sonnet-5-5", {"sentences": []})
    assert calls == [1]
