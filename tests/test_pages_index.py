"""Pages index for the Overview (Part 1 step 4, approved by the user via Control 2026-12-02):
one row per page across programmes, open items per page, filters, and 'only what's relevant'
by default. Reads tree.json today; switches to the Page builder's registry when it lands."""
import json

import pytest

from app.pages_index import filter_pages, list_pages, resolve_kwargs
from pipeline.decisions import append_decision, load_decisions, open_exceptions


def _page(root, slug, rel, status="auto_released", score=85.0):
    d = root / "data" / "pages" / slug / rel
    d.mkdir(parents=True, exist_ok=True)
    (d / "default.html").write_text("<html><body>p</body></html>")
    (d / "report.json").write_text(json.dumps({
        "status": status, "built_at": "2026-12-02T16:59:00+00:00", "kept_round": 1,
        "rounds": [{"score": {"total": score}, "diagnosis": []}],
        "decision": {"status": status, "reason": "keywords below minimum"}}))


@pytest.fixture
def root(tmp_path):
    _page(tmp_path, "p1", "")
    _page(tmp_path, "p1", "study_model/fs", status="exception", score=70.0)
    (tmp_path / "data/pages/p1/tree.json").write_text(json.dumps({"programme": "p1", "pages": [
        {"request_id": "p1__overview", "page_type": "overview", "scope": "", "label": "Bachelor P1",
         "path": "data/pages/p1/default.html", "status": "auto_released", "score": 85.0},
        {"request_id": "p1__sm__fs", "page_type": "study_model", "scope": "fs", "label": "Fernstudium Bachelor P1",
         "path": "data/pages/p1/study_model/fs/default.html", "status": "exception", "score": 70.0},
        {"request_id": "p1__sm__ds", "page_type": "study_model", "scope": "ds", "label": "Duales Studium Bachelor P1",
         "path": "data/pages/p1/study_model/ds/default.html"}]}))
    from pipeline.page_selection import seed
    seed("p1", [{"layer": "study_model", "scope": "fs"}, {"layer": "study_model", "scope": "ds"}], tmp_path)
    _page(tmp_path, "p2", "")
    dec = tmp_path / "data" / "decisions"
    append_decision(dec, "p1", step="write", subject="page:p1__sm__fs", action="exception",
                    exception_kind="hard_fail_3x", reason="no pass after 3 rounds",
                    evidence={"request_id": "p1__sm__fs"})
    append_decision(dec, "p2", step="facts", subject="field:price", action="exception",
                    exception_kind="top_fact_gap", reason="Top fact missing: price",
                    evidence={"field": "price"})
    return tmp_path


PROGS = [{"slug": "p1", "name": "Programme One"}, {"slug": "p2", "name": "Programme Two"}]


def _by_id(root):
    return {r["page_id"]: r for r in list_pages(PROGS, root)}


def test_one_row_per_page_across_programmes(root):
    rows = _by_id(root)
    assert set(rows) == {"p1__overview", "p1__sm__fs", "p1__sm__ds", "p2:overview:"}
    assert rows["p1__sm__fs"]["programme_name"] == "Programme One"
    assert rows["p1__sm__fs"]["status"] == "held back" and rows["p1__overview"]["status"] == "released"


def test_plant_unbuilt_page_is_not_built_never_released(root):
    """PLANT: a page in the tree without a file read as released."""
    assert _by_id(root)["p1__sm__ds"]["status"] == "not built"


def test_open_items_land_on_the_page_they_name(root):
    rows = _by_id(root)
    assert [e["reason"] for e in rows["p1__sm__fs"]["open_items"]] == ["no pass after 3 rounds"]
    assert rows["p1__overview"]["open_items"] == []


def test_programme_level_items_land_on_its_overview_page(root):
    """A missing top fact concerns the whole programme: shown on its overview page."""
    assert [e["reason"] for e in _by_id(root)["p2:overview:"]["open_items"]] == ["Top fact missing: price"]


def test_plant_default_view_hides_released_pages_without_items(root):
    """PLANT (Control 2026-12-02): pages show only where relevant by default."""
    ids = {r["page_id"] for r in filter_pages(list_pages(PROGS, root))}
    assert ids == {"p1__sm__fs", "p1__sm__ds", "p2:overview:"}
    assert len(filter_pages(list_pages(PROGS, root), show_all=True)) == 4


def test_filters_programme_type_status_and_search(root):
    rows = list_pages(PROGS, root)
    assert {r["page_id"] for r in filter_pages(rows, programme="p1", show_all=True)} == \
        {"p1__overview", "p1__sm__fs", "p1__sm__ds"}
    assert {r["page_id"] for r in filter_pages(rows, page_type="study_model", show_all=True)} == \
        {"p1__sm__fs", "p1__sm__ds"}
    assert {r["page_id"] for r in filter_pages(rows, status="not built")} == {"p1__sm__ds"}
    assert {r["page_id"] for r in filter_pages(rows, search="duales")} == {"p1__sm__ds"}


