"""'What the agents did': at most two short lines (Control 2026-12-04, the user: "easy to read
and the section should be quite short"): the prompt tests (report.prompt_gate) and the pictures
skipped by the image fit (data/images/<slug>/selection_log.json). Nothing shows when there's
nothing to say."""
from app import loop_view as lv
from tests.test_sixth_programme import root  # noqa: F401

PASSED = {"status": "accepted", "use": "current", "changed": ["prompts/judge.md"],
          "reason": "the evals pass", "counts": {"judge": {"passed": 12, "total": 12},
                                                 "loop": {"passed": 6, "total": 6}}}


# ---------- prompt tests line ----------

def test_passed_names_both_counts():
    assert lv.prompt_gate_line(PASSED) == "Prompt tests: passed (12/12 judge cases, 6/6 repair cases)"


def test_passed_without_judge_run_names_repair_cases_only():
    g = {**PASSED, "counts": {"loop": {"passed": 6, "total": 6}}}
    assert lv.prompt_gate_line(g) == "Prompt tests: passed (6/6 repair cases)"


def test_rejected_judge_gives_short_reason_and_last_good_version():
    g = {"status": "rejected", "use": "active", "changed": ["prompts/judge.md"],
         "reason": "judge eval 10/12 (83%) is below 90% (config settings.yaml evals.judge_min_pass_rate)",
         "counts": {"judge": {"passed": 10, "total": 12}}}
    assert lv.prompt_gate_line(g) == ("Prompt tests: new prompt rejected (10/12 judge cases passed, "
                                      "90% needed); the last good version was used")


def test_rejected_loop_counts_failed_repair_cases():
    g = {"status": "rejected", "use": "active", "changed": ["prompts/reviser.md"],
         "reason": "loop regression: tone_1 (tone): x; seo_1 (seo): y",
         "counts": {"loop": {"passed": 4, "total": 6}}}
    assert lv.prompt_gate_line(g) == ("Prompt tests: new prompt rejected (2 of 6 repair cases failed); "
                                      "the last good version was used")


def test_rejected_cached_without_counts_still_short():
    """A change rejected at an earlier build is not run again: the reason alone gives the line."""
    g = {"status": "rejected", "use": "active", "cached": True,
         "reason": "loop regression: tone_1 (tone): x; seo_1 (seo): y; hook_1 (hook): z"}
    assert lv.prompt_gate_line(g) == ("Prompt tests: new prompt rejected (3 repair cases failed); "
                                      "the last good version was used")


def test_rejected_with_no_earlier_version_never_claims_one_was_used():
    g = {"status": "rejected", "use": "current",
         "reason": "loop regression: tone_1 (tone): x — no earlier passing set to fall back to: flagged",
         "counts": {"loop": {"passed": 5, "total": 6}}}
    line = lv.prompt_gate_line(g)
    assert "last good version was used" not in line
    assert line == ("Prompt tests: new prompt rejected (1 of 6 repair cases failed); "
                    "no earlier good version, so the new one was used")


def test_unchanged():
    g = {"status": "unchanged", "use": "current", "changed": [], "reason": "no prompt or rule changed"}
    assert lv.prompt_gate_line(g) == "Prompt tests: no change since the last build"


def test_not_run_is_never_a_pass():
    g = {"status": "not_run", "use": "active", "reason": "not run: the evals failed with TimeoutError: t"}
    line = lv.prompt_gate_line(g)
    assert "passed" not in line
    assert line == "Prompt tests: not run (the tests didn't finish); the last good version was used"


def test_no_gate_no_line():
    for g in (None, {}, "x", {"status": "weird"}):
        assert lv.prompt_gate_line(g) is None


# ---------- pictures line ----------

def _log(cands=(), fit=()):
    return {"programme": "p", "mode": "snapshots", "candidates": list(cands), "fit": list(fit)}


OTHER_PAGE = {"image_id": "a", "kept": False, "rule": "image_fit_other_page",
              "reason": "source page iu.de/x/ is not under this programme's page iu.de/y/"}
OTHER_PROG = {"image_id": "b", "kept": False, "rule": "image_fit_other_programme",
              "reason": "IU's alt text names another programme ('Informatik')"}
SLOT = {"slot": "hero", "image_id": "c", "rule": "image_fit_slot",
        "reason": "„Büro“ in the alt text or heading doesn't fit the hero slot"}
SEAL = {"image_id": "d", "kept": False, "rule": "seal_or_award", "reason": "a seal"}


def test_two_from_another_page():
    out = lv.picture_skips(_log([OTHER_PAGE, {**OTHER_PAGE, "image_id": "e"}, SEAL]))
    assert out["line"] == "Pictures: 2 skipped (from another programme's page)"
    assert len(out["details"]) == 2 and "iu.de/x/" in out["details"][0]


