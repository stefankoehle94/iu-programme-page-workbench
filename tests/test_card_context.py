"""Wait cards explain themselves (the user on 8501, 2026-12-03: "missing context what is this
relating to how do I resolve it why is the agent not resolving it"; reset checklist item 12).
Every card, Overview and page view, shows (a) which page and section, (b) what the agents tried
and where they looked, (c) why it didn't work, (d) every real way out. Missing evidence says
"not recorded", never blank."""
from app.exception_view import card_context, card_html

SECTIONS = [{"key": "recognition", "heading": "Ist der Abschluss anerkannt?",
             "fields": ["state_recognition", "degree"]}]
FIELDS = [{"key": "state_recognition", "label": "Staatliche Anerkennung", "authority": "external"}]
SRC_CFG = {"independent_fields": {"www.hochschulkompass.de": ["state_recognition"]},
           "tiers": {2: {"domains": ["www.hochschulkompass.de"]}}}

GAP = {"id": "d_1", "step": "facts", "subject": "field:state_recognition", "action": "exception",
       "exception_kind": "top_fact_gap",
       "reason": "Top fact missing: Staatliche Anerkennung. The page can't answer its deciding question without it.",
       "evidence": {"field": "state_recognition", "facts_checked": 43, "authority": "external",
                    "why": "no source by rule: hochschulkompass_institution: www.hochschulkompass.de answers 503 to robots; only IU's own pages say it"}}
RUN = {"id": "d_2", "step": "write", "subject": "run:write", "action": "exception",
       "exception_kind": "hard_fail_3x",
       "reason": "Not released: no pass after 3 rounds; kept round 1",
       "evidence": {"request_id": "x__overview", "open_checks": [
           {"name": "numbers_in_facts", "tried": [{"round": 1, "agent": "writer", "status": "fail", "issues": 2}],
            "why_not_fixed": "1 round(s) did not fix it; still: s31: number(s) 2022 not in the cited facts"}]}}
SPEND = {"id": "d_3", "step": "seo", "subject": "search_volume_spend", "action": "exception",
         "exception_kind": "spend_approval", "reason": "Search volumes for 5 keyword(s) would cost about $0.0126.",
         "evidence": {"keywords": ["a", "b"], "estimate_usd": 0.0126}}
BARE = {"id": "d_4", "step": "write", "subject": "x", "action": "exception",
        "exception_kind": "step_failed", "reason": "Step failed"}


def ctx(e):
    return card_context(e, "Soziale Arbeit", SECTIONS, FIELDS, None, SRC_CFG, [])


def test_gap_card_names_page_section_tries_why_and_ways():
    c = ctx(GAP)
    assert c["about"] == "Soziale Arbeit · overview page · section “Ist der Abschluss anerkannt?”"
    assert any("43 facts" in t for t in c["tried"])
    assert any("hochschulkompass" in t for t in c["tried"])
    assert c["why_not"]
    assert c["ways"] == ["Add the proof: give the address of the official page that states it",
                         "Close as known gap: the page says nothing about it"]


def test_run_card_lists_each_open_check_round():
    c = ctx(RUN)
    assert c["about"] == "Soziale Arbeit · overview page"
    assert any("Numbers in facts" in t and "round 1" in t for t in c["tried"])
    assert "2022" in c["why_not"]
    assert any(w.startswith("Approve") for w in c["ways"]) and any("checks" in w for w in c["ways"])


def test_spend_card_says_what_it_would_buy():
    c = ctx(SPEND)
    assert "keyword" in c["about"].lower() and any("2 keywords" in t for t in c["tried"])
    assert any(w.startswith("Approve") for w in c["ways"]) and any(w.startswith("Decline") for w in c["ways"])


def test_plant_card_without_evidence_says_not_recorded():
    """PLANT: a bare exception still fills all four parts; nothing is blank or invented."""
    c = ctx(BARE)
    assert c["about"] == "Soziale Arbeit · overview page"
    assert c["tried"] == ["not recorded"] and c["why_not"] == "Step failed" and c["ways"]