def test_plant_broken_log_marks_every_page_of_that_programme(root):
    """PLANT: an unreadable log must not make the pages look settled."""
    (root / "data/decisions/p1.jsonl").write_text("{broken\n")
    rows = _by_id(root)
    assert rows["p1__overview"]["log_broken"] and rows["p1__overview"]["page_id"] in \
        {r["page_id"] for r in filter_pages(list_pages(PROGS, root))}


@pytest.mark.parametrize("choice,closes", [("approve", True), ("reject", True), ("comment", False)])
def test_resolve_in_place_logs_reason_and_closes_only_on_a_decision(root, choice, closes):
    exc = open_exceptions(load_decisions(root / "data/decisions", "p1"))[0]
    for kw in resolve_kwargs(exc, choice, "checked it"):
        append_decision(root / "data/decisions", "p1", **kw)
    log = load_decisions(root / "data/decisions", "p1")
    assert log[-1]["who"] == "user" and "checked it" in log[-1]["reason"]
    assert (exc["id"] not in {e["id"] for e in open_exceptions(log)}) is closes


def test_decision_reason_is_optional_and_a_plain_default_is_logged(root):
    """The user 2026-12-02: 'not all need a decision comment'. No reason -> a plain default."""
    exc = open_exceptions(load_decisions(root / "data/decisions", "p1"))[0]
    lines = resolve_kwargs(exc, "approve", "  ")
    assert lines[0]["reason"] == "Approved by the user" and lines[0]["overrules"] == exc["id"]


def test_plant_comment_without_text_is_refused(root):
    """PLANT: an empty comment would log nothing useful."""
    exc = open_exceptions(load_decisions(root / "data/decisions", "p1"))[0]
    with pytest.raises(ValueError):
        resolve_kwargs(exc, "comment", "")


def test_plant_stale_released_page_shows_by_default(root):
    """PLANT (review): a released page whose sources changed was hidden."""
    t = json.loads((root / "data/pages/p1/tree.json").read_text())
    t["pages"][0]["stale"] = True
    (root / "data/pages/p1/tree.json").write_text(json.dumps(t))
    rows = _by_id(root)
    assert rows["p1__overview"]["stale"] is True
    assert "p1__overview" in {r["page_id"] for r in filter_pages(list_pages(PROGS, root))}


def test_unknown_freshness_is_none_not_false(root):
    assert _by_id(root)["p1__sm__fs"]["stale"] is None


def test_gap_card_closes_as_known_gap_never_approved(root):
    """Review: 'Approved' on a missing fact read as if the fact were accepted."""
    exc = open_exceptions(load_decisions(root / "data/decisions", "p2"))[0]
    lines = resolve_kwargs(exc, "accept_gap", "no source exists")
    assert lines[0]["reason"].startswith("Closed as a known gap") and lines[0]["overrules"] == exc["id"]
    with pytest.raises(ValueError):
        resolve_kwargs(exc, "approve", "x")


def test_choices_per_kind():
    from app.pages_index import choices_for
    assert [c[0] for c in choices_for({"exception_kind": "top_fact_gap"})] == ["accept_gap", "comment"]
    assert [c[0] for c in choices_for({"exception_kind": "hard_fail_3x"})] == ["approve", "reject", "comment"]


def test_plant_rows_carry_the_before_url_so_a_pasted_address_finds_the_page(root):
    """PLANT (review): every url was None, so pasting an iu.de address never matched."""
    (root / "data/sources").mkdir(parents=True, exist_ok=True)
    (root / "data/sources/layers_p1.json").write_text(json.dumps([
        {"layer": "programme", "scope": "", "url": "https://www.iu.de/bachelor/p1/"},
        {"layer": "study_model", "scope": "fs", "url": "https://www.iu.de/bachelor/p1/fs/"}]))
    rows = _by_id(root)
    assert rows["p1__sm__fs"]["url"] == "https://www.iu.de/bachelor/p1/fs/"
    assert rows["p1__sm__ds"]["url"] is None
    from app.request_agent import search_pages
    assert [r["page_id"] for r in search_pages(list(rows.values()), "https://www.iu.de/bachelor/p1/fs")] \
        == ["p1__sm__fs"]


# ---- the Page builder's registry (data/registry/<slug>.json) is the page list once synced ----

