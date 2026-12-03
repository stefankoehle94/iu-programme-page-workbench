"""The user after the first Rebuild (2026-12-03): "not clear what I need to do? how can this be
resolved or whats missing ... what is the agents recommendation". Every card and failed row
leads with "Recommendation:" (one plain sentence) and "What's missing" (one sentence). No field
keys, no file paths, no sentence ids. An external fact is proven by an official page, never
"the IU page"."""
from app import advice

FIELDS = [{"key": "state_recognition", "label": "Staatliche Anerkennung", "authority": "external"},
          {"key": "price", "label": "Preis", "authority": "iu"}]
HOSTS = {"state_recognition": ["www.hochschulkompass.de"], "price": ["www.iu.de"]}
# research looked and found nothing (an untried field leads with research: test_checks_overview_research)
NF = {"results": {"state_recognition": {"status": "not_found"}, "price": {"status": "not_found"}}}


def _top(issue, action_label="Upload the IU page that shows the state_recognition"):
    return {"name": "top_facts", "label": "Top facts on the page", "status": "fail",
            "issues": [issue],
            "open": {"name": "top_facts", "owner": "facts",
                     "user_action": {"label": action_label, "button": "upload_source"},
                     "also": [{"label": "Accept as gap", "button": "accept_gap"}]}}


def test_external_gap_recommends_the_official_page_with_hosts():
    a = advice.for_check(_top("top fact is a gap: state_recognition"), FIELDS, HOSTS, research=NF)
    assert a["recommendation"] == ("Upload the official page that states Staatliche Anerkennung "
                                   "(allowed: www.hochschulkompass.de), or close it as a known gap.")
    assert a["missing"] == "Staatliche Anerkennung has no source the page may use."
    assert a["label"] == "Upload the official page that states Staatliche Anerkennung"


def test_plant_no_field_key_and_never_the_iu_page_for_an_external_fact():
    """PLANT: the raw key and 'the IU page' must not survive for an external field."""
    a = advice.for_check(_top("top fact is a gap: state_recognition"), FIELDS, HOSTS, research=NF)
    text = " ".join(a.values())
    assert "state_recognition" not in text and "IU page" not in text


def test_iu_field_keeps_the_iu_page():
    a = advice.for_check(_top("top fact is a gap: price", "Upload the IU page that shows the price"),
                         FIELDS, HOSTS, research=NF)
    assert a["label"] == "Upload the IU page that states Preis"


def test_research_found_means_nothing_to_do_but_rebuild():
    res = {"results": {"state_recognition": {"status": "found", "fact_ids": ["f1"]}}}
    a = advice.for_check(_top("top fact is a gap: state_recognition"), FIELDS, HOSTS, research=res)
    assert a["recommendation"] == "Nothing to do: the agents found an official source; click Rebuild."


def test_research_needs_approval_says_a_site_must_be_allowed():
    res = {"results": {"state_recognition": {"status": "needs_approval", "reason": "x"}}}
    a = advice.for_check(_top("top fact is a gap: state_recognition"), FIELDS, HOSTS, research=res)
    assert "allow an official site" in a["recommendation"] and "known gap" in a["recommendation"]


def test_writer_check_is_the_agents_work():
    row = {"name": "numbers_in_facts", "label": "Numbers come from facts", "status": "fail",
           "issues": ["s31: number(s) 2022 not in the cited facts: 'Laut IAB, Stand 2022, ...'"],
           "open": {"name": "numbers_in_facts", "owner": "writer",
                    "user_action": {"label": "Rebuild the page", "button": "rebuild"}}}
    a = advice.for_check(row, FIELDS, HOSTS, research=NF)
    assert a["recommendation"] == "Nothing to decide: click Rebuild and the reviser fixes it."
    assert a["missing"] == "A number on the page (2022) is not in the cited facts."
    assert not advice.needs_user(row)