def test_mixed_reasons_are_counted_each():
    out = lv.picture_skips(_log([OTHER_PAGE, OTHER_PROG]))
    assert out["line"] == "Pictures: 2 skipped (1 from another programme's page, 1 names another programme)"


def test_slot_misfit_is_a_try_never_a_skip():
    """A picture that didn't fit the hero spot may still sit in another spot: no line for it
    alone, and in the fold only as a try."""
    assert lv.picture_skips(_log(fit=[SLOT, {**SLOT, "slot": "study"}])) is None
    out = lv.picture_skips(_log([OTHER_PAGE], [SLOT]))
    assert out["line"] == "Pictures: 1 skipped (from another programme's page)"
    assert any(d.startswith("Tried for the hero spot") for d in out["details"])


def test_same_picture_logged_twice_counts_once():
    assert lv.picture_skips(_log([OTHER_PAGE, dict(OTHER_PAGE)]))["line"] == \
        "Pictures: 1 skipped (from another programme's page)"


def test_malformed_rule_never_crashes():
    assert lv.picture_skips(_log([{"image_id": "z", "rule": ["x"]}, {"rule": {"a": 1}}, 5])) is None


def test_ordinary_filters_are_not_fit_skips():
    """Seals, logos and SVGs were always left out: no line for them."""
    assert lv.picture_skips(_log([SEAL])) is None


def test_hub_unknown_is_not_run_never_silent():
    hub = {"slot": None, "image_id": None, "rule": "image_fit_hub_unknown", "reason": "unknown"}
    out = lv.picture_skips(_log(fit=[hub]))
    assert out["line"] == "Pictures: page check not run (this programme's own page is unknown)"


def test_no_log_or_nothing_skipped_no_line():
    for log in (None, {}, "x", _log(), {"candidates": "bad", "fit": None}):
        assert lv.picture_skips(log) is None


# ---------- the HTML block ----------

def test_block_empty_when_nothing_to_say():
    assert lv.agents_did_extra_html(None, None) == ""
    assert lv.agents_did_extra_html({"status": "nope"}, _log([SEAL])) == ""


def test_block_has_both_lines_and_a_fold_for_details():
    html = lv.agents_did_extra_html(PASSED, _log([OTHER_PAGE]))
    assert "Prompt tests: passed (12/12 judge cases, 6/6 repair cases)" in html
    assert "Pictures: 1 skipped (from another programme&#x27;s page)" in html
    assert "<details" in html and "iu.de/x/" in html
    assert "<table" not in html


def test_block_escapes_log_text():
    bad = {**OTHER_PAGE, "reason": "<script>x</script>"}
    assert "<script>" not in lv.agents_did_extra_html(None, _log([bad]))


# ---------- report.json keeps the counts ----------

def test_gate_summary_keeps_counts_only():
    from pipeline.build.prompt_gate import summary
    gate = {"status": "accepted", "use": "current", "changed": ["prompts/judge.md"], "reason": "ok",
            "results": {"judge": {"passed": 12, "total": 12, "failed": [], "rate": 1.0},
                        "loop": {"passed": 6, "total": 6, "failed": [], "results": [{"big": 1}]}}}
    s = summary(gate)
    assert s == {"status": "accepted", "use": "current", "changed": ["prompts/judge.md"], "reason": "ok",
                 "counts": {"judge": {"passed": 12, "total": 12}, "loop": {"passed": 6, "total": 6}}}
    assert "counts" not in summary({"status": "unchanged", "use": "current", "changed": [], "reason": "r"})


def test_not_run_without_fallback_says_so():
    g = {"status": "not_run", "use": "current", "reason": "not run: x"}
    assert lv.prompt_gate_line(g) == ("Prompt tests: not run (the tests didn't finish); "
                                      "no earlier good version, so the new one was used")


def test_rejected_reason_from_unknown_text_is_escaped_in_html():
    g = {"status": "rejected", "use": "active", "reason": "<b>odd</b>"}
    html = lv.agents_did_extra_html(g, None)
    assert "<b>odd" not in html and "see the prompt gate log" in html


def test_page_view_shows_the_lines(root):  # noqa: F811 - a tmp root, never live data
    """The page view renders the block from report.prompt_gate and the images log."""
    import json
    from tests.test_sixth_programme import SLUG, _run
    rp = root / "data/pages" / SLUG / "report.json"
    rep = json.loads(rp.read_text())
    rp.write_text(json.dumps({**rep, "prompt_gate": PASSED}))
    (root / "data/images" / SLUG).mkdir(parents=True)
    (root / "data/images" / SLUG / "selection_log.json").write_text(json.dumps(_log([OTHER_PAGE])))
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    html = " ".join(str(e.value) for e in at.get("html"))
    assert "Prompt tests: passed (12/12 judge cases, 6/6 repair cases)" in html
    assert "Pictures: 1 skipped" in html