def _entry(pid, ptype, scope, label, build=None, switch="on", parent=None, url=None):
    return {"id": pid, "programme": "p1", "page_type": ptype, "scope": scope, "label": label,
            "parent": parent, "origin": {"kind": "iu.de" if url else "request", "url": url},
            "switch": {"build": switch, "who": "pipeline", "at": None, "reason": ""},
            "build": build, "request": {}, "in_discovery": True, "added_by": "discovery"}


def _registry(root, pages):
    (root / "data/registry").mkdir(parents=True, exist_ok=True)
    (root / "data/registry/p1.json").write_text(json.dumps({"programme": {"slug": "p1"}, "pages": pages}))


def test_registry_is_the_page_list_once_synced(root):
    _registry(root, [
        _entry("p1__overview", "overview", "", "Bachelor P1", url="https://www.iu.de/bachelor/p1/",
               build={"status": "auto_released", "score": 85.0, "path": "data/pages/p1/default.html",
                      "built_at": "2026-12-02T16:59:00+00:00", "rounds": 1, "stale": None}),
        _entry("p1__sm__fs", "study_model", "fs", "Fernstudium Bachelor P1", parent="p1__overview",
               build={"status": "exception", "score": 70.0, "path": "data/pages/p1/study_model/fs/default.html",
                      "built_at": "2026-12-02T16:59:00+00:00", "rounds": 1, "stale": True,
                      "stale_reason": "source changed"}),
        _entry("p1__sm__neu", "study_model", "neu", "Neu", parent="p1__overview")])
    rows = _by_id(root)
    assert set(k for k in rows if k.startswith("p1")) == {"p1__overview", "p1__sm__fs", "p1__sm__neu"}
    assert rows["p1__sm__neu"]["status"] == "not built" and rows["p1__sm__neu"]["path"] is None
    assert rows["p1__sm__fs"]["stale"] is True and rows["p1__sm__fs"]["stale_reason"] == "source changed"
    assert rows["p1__overview"]["url"] == "https://www.iu.de/bachelor/p1/"
    assert rows["p1__sm__fs"]["path"].name == "default.html" and rows["p1__sm__fs"]["key"] == "study_model:fs"
    assert [e["reason"] for e in rows["p1__sm__fs"]["open_items"]] == ["no pass after 3 rounds"]


def test_registry_switch_off_reads_removed(root):
    _registry(root, [_entry("p1__overview", "overview", "", "B"),
                     _entry("p1__sm__fs", "study_model", "fs", "F", switch="off")])
    assert _by_id(root)["p1__sm__fs"]["status"] == "removed"


def test_plant_broken_registry_never_reads_as_no_pages(root):
    """PLANT: an unreadable registry must not hide the programme's pages or read as settled."""
    (root / "data/registry").mkdir(parents=True, exist_ok=True)
    (root / "data/registry/p1.json").write_text("{broken")
    rows = [r for r in list_pages(PROGS, root) if r["programme"] == "p1"]
    assert rows and all(isinstance(r["registry_broken"], str) and "p1.json" in r["registry_broken"]
                        for r in rows)
    assert {r["page_id"] for r in filter_pages(rows)} == {r["page_id"] for r in rows}


def test_registry_labels_are_shortened_like_the_tree(root):
    _registry(root, [_entry("p1__overview", "overview", "", "Bachelor Programme One"),
                     _entry("p1__sm__neu", "study_model", "neu", "Teilzeit Bachelor Programme One",
                            parent="p1__overview")])
    (root / "data/pages/p1/tree.json").unlink()
    assert _by_id(root)["p1__sm__neu"]["label"] == "Teilzeit"



@pytest.mark.parametrize("bad", [[{"programme": "p1"}], ["just text"], [{"id": "p1__x"}]])
def test_plant_damaged_registry_entry_never_crashes_the_page_list(root, bad):
    """PLANT (review): an entry without id/page_type crashed the whole Pages screen."""
    _registry(root, bad)
    rows = [r for r in list_pages(PROGS, root) if r["programme"] == "p1"]
    assert rows and all("damaged" in r["registry_broken"] for r in rows)


def test_healthy_registry_is_not_flagged(root):
    _registry(root, [_entry("p1__overview", "overview", "", "B")])
    assert _by_id(root)["p1__overview"]["registry_broken"] is False



def test_pages_grouped_by_programme_with_counts(root):
    from app.pages_index import group_by_programme
    groups = group_by_programme(list_pages(PROGS, root))
    assert [g["programme"] for g in groups] == ["p1", "p2"]
    g = groups[0]
    assert g["name"] == "Programme One" and len(g["rows"]) == 3
    assert g["counts"] == {"pages": 3, "released": 1, "held back": 1, "not built": 1,
                           "open items": 1}
    assert g["summary"] == "3 pages · 1 released · 1 held back · 1 not built · 1 open item"