def test_plant_missing_never_shows_ids_or_paths():
    row = {"name": "tone_voice", "label": "Tone & voice", "status": "fail",
           "issues": ["s7: see docs/style_guide.md rule 3: too long"], "open": None}
    a = advice.for_check(row, FIELDS, HOSTS, research=NF)
    assert "s7" not in a["missing"] and "docs/" not in a["missing"] and ".md" not in a["missing"]


def test_needs_user_only_for_decisions_the_user_can_make():
    assert advice.needs_user(_top("top fact is a gap: price"))
    assert advice.needs_user({"name": "keyword_minimum", "status": "fail",
                              "open": {"user_action": {"button": "accept_keyword_skip"}}})
    assert not advice.needs_user({"name": "tone_voice", "status": "fail",
                                  "open": {"user_action": {"button": "edit_rule"}}})
    assert not advice.needs_user({"name": "support", "status": "note"})


def test_plain_replaces_keys_paths_and_ids():
    assert advice.plain("s7: field state_recognition per docs/style_guide.md", FIELDS) == \
        "field Staatliche Anerkennung per the style guide"


def test_why_lines_at_most_three_short_lines():
    lines = advice.why_lines("a. " + "; ".join(f"part {i} " + "word " * 30 for i in range(5)), FIELDS)
    assert len(lines) <= 3 and all(len(x.split()) <= 21 for x in lines)


from tests.test_sixth_programme import SLUG, _run, _text, root  # noqa: E402,F401


def _tried(root):
    import json
    req = root / "data/requests"
    req.mkdir(parents=True, exist_ok=True)
    (req / f"{SLUG}__facts.result.json").write_text(json.dumps({"at": "2026-12-03T10:00:00+00:00", **NF}))


def _plant_report(root, **extra):
    import json
    _tried(root)
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep.update(extra)
    (page / "report.json").write_text(json.dumps(rep))


