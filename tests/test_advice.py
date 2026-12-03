"""The user after the first Rebuild (2026-12-03): "not clear what I need to do? how can this be
resolved or whats missing ... what is the agents recommendation". Every card and failed row
leads with "Recommendation:" (one plain sentence) and "What's missing" (one sentence). No field
keys, no file paths, no sentence ids. An external fact is proven by an official page, never
"the IU page"."""
from app import advice

FIELDS = [{"key": "state_recognition", "label": "Staatliche Anerkennung", "authority": "external"},
          {"key": "price", "label": "Preis", "authority": "iu"}]
HOSTS = {"state_recognition": ["www.hochschulkompass.de"], "price": ["www.iu.de"]}


def _top(issue, action_label="Upload the IU page that shows the state_recognition"):
    return {"name": "top_facts", "label": "Top facts on the page", "status": "fail",
            "issues": [issue],
            "open": {"name": "top_facts", "owner": "facts",
                     "user_action": {"label": action_label, "button": "upload_source"},
                     "also": [{"label": "Accept as gap", "button": "accept_gap"}]}}


def test_external_gap_recommends_the_official_page_with_hosts():
    a = advice.for_check(_top("top fact is a gap: state_recognition"), FIELDS, HOSTS, research=None)
    assert a["recommendation"] == ("Upload the official page that states Staatliche Anerkennung "
                                   "(allowed: www.hochschulkompass.de), or close it as a known gap.")
    assert a["missing"] == "Staatliche Anerkennung has no source the page may use."
    assert a["label"] == "Upload the official page that states Staatliche Anerkennung"


def test_plant_no_field_key_and_never_the_iu_page_for_an_external_fact():
    """PLANT: the raw key and 'the IU page' must not survive for an external field."""
    a = advice.for_check(_top("top fact is a gap: state_recognition"), FIELDS, HOSTS, research=None)
    text = " ".join(a.values())
    assert "state_recognition" not in text and "IU page" not in text


def test_iu_field_keeps_the_iu_page():
    a = advice.for_check(_top("top fact is a gap: price", "Upload the IU page that shows the price"),
                         FIELDS, HOSTS, research=None)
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
    a = advice.for_check(row, FIELDS, HOSTS, research=None)
    assert a["recommendation"] == "Nothing to decide: click Rebuild and the reviser fixes it."
    assert a["missing"] == "A number on the page (2022) is not in the cited facts."
    assert not advice.needs_user(row)


def test_plant_missing_never_shows_ids_or_paths():
    row = {"name": "tone_voice", "label": "Tone & voice", "status": "fail",
           "issues": ["s7: see docs/style_guide.md rule 3: too long"], "open": None}
    a = advice.for_check(row, FIELDS, HOSTS, research=None)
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


def _plant_report(root, **extra):
    import json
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
