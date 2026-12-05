"""Improve with the agent (the user 2026-12-04, relayed by Control): "move those buttons to the
top of the page. Also when I click improve this page there should be a small chat opening where
I describe to the agent what's wrong and the agent takes this in and improves it based on the
feedback".

- the page view's 3 buttons sit right under the title, before the checks;
- "Improve with the agent" opens a small chat on the page view itself;
- wording / structure / missing-content feedback becomes a wish for this page's writer and
  reviser, run through the normal Rebuild (create) path, so every check still runs;
- feedback that asks for a fact is never a wish: Facts research looks for it, and a missing IU
  fact comes back as the missing-facts card. No value reaches the page without a fact;
- feedback that sounds like a rule for every page asks "Only this page, or every page?";
  "every page" is a rule proposal for review, never a rule;
- the chat is saved per page (data/pages/<slug>/feedback.jsonl); the rationale names the
  feedback behind each change; the chat is always English.
"""
import json
from pathlib import Path

import yaml

from app import briefs, page_feedback as pf
from tests.test_sixth_programme import SLUG, _run, root  # noqa: F401

SECTIONS = [{"key": "hero", "heading": None}, {"key": "cost_time", "heading": "Was kostet es?"},
            {"key": "faq", "heading": "Häufige Fragen"}]
FIELDS = {"price": "Preis", "start_dates": "Studienstart", "state_recognition": "Staatliche Anerkennung"}


def _runner(*answers):
    calls = []

    def run(*, system, user, schema, model):
        calls.append({"system": system, "user": user})
        return answers[min(len(calls), len(answers)) - 1]
    run.calls = calls
    return run


def _chat(tmp_path, *answers):
    return pf.FeedbackChat(tmp_path, "x", "Fach X", _runner(*answers), "m",
                           sections=SECTIONS, fields=FIELDS)


def _item(kind, text, section="", field="", every=False):
    return {"kind": kind, "text": text, "section": section, "field": field,
            "every_page": every}


def _roles(tmp_path):
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "config/briefs.yaml").write_text(yaml.safe_dump(
        {"provided_by_roles": ["IU Produktmanagement"], "default_provided_by": "IU Produktmanagement"}))
    (tmp_path / "config/fact_fields.yaml").write_text(yaml.safe_dump({"fields": [], "rules": {}}))


# ---------- page view: buttons at the top, the chat inline ----------

def _order(at) -> list[str]:
    """Element keys / subheader texts in the order they render."""
    out = []

    def walk(node):
        proto = getattr(node, "proto", None)
        key = getattr(node, "key", None)
        if node.type == "subheader":
            out.append("subheader:" + proto.body)
        elif key:
            out.append(key)
        for child in getattr(node, "children", {}).values():
            walk(child)
    walk(at.main)
    return out


def test_buttons_render_right_under_the_title_before_the_checks(root):  # noqa: F811
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    order = _order(at)
    checks = order.index("subheader:Checks on this page")
    for key in ("pd-rebuild", "pd-recheck", "pd-improve"):
        assert order.index(key) < checks, (key, order)


def test_plant_buttons_at_the_bottom_fail_the_order_check():
    """PLANT: the order helper really sees a button after the checks."""
    class N:
        def __init__(self, type, key=None, body="", children=()):
            self.type, self.key, self.proto = type, key, type and __import__(
                "types").SimpleNamespace(body=body)
            self.children = dict(enumerate(children))
    at = __import__("types").SimpleNamespace(main=N("main", children=[
        N("subheader", body="Checks on this page"), N("button", key="pd-rebuild")]))
    order = _order(at)
    assert order.index("pd-rebuild") > order.index("subheader:Checks on this page")


def _seen(at) -> str:
    """What the page showed, for a failure message (the run that failed once in a full suite
    left no traceback; the next failure names its cause)."""
    return (f"exception={list(at.exception)!r}; buttons={[b.key for b in at.button]}; "
            f"chat_inputs={[c.key for c in at.get('chat_input')]}; "
            f"open_state={ {k: at.session_state[k] for k in at.session_state if str(k).startswith('_fb_')} }")


