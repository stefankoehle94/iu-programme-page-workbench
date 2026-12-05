"""Error paths of the low-coverage modules (Control audit 2026-12-05: keywords CLI, terms,
lighthouse). Each failure ends in a message and an exit code, never a crash or a guess.
No network, no Chrome, no live data/."""
import json
import subprocess
from datetime import datetime, timezone

import pytest

from pipeline import lighthouse as L
from pipeline.build import terms as T
from pipeline.keywords import __main__ as kw_cli

# ---------- python -m pipeline.keywords ----------


def test_plant_an_unknown_programme_exits_with_a_plain_message(monkeypatch):
    def boom(*a, **k):
        raise ValueError("unknown programme 'x'")
    monkeypatch.setattr(kw_cli, "run_for_programme", boom)
    with pytest.raises(SystemExit, match="keywords failed: unknown programme"):
        kw_cli.main(["x"])


def test_a_dry_run_prints_the_plan_and_the_block_reason(monkeypatch, capsys):
    plan = {"endpoint": "e", "requested": 3, "cached": 1, "to_fetch": ["a b"], "too_long": [],
            "estimate_usd": 0.01, "spent_usd": 0.0, "total_cap_usd": 0.5, "remaining_usd": 0.5,
            "per_run_cap_usd": 0.1, "would_send": False, "block_reason": "per-run cap"}
    monkeypatch.setattr(kw_cli, "run_for_programme", lambda *a, **k: {"dry_run": plan})
    kw_cli.main(["x", "--volume", "dry-run"])
    out = capsys.readouterr().out
    assert "DRY RUN" in out and "  - a b" in out and "blocked: per-run cap" in out


def test_a_normal_run_lists_each_keyword(monkeypatch, capsys):
    rows = [{"priority": "primary", "target": "page", "section": "hero", "volume": None, "keyword": "k1"},
            {"priority": "long_tail", "target": "faq", "section": "faq", "volume": 40, "keyword": "k2"}]
    monkeypatch.setattr(kw_cli, "run_for_programme", lambda *a, **k: {"keywords": rows, "programme": "x"})
    kw_cli.main(["x"])
    out = capsys.readouterr().out
    assert "k1" in out and " 40 " in out and "2 keywords -> data/keywords/x.json" in out


# ---------- terms: verify and explain ----------

E = {"id": "t1", "term": "ECTS", "url": "https://www.kmk.org/a", "quote": "ECTS  sind Punkte",
     "definition": "Punkte"}


def test_plant_verify_reports_no_source_a_fetch_error_and_a_missing_quote():
    def fetch(url):
        if url.endswith("/down"):
            raise OSError("timeout")
        return "Hier: ECTS sind Punkte."
    res = T.verify_terms([{"id": "n"}, {**E, "id": "d", "url": "https://x/down"},
                          {**E, "id": "m", "quote": "nicht da"}, E], fetch)
    got = {r["id"]: r for r in res}
    assert got["n"]["why"] == "no source" and "could not read the source: timeout" in got["d"]["why"]
    assert got["m"]["ok"] is False and got["t1"]["ok"] is True      # whitespace squashed


def test_explain_requests_only_from_plain_word_fixes_without_an_entry():
    tone = [{"rule": "plain_words", "evidence": "„Modulhandbuch“", "fix": "Erklär kurz, was das ist."},
            {"rule": "style", "evidence": "X", "fix": "Erklär X."},
            {"rule": "jargon", "evidence": "Modulhandbuch", "fix": "Erläutere es."}]
    assert T.explain_requests(tone, []) == ["Modulhandbuch"]


def test_terms_cli_usage_and_a_bad_entry_exit_codes(monkeypatch, capsys):
    assert T.main([]) == 2 and "usage" in capsys.readouterr().out
    monkeypatch.setattr(T, "load_all", lambda: [E])
    monkeypatch.setattr(T, "usable_terms", lambda entries, src: (entries, [{"id": "g", "why": "no source"}]))
    monkeypatch.setattr(T, "_fetch_text", lambda url: "anderer Text")
    assert T.main(["verify"]) == 1
    out = capsys.readouterr().out
    assert "BAD t1" in out and "gap g" in out
    monkeypatch.setattr(T, "_fetch_text", lambda url: "ECTS sind Punkte")
    assert T.main(["verify"]) == 0


def test_fetch_text_uses_a_saved_snapshot_before_the_web(tmp_path, monkeypatch):
    d = tmp_path / "data" / "sources" / "src_a"
    d.mkdir(parents=True)
    (d / "meta.json").write_text(json.dumps({"url": "https://www.kmk.org/a"}))
    (d / "text.txt").write_text("gespeichert")
    monkeypatch.setattr(T, "ROOT", tmp_path)
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: pytest.fail("no network"))
    assert T._fetch_text("https://www.kmk.org/a") == "gespeichert"


def test_plant_robots_disallow_stops_the_live_fetch(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "ROOT", tmp_path)
    import requests

    class R:
        status_code, text = 200, "User-agent: *\nDisallow: /\n"
    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    with pytest.raises(RuntimeError, match="robots"):
        T._fetch_text("https://www.kmk.org/b")


# ---------- lighthouse: every failure is an error entry, never a score ----------

CFG = {"categories": ["performance"], "form_factors": ["mobile"], "timeout_seconds": 5}


@pytest.mark.parametrize("run,why", [
    (lambda a, t, c: (_ for _ in ()).throw(subprocess.TimeoutExpired("lh", 5)), "did not run"),
    (lambda a, t, c: (1, ""), "exited with 1"),
    (lambda a, t, c: (0, "not json"), "not JSON"),
    (lambda a, t, c: (0, "[1]"), "not a report"),
    (lambda a, t, c: (0, json.dumps({"runtimeError": {"message": "DNS"}})), "could not load the page: DNS"),
], ids=["timeout", "exit_code", "not_json", "not_a_dict", "runtime_error"])
def test_plant_each_lighthouse_failure_is_an_error_entry(run, why):
    assert why in L.audit_one("http://x/", "mobile", CFG, chrome=None, run=run)["error"]


def test_a_crashing_audit_or_a_used_up_budget_never_stops_the_batch(tmp_path):
    def crash(a, t, c):
        raise KeyError("bug")
    assert "Lighthouse failed: KeyError" in L._safe_audit("u", "mobile", CFG, None, crash, None)["error"]
    assert "time budget" in L._safe_audit("u", "mobile", CFG, None, crash, 0.0)["error"]
    assert L._deadline({}) is None and L._deadline({"max_total_minutes": 1}) > 0


def test_plant_a_write_error_is_kept_in_the_result(tmp_path, monkeypatch):
    def no_write(path, obj):
        raise OSError("disk full")
    monkeypatch.setattr(L, "_write", no_write)
    docs = L.audit_pages(tmp_path, CFG, pages=[{"slug": "t", "rel": ""}], base_url="http://x",
                         run=lambda a, t, c: (1, ""), chrome=None, now=datetime.now(timezone.utc))
    assert docs[0]["write_error"] == "disk full" and docs[0]["page_sha256"] is None


def test_lighthouse_cli_says_what_is_missing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(L, "LIGHTHOUSE_BIN", tmp_path / "missing")
    assert L.main([]) == 2 and "not installed" in capsys.readouterr().out
    (tmp_path / "lh").write_text("")
    monkeypatch.setattr(L, "LIGHTHOUSE_BIN", tmp_path / "lh")
    monkeypatch.setattr(L, "find_chrome", lambda cfg: None)
    assert L.main([]) == 2 and "No Chrome" in capsys.readouterr().out