def test_plant_card_html_with_only_a_title_fails():
    """PLANT: the rendered card carries all four parts, escaped."""
    h = card_html({**ctx(GAP), "why_not": "<b>x</b>"})
    for part in ("About", "What the agents tried", "Why it didn't work", "Ways out"):
        assert part in h, part
    assert "<b>x</b>" not in h


from tests.test_sixth_programme import SLUG, _run, root  # noqa: E402,F401

PARTS = ("<dt>About</dt>", "<dt>What the agents tried</dt>", "<dt>Why it didn't work</dt>",
         "<dt>Ways out</dt>")


def test_plant_every_card_on_both_screens_explains_itself(root):  # noqa: F811
    """PLANT: a card with only a title fails (Overview and page view)."""
    for qp in ({"screen": "pages"}, {"screen": "workspace", "page": SLUG, "pid": f"{SLUG}__overview"}):
        at = _run(**qp)
        cards = [h.proto.body for h in at.html if "wb-card-ctx" in h.proto.body]
        assert cards, qp
        for body in cards:
            for part in PARTS:
                assert part in body, (qp, part)


def test_plant_ways_out_name_only_buttons_that_exist(root):  # noqa: F811
    """PLANT (review): every 'Ways out' entry is a button or popover drawn on that screen."""
    import re
    from html import unescape
    for qp in ({"screen": "pages"}, {"screen": "workspace", "page": SLUG, "pid": f"{SLUG}__overview"}):
        at = _run(**qp)
        buttons = {b.proto.label for b in at.button}
        inside = {"Add a note": "Save note only", "Add the proof": "Save proof and run again"}
        drawn = buttons | {pop for pop, btn in inside.items() if btn in buttons} \
            | {"Open this page to decide"}       # popovers: AppTest sees their inner button
        for body in (h.proto.body for h in at.html if "wb-card-ctx" in h.proto.body):
            ways = body.split("<dt>Ways out</dt>")[1].split("</dd>")[0]
            for li in re.findall(r"<li>(.*?)</li>", ways):
                assert unescape(li).split(":")[0] in drawn, (qp, li, drawn)


def test_cards_lead_with_recommendation_and_missing_in_plain_words():
    tried = {"results": {"state_recognition": {"status": "not_found"}}}     # research found nothing
    c = card_context(GAP, "Soziale Arbeit", SECTIONS, FIELDS, None, SRC_CFG, [], research=tried)
    assert c["recommendation"].startswith("Paste the address of the official page that states Staatliche Anerkennung")
    assert c["missing"] == "Staatliche Anerkennung has no source the page may use."
    h = card_html(c)
    assert h.index("Recommendation") < h.index("What's missing") < h.index("About")
    assert "state_recognition" not in h and "s31" not in h


def test_plant_why_is_three_short_lines_with_details_under_read_more():
    long_why = "; ".join(f"s{i}: number(s) 20{i} not in the cited facts: 'x' see docs/style_guide.md" for i in range(10, 16))
    c = ctx({**RUN, "evidence": {**RUN["evidence"], "open_checks": [
        {**RUN["evidence"]["open_checks"][0], "why_not_fixed": long_why}]}})
    h = card_html(c)
    visible = h.split("<details")[0]
    why = visible.split("<dt>Why it didn't work</dt>")[1].split("</dd>")[0]
    assert why.count("<li>") <= 3 and "docs/" not in why and "s10" not in why
    assert "What the agents tried" in h.split("<details")[1]


def test_plant_gap_card_untried_recommends_research_not_a_gap():
    c = ctx(GAP)                                              # research hasn't run
    assert c["recommendation"].startswith("Let the agents research Staatliche Anerkennung")
    assert "gap" not in c["recommendation"].lower()