def test_improve_opens_a_small_chat_on_the_page_not_a_jump(root):  # noqa: F811
    """Robust against a loaded machine (several suites run at once): each script run may take
    up to 180 s instead of 60 s; the page state is checked, not timing."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app" / "main.py"),
                           default_timeout=180)
    at.query_params.update({"screen": "workspace", "page": SLUG, "pid": f"{SLUG}__overview"})
    at.run()
    assert not at.exception, _seen(at)
    assert not [b for b in at.get("link_button") if "ask=improve" in b.proto.url]
    assert not [c for c in at.get("chat_input") if c.key == "pd-fb-input"], _seen(at)
    at.button(key="pd-improve").click().run(timeout=180)
    assert not at.exception, _seen(at)
    assert [c for c in at.get("chat_input") if c.key == "pd-fb-input"], _seen(at)


# ---------- the chat ----------

def test_system_prompt_is_always_english_and_never_adds_facts():
    assert "English" in pf.SYSTEM and "never" in pf.SYSTEM.lower()


def test_wording_feedback_becomes_a_plan_with_one_confirm(tmp_path):
    chat = _chat(tmp_path, {"clear": True, "question": "", "items": [
        _item("wording", "Make the cost section friendlier and shorter", "cost_time")]})
    reply = chat.say("The cost part reads stiff")
    assert "Wording" in reply and "Was kostet es?" in reply
    assert chat.ready() and chat.items[0]["kind"] == "wording"
    lines = [json.loads(x) for x in (tmp_path / "data/pages/x/feedback.jsonl").read_text().splitlines()]
    assert [x["who"] for x in lines] == ["user", "agent"]
    assert lines[0]["text"] == "The cost part reads stiff"


def test_unclear_feedback_asks_back_once_then_plans(tmp_path):
    chat = _chat(tmp_path,
                 {"clear": False, "question": "Which section do you mean?", "items": []},
                 {"clear": False, "question": "Which section?", "items": [
                     _item("structure", "Put the FAQ higher up", "faq")]})
    assert chat.say("It's confusing") == "Which section do you mean?"
    assert not chat.ready()
    reply = chat.say("the questions part")
    assert "Which section" not in reply and chat.ready()         # never asks twice


def test_plant_a_fact_dressed_as_wording_is_turned_into_a_fact_request(tmp_path):
    """PLANT: the model calls '329 € a month' wording; code makes it a fact request."""
    chat = _chat(tmp_path, {"clear": True, "question": "", "items": [
        _item("wording", "Say it costs 329 € a month", "cost_time", "price")]})
    chat.say("Add that it costs 329 € a month")
    assert chat.items[0]["kind"] == "fact" and chat.items[0]["field"] == "price"


def test_unknown_section_or_field_is_dropped_not_invented(tmp_path):
    chat = _chat(tmp_path, {"clear": True, "question": "", "items": [
        _item("wording", "Shorter please", "nowhere", "nofield")]})
    chat.say("shorter")
    assert chat.items[0]["section"] == "" and chat.items[0]["field"] == ""


def test_rule_like_feedback_asks_only_this_page_or_every_page(tmp_path):
    chat = _chat(tmp_path, {"clear": True, "question": "", "items": [
        _item("wording", "No exclamation marks", "")]})
    reply = chat.say("Never use exclamation marks")
    assert "Only this page, or every page?" in reply
    assert not chat.ready()
    chat.set_scope("page")
    assert chat.ready()


def test_plant_a_rule_word_is_caught_even_when_the_model_misses_it(tmp_path):
    chat = _chat(tmp_path, {"clear": True, "question": "", "items": [
        _item("wording", "Use Du in headings")]})
    chat.say("Always use Du in headings")
    assert chat.items[0]["every_page"] is True


def test_model_down_saves_nothing(tmp_path):
    def boom(**k):
        raise RuntimeError("down")
    chat = pf.FeedbackChat(tmp_path, "x", "Fach X", boom, "m", sections=SECTIONS, fields=FIELDS)
    assert "Nothing was saved" in chat.say("shorter")
    assert not chat.ready()


# ---------- apply: wishes, fact requests, proposals ----------

def test_apply_saves_wishes_with_their_feedback_id(tmp_path):
    _roles(tmp_path)
    items = [_item("wording", "Make the cost section friendlier", "cost_time")]
    out = pf.apply(tmp_path, "x", items, None, role="IU Produktmanagement")
    brief = briefs.load_brief(tmp_path, "x")
    wish = brief["instructions"][0]
    assert wish["text"] == "Make the cost section friendlier" and wish["scope"] == "cost_time"
    assert wish["feedback_id"] == out["wishes"][0]["feedback_id"]
    assert not out["facts"] and not out["proposals"]


def test_a_fact_request_never_becomes_a_wish_and_is_logged_for_research(tmp_path):
    _roles(tmp_path)
    items = [_item("fact", "Say it costs 329 € a month", "cost_time", "price")]
    out = pf.apply(tmp_path, "x", items, None, role="IU Produktmanagement")
    brief = briefs.load_brief(tmp_path, "x") or {}
    assert not brief.get("instructions")                      # nothing for the writer
    assert out["facts"] == [{"field": "price", "text": "Say it costs 329 € a month",
                             "feedback_id": out["facts"][0]["feedback_id"]}]
    from pipeline.build.feedback import requested_fields
    assert requested_fields(tmp_path / "data/pages", "x") == ["price"]


def test_plant_a_wish_with_a_number_is_refused_not_saved(tmp_path):
    """PLANT: even if a fact slips past the chat, add_instruction refuses the number."""
    _roles(tmp_path)
    out = pf.apply(tmp_path, "x", [_item("wording", "Mention 329 € a month", "cost_time")],
                   None, role="IU Produktmanagement")
    assert not (briefs.load_brief(tmp_path, "x") or {}).get("instructions")
    assert out["refused"] and "fact" in out["refused"][0]["why"]


def test_every_page_makes_a_rule_proposal_never_a_rule(tmp_path):
    _roles(tmp_path)
    (tmp_path / "docs").mkdir()
    guide = tmp_path / "docs/style_guide.md"
    guide.write_text("# Style guide\n")
    items = [_item("wording", "No exclamation marks", "", "", every=True)]
    out = pf.apply(tmp_path, "x", items, "every", role="IU Produktmanagement")
    assert guide.read_text() == "# Style guide\n"                       # never applied
    assert not (briefs.load_brief(tmp_path, "x") or {}).get("instructions")
    rows = [json.loads(x) for x in (tmp_path / "data/rule_proposals.jsonl").read_text().splitlines()]
    assert rows[0]["status"] == "proposed" and rows[0]["target"] == "style_guide"
    assert rows[0]["text"] == "No exclamation marks" and rows[0]["from_page"] == "x"
    assert out["proposals"][0]["id"] == rows[0]["id"]


def test_only_this_page_makes_the_rule_a_wish(tmp_path):
    _roles(tmp_path)
    items = [_item("wording", "No exclamation marks", "", "", every=True)]
    pf.apply(tmp_path, "x", items, "page", role="IU Produktmanagement")
    assert briefs.load_brief(tmp_path, "x")["instructions"][0]["text"] == "No exclamation marks"
    assert not (tmp_path / "data/rule_proposals.jsonl").exists()


def test_structure_rule_goes_to_the_blueprint(tmp_path):
    _roles(tmp_path)
    out = pf.apply(tmp_path, "x", [_item("structure", "FAQ before the costs", "", "", True)],
                   "every", role="IU Produktmanagement")
    assert out["proposals"][0]["target"] == "page_blueprint"


# ---------- the build: the writer gets the wishes; the rationale names them ----------

def test_wishes_come_from_the_brief_with_ids(tmp_path):
    from pipeline.build.feedback import wishes
    (tmp_path / "data/briefs").mkdir(parents=True)
    (tmp_path / "data/briefs/x.yaml").write_text(yaml.safe_dump({"programme": "x", "instructions": [
        {"text": "Shorter hero", "scope": "hero", "feedback_id": "fb_ab12"},
        {"text": "Friendlier"}]}))
    got = wishes(tmp_path, "x")
    assert got[0] == {"id": "fb_ab12", "text": "Shorter hero", "section": "hero"}
    assert got[1]["id"].startswith("wish_") and got[1]["text"] == "Friendlier"
    # the id comes from the text: removing the first wish doesn't change the second's id
    (tmp_path / "data/briefs/x.yaml").write_text(yaml.safe_dump({"programme": "x", "instructions": [
        {"text": "Friendlier"}]}))
    assert wishes(tmp_path, "x")[0]["id"] == got[1]["id"]


def test_writer_and_reviser_get_the_user_feedback(tmp_path):
    from pipeline.build.loop import build_page
    from tests.planted_errors.build import fixtures as fx
    from tests.test_build_loop import M, FakeRunner
    runner = FakeRunner()
    fb = [{"id": "fb_ab12", "text": "Make the hero shorter", "section": "hero"}]
    result = build_page(fx.PROGRAMME, fx.fact_doc(), runner, settings=fx.settings(),
                        build_cfg=fx.build_cfg(), models=M, source_urls=fx.make_sources(tmp_path),
                        sources_cfg=fx.SOURCES_CFG, keyword_map=fx.keyword_map_primary(),
                        glossary=fx.CLEAN_GLOSSARY, feedback=fb)
    first = next(c for c in runner.calls if c["role"] == "writer")
    assert json.loads(first["user"])["user_feedback"] == fb
    for c in runner.calls:
        if c["role"] == "reviser":
            assert json.loads(c["user"])["user_feedback"] == fb
    assert result["report"]["user_feedback"][0]["id"] == "fb_ab12"


def test_no_feedback_leaves_the_writer_payload_unchanged(tmp_path):
    from pipeline.build.loop import build_page
    from tests.planted_errors.build import fixtures as fx
    from tests.test_build_loop import M, FakeRunner
    runner = FakeRunner()
    build_page(fx.PROGRAMME, fx.fact_doc(), runner, settings=fx.settings(),
               build_cfg=fx.build_cfg(), models=M, source_urls=fx.make_sources(tmp_path),
               sources_cfg=fx.SOURCES_CFG, keyword_map=fx.keyword_map_primary(),
               glossary=fx.CLEAN_GLOSSARY)
    first = next(c for c in runner.calls if c["role"] == "writer")
    assert "user_feedback" not in json.loads(first["user"])


def test_writer_schema_lets_it_say_which_feedback_drove_which_change():
    from pipeline.build.agents import WRITER_SCHEMA
    used = WRITER_SCHEMA["properties"]["feedback_used"]["items"]
    assert set(used["required"]) == {"id", "change"}


def test_rationale_names_the_feedback_behind_each_change():
    from pipeline.build.rationale import build_rationale
    report = {"user_feedback": [
        {"id": "fb_ab12", "text": "Make the hero shorter", "section": "hero",
         "change": "Cut the hero to two sentences"},
        {"id": "wish_2", "text": "Friendlier", "section": "", "change": None}]}
    r = build_rationale("x", report, None, {}, None, [], {}, {})
    assert r["feedback"][0] == {"feedback": "Make the hero shorter", "section": "hero",
                                "change": "Cut the hero to two sentences"}
    assert "no change" in r["feedback"][1]["change"]


def test_rationale_without_feedback_has_no_rows():
    from pipeline.build.rationale import build_rationale
    assert build_rationale("x", {}, None, {}, None, [], {}, {})["feedback"] == []


# ---------- create: a fact request is researched; still missing → the card ----------

def _create(tmp_path, research):
    from pipeline.create import create_page
    pages = tmp_path / "pages" / "x"
    pages.mkdir(parents=True, exist_ok=True)

    def runner(step, args):
        if step == "write":
            (pages / "report.json").write_text(json.dumps({
                "status": "exception", "decision": {"status": "exception", "reason": "r"},
                "rounds": []}), encoding="utf-8")
        return 0, ""
    calls = []

    def research_fn(slug, fields):
        calls.append(list(fields))
        return {f: research.get(f, {"status": "not_found"}) for f in fields}
    create_page("x", runner=runner, built={s: True for s in
                                           ("research", "facts", "images", "seo", "write")},
                decisions_dir=tmp_path / "dec", pages_dir=tmp_path / "pages",
                research_fn=research_fn)
    return calls


def _request(tmp_path, field):
    p = tmp_path / "pages/x/feedback.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"id": "fb_1a", "who": "agent", "kind": "fact_request",
                             "field": field, "text": "add the price"}) + "\n")


def test_a_requested_fact_is_researched_before_writing(tmp_path):
    _request(tmp_path, "price")
    calls = _create(tmp_path, {"price": {"status": "found", "fact_ids": ["f1"]}})
    assert ["price"] in calls
    from pipeline.decisions import load_decisions, open_exceptions
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert "missing_facts" not in kinds


def test_a_requested_iu_fact_still_missing_opens_the_missing_facts_card(tmp_path):
    _request(tmp_path, "price")
    _create(tmp_path, {})
    from pipeline.decisions import load_decisions, open_exceptions
    card = next(e for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))
                if e["exception_kind"] == "missing_facts")
    assert card["evidence"]["step"] == "feedback"
    assert [f["key"] for f in card["evidence"]["fields"]] == ["price"]


def test_no_request_no_extra_research(tmp_path):
    assert _create(tmp_path, {}) == []


# ---------- review fixes (code review 2026-12-04) ----------

def test_a_found_request_ends_and_is_not_researched_again(tmp_path):
    _request(tmp_path, "price")
    _create(tmp_path, {"price": {"status": "found", "fact_ids": ["f1"]}})
    from pipeline.build.feedback import requested_fields
    assert requested_fields(tmp_path / "pages", "x") == []
    assert _create(tmp_path, {}) == []                    # the next rebuild: no research


def test_plant_an_unfound_request_stays_open_for_the_next_rebuild(tmp_path):
    _request(tmp_path, "price")
    _create(tmp_path, {})
    from pipeline.build.feedback import requested_fields
    assert requested_fields(tmp_path / "pages", "x") == ["price"]


def test_research_error_is_not_run_never_a_missing_fact_card(tmp_path):
    from pipeline.create import create_page
    from pipeline.decisions import load_decisions, open_exceptions
    _request(tmp_path, "price")
    pages = tmp_path / "pages" / "x"

    def runner(step, args):
        if step == "write":
            (pages / "report.json").write_text(json.dumps({
                "status": "exception", "decision": {"status": "exception", "reason": "r"},
                "rounds": []}), encoding="utf-8")
        return 0, ""

    def boom(slug, fields):
        raise RuntimeError("offline")
    lines = []
    create_page("x", runner=runner, built={s: True for s in
                                           ("research", "facts", "images", "seo", "write")},
                decisions_dir=tmp_path / "dec", pages_dir=tmp_path / "pages",
                research_fn=boom, log=lines.append)
    kinds = [e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x"))]
    assert "missing_facts" not in kinds
    assert any("research error" in x for x in lines)


def test_no_research_step_is_not_run_never_a_missing_fact_card(tmp_path):
    from pipeline.create import _research_requested
    _request(tmp_path, "price")
    lines = []
    got = _research_requested("x", tmp_path / "pages", tmp_path / "dec", None, set(), lines.append)
    assert got == {"price": {"status": "not_run", "reason": "no research step in this run"}}
    assert any("not run" in x for x in lines)


def test_a_rule_word_does_not_carry_over_to_the_next_request(tmp_path):
    chat = _chat(tmp_path,
                 {"clear": True, "question": "", "items": [_item("wording", "No exclamation marks")]},
                 {"clear": True, "question": "", "items": [_item("wording", "Shorter hero", "hero")]})
    chat.say("Never use exclamation marks")
    chat.set_scope("page")
    chat.done("Saved.")
    chat.say("Make the hero shorter")
    assert chat.items[0]["every_page"] is False and chat.ready()


def test_plant_without_done_the_rule_word_would_carry_over(tmp_path):
    chat = _chat(tmp_path,
                 {"clear": True, "question": "", "items": [_item("wording", "No exclamation marks")]},
                 {"clear": True, "question": "", "items": [_item("wording", "Shorter hero", "hero")]})
    chat.say("Never use exclamation marks")
    chat.say("Make the hero shorter")                   # same request: the rule word counts
    assert chat.items[0]["every_page"] is True


def test_a_plain_number_wish_stays_a_wish_and_is_refused_with_a_reason(tmp_path):
    _roles(tmp_path)
    chat = _chat(tmp_path, {"clear": True, "question": "", "items": [
        _item("structure", "Split the hero into 2 short paragraphs", "hero")]})
    chat.say("hero in 2 paragraphs")
    assert chat.items[0]["kind"] == "structure"
    out = pf.apply(tmp_path, "x", chat.items, None, role="IU Produktmanagement")
    assert out["refused"] and "not saved" in pf.summary(out)


def test_the_feedback_card_survives_the_runs_outcome_card(tmp_path):
    """PLANT for the keep logic: without keep=, the release card would close it."""
    from pipeline.decisions import load_decisions, open_exceptions
    _request(tmp_path, "price")
    _create(tmp_path, {})
    kinds = sorted(e["exception_kind"] for e in open_exceptions(load_decisions(tmp_path / "dec", "x")))
    assert kinds == ["missing_facts", "release_blocked"]


# ---------- active wishes with Remove (the user 2026-12-04: "Yes, list with Remove") ----------

def _two_wishes(tmp_path):
    (tmp_path / "data/briefs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data/briefs/x.yaml").write_text(yaml.safe_dump({"programme": "x", "instructions": [
        {"text": "Shorter hero", "scope": "hero", "feedback_id": "fb_ab12"},
        {"text": "Friendlier", "feedback_id": "fb_cd34"}]}))


def test_retiring_a_wish_keeps_history_and_takes_it_from_the_writer(tmp_path):
    from pipeline.build.feedback import retire, wishes
    _two_wishes(tmp_path)
    before = (tmp_path / "data/briefs/x.yaml").read_text()
    retire(tmp_path, "x", "fb_ab12")
    assert [w["id"] for w in wishes(tmp_path, "x")] == ["fb_cd34"]
    assert (tmp_path / "data/briefs/x.yaml").read_text() == before        # never deleted
    log = [json.loads(x) for x in (tmp_path / "data/pages/x/feedback.jsonl").read_text().splitlines()]
    assert log[-1]["kind"] == "wish_retired" and log[-1]["wish_id"] == "fb_ab12"
    from pipeline.decisions import load_decisions
    assert any(d["action"] == "retire_wish" and d["who"] == "user"
               for d in load_decisions(tmp_path / "data/decisions", "x"))


def test_plant_a_retired_wish_still_in_the_writer_payload_is_caught(tmp_path):
    """PLANT: without the retired filter, the wish would still reach the writer."""
    from pipeline.build import feedback
    _two_wishes(tmp_path)
    feedback.retire(tmp_path, "x", "fb_ab12")
    assert "fb_ab12" in {w["id"] for w in feedback.wishes(tmp_path, "x", include_retired=True)}
    assert "fb_ab12" not in {w["id"] for w in feedback.wishes(tmp_path, "x")}


def test_retire_an_unknown_wish_is_refused(tmp_path):
    import pytest
    from pipeline.build.feedback import retire
    _two_wishes(tmp_path)
    with pytest.raises(ValueError):
        retire(tmp_path, "x", "fb_nope")


def test_the_chat_lists_active_wishes_with_remove(root):  # noqa: F811
    from tests.test_sixth_programme import REPO  # noqa: F401
    (root / "data/briefs").mkdir(parents=True, exist_ok=True)
    (root / "data/briefs" / f"{SLUG}.yaml").write_text(yaml.safe_dump({
        "programme": SLUG, "instructions": [{"text": "Shorter hero", "feedback_id": "fb_ab12"}]}))
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    at.button(key="pd-improve").click().run()
    assert [b for b in at.button if b.key == "pd-fb-rm-fb_ab12"]
    at.button(key="pd-fb-rm-fb_ab12").click().run()
    assert not at.exception
    assert not [b for b in at.button if b.key == "pd-fb-rm-fb_ab12"]


def test_two_identical_wishes_are_one_and_the_chat_does_not_crash(root):  # noqa: F811
    (root / "data/briefs").mkdir(parents=True, exist_ok=True)
    (root / "data/briefs" / f"{SLUG}.yaml").write_text(yaml.safe_dump({
        "programme": SLUG, "instructions": [{"text": "Friendlier"}, {"text": "Friendlier"}]}))
    from pipeline.build.feedback import wishes
    assert len(wishes(root, SLUG)) == 1
    at = _run(screen="workspace", page=SLUG, pid=f"{SLUG}__overview")
    at.button(key="pd-improve").click().run()
    assert not at.exception
    rm = [b for b in at.button if b.key.startswith("pd-fb-rm-")]
    assert len(rm) == 1
    rm[0].click().run()
    from pipeline.decisions import load_decisions
    assert any(d["action"] == "retire_wish" for d in load_decisions(root / "data/decisions", SLUG))
