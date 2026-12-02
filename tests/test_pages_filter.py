"""Pages screen at scale (Stefan, 2026-12-02: "who ever uses the pipeline should be able to add
new programs"): search, status filter, "waits for you" first. Nothing assumes 5 programmes."""
import pytest

from app.workflow import PAGE_STATUSES, filter_pages, page_status


def exc(kind):
    return {"exception_kind": kind}


@pytest.mark.parametrize("open_exc,built,status", [
    ([exc("top_fact_gap")], True, "waits"),
    ([exc("ready_to_publish"), exc("stale_data")], True, "waits"),
    ([exc("ready_to_publish")], True, "ready"),
    ([], True, "ok"),
    ([], False, "not_built"),
    ([exc("not_built")], False, "waits"),
])
def test_status_per_page(open_exc, built, status):
    assert page_status(open_exc, built) == status


def fake_rows(n=10):
    kinds = ["waits", "ready", "ok", "not_built"]
    return [{"page": f"Programm {i:02d}", "slug": f"prog-{i:02d}", "status": kinds[i % 4]}
            for i in range(n)]


def test_ten_fake_programmes_waits_first_then_ready_then_rest():
    out = filter_pages(fake_rows(10), "", "all")
    assert len(out) == 10
    order = [r["status"] for r in out]
    assert order == sorted(order, key=["waits", "ready", "ok", "not_built"].index)
    within = [r["slug"] for r in out if r["status"] == "waits"]
    assert within == sorted(within)                      # stable by name inside a group


@pytest.mark.parametrize("query,expect", [("programm 03", ["prog-03"]), ("PROG-1", ["prog-10", "prog-11"]),
                                          ("nothing", [])])
def test_search_matches_name_or_slug_case_insensitive(query, expect):
    rows = fake_rows(12)
    assert sorted(r["slug"] for r in filter_pages(rows, query, "all")) == expect


def test_status_filter():
    out = filter_pages(fake_rows(12), "", "ready")
    assert out and all(r["status"] == "ready" for r in out)


def test_plant_unknown_filter_shows_everything_not_nothing():
    assert len(filter_pages(fake_rows(8), "", "bogus")) == 8


def test_filter_labels_cover_every_status():
    assert set(PAGE_STATUSES) == {"all", "waits", "ready", "ok", "not_built"}