def test_plant_page_view_row_has_recommendation_label_and_official_page(root):  # noqa: F811
    """PLANT 1+2: the gap row speaks in labels and offers the official page for an external fact."""
    _plant_report(root, open_checks=[{"name": "top_facts", "status": "fail", "owner": "facts",
                                      "why_not_fixed": "no source",
                                      "user_action": {"label": "Upload the IU page that shows the state_recognition",
                                                      "button": "upload_source"},
                                      "also": [{"label": "Accept as gap", "button": "accept_gap"}]}])
    import json
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep["rounds"][-1]["gates"].append({"name": "top_facts", "kind": "gate", "status": "fail", "passed": False,
                                       "issues": ["top fact is a gap: state_recognition"]})
    (page / "report.json").write_text(json.dumps(rep))
    t = _text(_run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview"))
    line = t.split("<b>Recommendation:</b>")[1].split("</p>")[0]
    assert "Upload the official page that states Staatliche Anerkennung" in line
    assert "state_recognition" not in line and "IU page" not in line


def test_plant_older_run_card_is_superseded_everywhere(root):  # noqa: F811
    """PLANT 3: a run card older than the latest report is not shown (page view, Overview)."""
    _plant_report(root, built_at="2099-01-01T00:00:00+00:00")
    for qp in ({"screen": "pages"}, {"screen": "workspace", "page": SLUG, "pid": f"{SLUG}__overview"}):
        at = _run(**qp)
        cards = [h.proto.body for h in at.html if "wb-card-ctx" in h.proto.body or "wb-small'>Keyword" in h.proto.body]
        assert not any("Keyword minimum still failing" in c for c in cards), qp
        assert not [b for b in at.button if b.proto.label in ("Approve", "Reject")], qp   # run card gone


def test_overview_shows_the_stop_card_as_one_link_card(root):  # noqa: F811
    _plant_report(root, built_at="2099-01-01T00:00:00+00:00", stopped="rounds ran out (6)",
                  stop_card={"title": "Not released", "action": {"label": "Rebuild the page", "button": "rebuild"}})
    at = _run(screen="pages")
    t = _text(at)
    assert "Not released: Stopped: 6 rounds used" in t
    assert not any(b.key.startswith("ov-") and b.proto.label in ("Approve", "Reject") for b in at.button)


FIELDS2 = FIELDS + [{"key": "degree", "label": "Abschluss", "authority": "iu"}]


def test_plant_plain_keeps_normal_words_and_quoted_page_text():
    """PLANT (review): 'price' / 'degree' as words, or inside a quoted sentence, stay as they are."""
    assert advice.plain("Der price steht im degree Abschluss", FIELDS2) == "Der price steht im degree Abschluss"
    assert advice.plain("judge: 'Der degree ist da' – kurz", FIELDS2) == "judge: 'Der degree ist da' – kurz"
    assert advice.plain("top fact is a gap: price", FIELDS2) == "top fact is a gap: Preis"
    assert advice.plain("Upload the IU page that shows the state_recognition", FIELDS2) == \
        "Upload the IU page that shows the Staatliche Anerkennung"


def test_plant_external_field_without_hosts_never_says_upload():
    """PLANT (review): no allowed official site → no upload; someone must allow a site first."""
    a = advice.for_check(_top("top fact is a gap: state_recognition"), FIELDS, {"state_recognition": []}, NF)
    assert not a["recommendation"].startswith("Upload") and "allow an official site" in a["recommendation"]


def test_two_gaps_name_both_fields():
    row = _top("top fact is a gap: state_recognition")
    row["issues"].append("top fact is a gap: price")
    a = advice.for_check(row, FIELDS, HOSTS, NF)
    assert "Staatliche Anerkennung" in a["recommendation"] and "Preis" in a["recommendation"]


def test_gap_row_without_an_open_item_is_still_the_users():
    assert advice.needs_user({"name": "top_facts", "status": "fail",
                              "issues": ["top fact is a gap: price"], "open": None})


def test_plant_stop_card_speaks_in_labels_and_the_official_page(root):  # noqa: F811
    """PLANT (review): the stop card's button and first line use the field's own wording."""
    import json
    _tried(root)
    page = root / "data/pages" / SLUG
    rep = json.loads((page / "report.json").read_text())
    rep["rounds"][-1]["gates"].append({"name": "top_facts", "kind": "gate", "status": "fail", "passed": False,
                                       "issues": ["top fact is a gap: state_recognition"]})
    rep.update(stopped="rounds ran out (6)",
               open_checks=[{"name": "top_facts", "status": "fail", "owner": "facts",
                             "why_not_fixed": "state_recognition: see docs/fact_model.md",
                             "user_action": {"label": "Upload the IU page that shows the state_recognition",
                                             "button": "upload_source"}}],
               stop_card={"title": "Not released", "stopped": "x",
                          "action": {"label": "Upload the IU page that shows the state_recognition",
                                     "button": "upload_source", "for": "top_facts",
                                     "why": "state_recognition: see docs/fact_model.md"}})
    (page / "report.json").write_text(json.dumps(rep))
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    card = next(h.proto.body for h in at.html if "Not released<" in h.proto.body)
    assert "state_recognition" not in card and "docs/" not in card and "IU page" not in card
    assert "Recommendation" in card


def test_plant_disabled_stop_action_keeps_the_run_card():
    """PLANT (review): a stop card that can't act doesn't hide the run card that can."""
    from app import loop_view
    rep = {"built_at": "2026-12-03T11:00:00+00:00", "stop_card": {"action": {"button": "accept_keyword_skip", "for": "x"}}}
    e = {"step": "write", "exception_kind": "hard_fail_3x", "at": "2026-12-03T11:00:05Z"}
    assert not loop_view.superseded(e, rep, stop_enabled=False)
    assert loop_view.superseded(e, rep, stop_enabled=True)
    assert not loop_view.stop_action_enabled(rep, open_gap=False)
