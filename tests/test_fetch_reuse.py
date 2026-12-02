"""Phase 10: fetch reuses a saved, intact snapshot and only goes online when it is missing,
broken, or the user asks for a refresh. A refresh that changes a page says so."""
import httpx

from pipeline.fetch import fetch_all

SOURCES = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []}}
HUB = "https://www.iu.de/bachelor/x/"
MODEL = "https://www.iu.de/bachelor/x/fernstudium/"


def page(body):
    return httpx.Response(200, text=f"<html><body>{body}<a href='{MODEL}'>m</a></body></html>")


def run(tmp_path, body="v1", **kw):
    calls = []

    def handler(r):
        calls.append(str(r.url))
        return httpx.Response(404) if r.url.path == "/robots.txt" else page(body)

    m = fetch_all([{"slug": "x", "hub_url": HUB}], [], SOURCES, tmp_path,
                  transport=httpx.MockTransport(handler), pause_seconds=0, **kw)
    return m, [c for c in calls if not c.endswith("robots.txt")]


def test_reuse_makes_no_request_when_snapshots_are_intact(tmp_path):
    run(tmp_path)
    m, calls = run(tmp_path, reuse=True)
    assert calls == []
    assert m["programmes"]["x"]["hub"] and m["programmes"]["x"]["models"]
    assert m["reused"] and not m["changed"]


def test_plant_broken_snapshot_is_fetched_again(tmp_path):
    m1, _ = run(tmp_path)
    hub_dir = tmp_path / m1["programmes"]["x"]["hub"]
    (hub_dir / "snapshot.html").write_text("tampered", encoding="utf-8")
    _, calls = run(tmp_path, reuse=True)
    assert HUB in calls


def test_without_reuse_every_page_is_requested(tmp_path):
    run(tmp_path)
    _, calls = run(tmp_path)
    assert HUB in calls and MODEL in calls


def test_refresh_that_changes_a_page_marks_it_changed(tmp_path):
    run(tmp_path, body="v1")
    m, _ = run(tmp_path, body="v2")
    assert set(m["changed"]) == {m["programmes"]["x"]["hub"],
                                 m["programmes"]["x"]["models"]["fernstudium"]}


def test_refresh_with_the_same_page_changes_nothing(tmp_path):
    run(tmp_path, body="v1")
    m, _ = run(tmp_path, body="v1")
    assert m["changed"] == []


def test_plant_snapshot_saved_for_another_url_is_not_reused(tmp_path):
    import json
    m, _ = run(tmp_path)
    meta = tmp_path / m["programmes"]["x"]["hub"] / "meta.json"
    data = json.loads(meta.read_text())
    data["url"] = "https://www.iu.de/somewhere-else/"
    meta.write_text(json.dumps(data))
    _, calls = run(tmp_path, reuse=True)
    assert HUB in calls


def test_plant_reuse_still_refuses_a_now_hand_saved_only_host(tmp_path):
    """Config changed since the snapshot: the host is hand-saved only now -> not reused, and
    the pipeline does not request it either."""
    run(tmp_path)
    calls = []
    m = fetch_all([{"slug": "x", "hub_url": HUB}], [],
                  {**SOURCES, "hand_saved_only_hosts": ["www.iu.de"]}, tmp_path,
                  transport=httpx.MockTransport(lambda r: calls.append(1) or httpx.Response(404)),
                  pause_seconds=0, reuse=True)
    assert not m["programmes"]["x"]["hub"] and not m["reused"] and m["failures"]
