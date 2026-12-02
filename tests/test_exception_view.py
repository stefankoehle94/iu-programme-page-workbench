"""Exception cards with context and choices (the user, 2026-12-02: "the issues surfaced are not
fully clear, need a bit more context and ideally some options to decide besides accepting the
gap"; "Create page" on a page that exists should read as a rerun; plain times)."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from app.exception_view import (button_label, gap_context, merge_causes, plain_why, waiting,
                                when)

GAP = {"id": "d_gap", "step": "facts", "subject": "field:state_recognition",
       "action": "exception", "exception_kind": "top_fact_gap",
       "reason": "Top fact missing: Staatliche Anerkennung.",
       "evidence": {"field": "state_recognition", "authority": "external", "why":
                    "independent source checked (src_kmk-x), no matching statement; "
                    "no source by rule: hochschulkompass_institution: www.hochschulkompass.de "
                    "answers 503 to robots; no verifiable search address; "
                    "only IU's own pages say it"}}
BLOCK = {"id": "d_rel", "step": "write", "subject": "run:write", "action": "exception",
         "exception_kind": "release_blocked", "reason": "Not released: ...",
         "evidence": {"top_fact_gaps": ["state_recognition"]}}
SPEND = {"id": "d_sp", "step": "seo", "exception_kind": "spend_approval", "action": "exception"}


# ---- 1. the button: a rerun once the page exists ----

def test_button_says_create_page_for_a_new_page():
    label, help_text = button_label(page_built=False)
    assert label == "Create page"          # exact label (reset checklist 15)


def test_button_says_run_again_once_the_page_exists():
    label, help_text = button_label(page_built=True)
    assert label == "Rebuild this page"    # a built page never shows "Create page" (item 17)
    assert "saved" in help_text and "changed" in help_text      # says what a rerun reuses


# ---- 2. one card per cause ----

def test_plant_one_gap_gives_one_card_not_two():
    """PLANT: the gap and the release it holds back were two exceptions for one cause."""
    cards = merge_causes([GAP, BLOCK, SPEND])
    assert [c["id"] for c in cards] == ["d_gap", "d_sp"]
    assert cards[0]["_also_closes"] == ["d_rel"]


def test_release_block_with_another_cause_stays_its_own_card():
    other = {**BLOCK, "evidence": {"top_fact_gaps": ["state_recognition", "price"]}}
    assert [c["id"] for c in merge_causes([GAP, other])] == ["d_gap", "d_rel"]


def test_release_block_without_gaps_stays():
    other = {**BLOCK, "evidence": {"top_fact_gaps": []}, "reason": "score 70 < 80"}
    assert [c["id"] for c in merge_causes([GAP, other])] == ["d_gap", "d_rel"]


def test_merge_does_not_change_the_input():
    before = json.dumps([GAP, BLOCK])
    merge_causes([GAP, BLOCK])
    assert json.dumps([GAP, BLOCK]) == before


# ---- 3. context in plain words ----

def test_why_is_plain_words_not_ids(tmp_path):
    src = tmp_path / "src_kmk-x"
    src.mkdir()
    (src / "meta.json").write_text(json.dumps({"url": "https://www.kmk.org/a/b.html"}))
    lines = plain_why(GAP["evidence"]["why"], tmp_path)
    text = " ".join(lines)
    assert "src_kmk-x" not in text and "kmk.org" in text
    assert any("hochschulkompass.de" in l and "automatic" in l for l in lines)
    assert any("IU's own pages" in l and "can't prove" in l for l in lines)


def test_unknown_why_part_is_shown_as_it_is(tmp_path):
    assert plain_why("something new happened", tmp_path) == ["something new happened"]


@pytest.mark.parametrize("why", [None, "", 5])
def test_missing_why_gives_no_lines(tmp_path, why):
    assert plain_why(why, tmp_path) == []


SECTIONS = [{"key": "recognition", "heading": "Ist der Abschluss anerkannt?",
             "fields": ["state_recognition", "accreditation"]}]
FIELDS = [{"key": "state_recognition", "label": "Staatliche Anerkennung", "authority": "external"}]
SOURCES = {"independent_fields": {"www.kmk.org": ["state_recognition"], "zfu.de": []},
           "tiers": {2: {"domains": ["www.kmk.org", "www.hochschulkompass.de"]}}}
RULES = [{"id": "hochschulkompass_institution", "fields": ["state_recognition"],
          "kind": "disabled", "reason": "www.hochschulkompass.de answers 503 to robots"}]


def test_gap_context_names_field_section_and_consequence(tmp_path):
    c = gap_context(GAP, tmp_path, SECTIONS, FIELDS, SOURCES, RULES, blocks_release=True)
    assert c["field"] == "Staatliche Anerkennung"
    assert "Ist der Abschluss anerkannt?" in c["matters"]
    assert "held back" in c["if_nothing"]
    assert c["external"] is True


def test_gap_context_lists_where_proof_may_come_from(tmp_path):
    c = gap_context(GAP, tmp_path, SECTIONS, FIELDS, SOURCES, RULES, blocks_release=False)
    assert "www.kmk.org" in c["proof_hosts"] and "www.hochschulkompass.de" in c["proof_hosts"]
    assert "zfu.de" not in c["proof_hosts"]                  # not allowed for this field
    assert "held back" not in c["if_nothing"]


def test_plant_iu_page_never_offered_as_proof_for_an_outside_claim(tmp_path):
    src = {**SOURCES, "independent_fields": {**SOURCES["independent_fields"],
                                             "www.iu.de": ["state_recognition"]}}
    c = gap_context(GAP, tmp_path, SECTIONS, FIELDS, src, RULES, blocks_release=False)
    assert "www.iu.de" not in c["proof_hosts"]


# ---- 4. check again later ----

def test_wait_decision_marks_the_card_waiting():
    log = [GAP, {"id": "d_w", "action": "wait", "who": "user",
                 "evidence": {"exception_id": "d_gap"}, "at": "2026-12-02T13:20:00Z"}]
    assert waiting(GAP, log) == "2026-12-02T13:20:00Z"
    assert waiting(SPEND, log) is None


def test_wait_by_the_pipeline_does_not_count():
    log = [{"id": "d_w", "action": "wait", "who": "pipeline", "evidence": {"exception_id": "d_gap"},
            "at": "x"}]
    assert waiting(GAP, log) is None


# ---- 6. plain times ----

NOW = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("ts,shown", [
    ("2026-12-02T12:13:36Z", "today 12:13"),
    ("2026-12-01T08:05:00Z", "yesterday 08:05"),
    ("2026-11-20T08:05:00Z", "20 Nov 08:05"),
    ("2025-11-20T08:05:00Z", "20 Nov 2025 08:05"),
    ("junk", "junk"), (None, "unknown"), ("", "unknown")])
def test_times_read_plainly(ts, shown):
    assert when(ts, now=NOW, tz=timezone.utc) == shown


def test_last_run_line_uses_plain_time(tmp_path):
    from app.refresh_view import last_run_line
    (tmp_path / "create-x_latest.json").write_text(json.dumps(
        {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "output_tail": "done"}))
    line = last_run_line(tmp_path, "x")
    assert line.startswith("Last run ") and "T" not in line.split(":")[0] and "Z" not in line


# ---- review 2026-12-02 ----

def test_plant_release_blocked_by_two_gaps_is_not_folded():
    """PLANT: folded into gap A only, accepting A closed the release while gap B stayed open."""
    gap_b = {**GAP, "id": "d_gap_b", "subject": "field:price",
             "evidence": {**GAP["evidence"], "field": "price"}}
    two = {**BLOCK, "evidence": {"top_fact_gaps": ["state_recognition", "price"]}}
    cards = merge_causes([GAP, gap_b, two])
    assert [c["id"] for c in cards] == ["d_gap", "d_gap_b", "d_rel"]
    assert not any(c.get("_also_closes") for c in cards)


def test_plant_unknown_part_after_a_rule_part_is_kept(tmp_path):
    """PLANT: the rule's continuation skip swallowed a new part."""
    why = ("no source by rule: r1: www.x.de blocks robots; new thing: details here; "
           "only IU's own pages say it")
    lines = plain_why(why, tmp_path)
    assert "new thing: details here" in lines and len(lines) == 3


def test_rule_continuation_still_joins_its_rule(tmp_path):
    lines = plain_why("no source by rule: r1: www.x.de answers 503 to robots; "
                      "no verifiable search address", tmp_path)
    assert len(lines) == 1 and "no verifiable search address" in lines[0]


def test_checked_with_no_source_ids_is_readable(tmp_path):
    lines = plain_why("independent source checked (), no matching statement", tmp_path)
    assert lines == ["Checked an official source: no statement about it."]


def test_accepting_a_folded_gap_closes_both_and_counts_as_accepted(tmp_path):
    """The core promise: one click closes the gap and the release it held back, and the page
    builder sees the gap as accepted."""
    from app.exception_view import resolve_lines
    from pipeline.build.loop import accepted_gaps
    from pipeline.decisions import append_decision, load_decisions, open_exceptions
    g = append_decision(tmp_path, "x", step="facts", subject="field:state_recognition",
                        action="exception", exception_kind="top_fact_gap", reason="missing",
                        evidence={"field": "state_recognition"})
    r = append_decision(tmp_path, "x", step="write", subject="run:write", action="exception",
                        exception_kind="release_blocked", reason="not released",
                        evidence={"top_fact_gaps": ["state_recognition"]})
    card = merge_causes([g, r])[0]
    for kw in resolve_lines(card, "accepted"):
        append_decision(tmp_path, "x", **kw)
    log = load_decisions(tmp_path, "x")
    assert open_exceptions(log) == []
    assert [a["field"] for a in accepted_gaps(log, "x", ["state_recognition"])] == \
        ["state_recognition"]


def test_proof_host_check():
    from app.exception_view import proof_host_ok
    assert proof_host_ok("https://www.kmk.org/a.html", ["www.kmk.org"])
    assert not proof_host_ok("https://zfu.de/x", ["www.kmk.org"])
    assert not proof_host_ok("not a url", ["www.kmk.org"])


CET = timezone(timedelta(hours=1))
LATER = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)          # 10:00 on 3 Dec in CET


@pytest.mark.parametrize("ts,shown", [
    ("2026-12-02T23:30:00Z", "today 00:30"),      # 23:30 UTC is already 3 Dec in CET
    ("2026-12-02T12:00:00", "yesterday 13:00")])  # no zone = UTC
def test_times_in_another_zone(ts, shown):
    assert when(ts, now=LATER, tz=CET) == shown
