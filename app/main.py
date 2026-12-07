"""IU Programme Page Workbench v2 (Handover §10 "Workbench v2").

Run: .venv/bin/streamlit run app/main.py
Organised around building a page: pick a page, follow its 8 steps, see the checks on the page.
"""
from __future__ import annotations

import functools
import json
from datetime import date, datetime, timezone
import sys
from pathlib import Path

import os  # noqa: E402

CODE = Path(__file__).resolve().parent.parent
if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))
# Data + config folder. Tests point it at a copy with a made-up programme (Part 1 step 3:
# every screen renders for any programme); the app itself always uses the project folder.
ROOT = Path(os.environ.get("WORKBENCH_ROOT") or CODE).resolve()

from html import escape  # noqa: E402
from urllib.parse import quote  # noqa: E402

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
import yaml  # noqa: E402

from pipeline import decisions as decisionlog  # noqa: E402
from pipeline.images.reuse import images_dir  # noqa: E402
from pipeline.util import load_yaml as _load_yaml  # noqa: E402
from pipeline.util import read_yaml
from app import (issues_view, variants_view, advice, briefs, source_checks, faq_view, leads_view, page_checks, pages_index, data, ui, run_text, fact_view, loop_view, how_view, facts as factsdb, keywords as kwdb, rationale,  # noqa: E402
                 exception_view, overview, page_picker, patterns as patterndb, refresh_view, review,
                 spend_view,
                 rules as rulesdb, theme, workflow)
from pipeline.checks.text import (check_glossary,  # noqa: E402
                                  load_explanations, load_glossary, load_rules,
                                  run_text_checks)

SOURCES = ROOT / "data" / "sources"
FACTS = ROOT / "data" / "facts"
PAGES = ROOT / "data" / "pages"
REVIEWS = ROOT / "data" / "reviews" / "decisions.jsonl"
RULE_LOG = ROOT / "data" / "reviews" / "rule_changes.jsonl"
FACT_LOG = ROOT / "data" / "reviews" / "fact_changes.jsonl"
EXAMPLES = ROOT / "tests" / "rule_examples.yaml"
RUNS = ROOT / "data" / "runs"
PY = sys.executable
WIDE = {"hide_index": True, "width": "stretch"}

st.set_page_config(page_title="IU Workbench", layout="wide")


def _target_score():
    """target_score from config/settings.yaml (R6: a score always shows its target)."""
    try:
        return read_yaml(ROOT / "config" / "settings.yaml").get("target_score")
    except (OSError, AttributeError, yaml.YAMLError):
        return None


# ---------- helpers ----------

def load_yaml(rel: str) -> dict:
    return _load_yaml(ROOT / rel)


def programmes() -> list[dict]:
    """config/programmes.yaml + the programmes added here (pipeline/registry.programme_list)."""
    from pipeline import registry
    try:
        return registry.programme_list(ROOT)
    except ValueError as e:                  # a broken config: said on every screen, no crash
        st.error(f"config/programmes.yaml can't be used: {e}. Fix the file.")
        return []


def start_run(kind: str, args: list[str]) -> bool:
    """Start a pipeline command in the background (bug fix 2026-12-02: the app never waits on
    a run). One run per kind at a time; run_panel shows its live log."""
    if data.start_run(RUNS, kind, args) is None:
        if data.run_status(RUNS, kind)["running"]:
            st.warning(f"A {kind} run is already going. Its log is below.")
        else:
            st.error(f"Could not start {kind}: the command didn't launch. Nothing was changed.")
            return False
    st.session_state[f"_watch_{kind}"] = True
    return True


@st.fragment(run_every=2)
def run_panel(kind: str, nested: bool = False) -> None:
    """Live log of a background run, refreshed every 2 s without blocking the app. When the
    run ends, the whole screen reloads once so strip and inbox show the outcome."""
    s = data.run_status(RUNS, kind)
    watching = st.session_state.get(f"_watch_{kind}")
    if s["running"]:
        st.info(f"{run_text.run_line(kind, True)}. You can switch screens; it keeps going.")
        line = loop_view.progress_line(_progress(kind), _cfg("config/build.yaml"))
        if line:                          # only what the pipeline wrote; never a guessed round
            st.caption(line)
        if nested:                        # inside Inputs: a toggle, never a second expander
            if st.toggle("Show log", key=f"log-{kind}"):
                st.code(s["log"][-8000:] or "starting…")
        else:
            with st.expander("Show log"):                     # part 10: raw log on demand
                st.code(s["log"][-8000:] or "starting…")
        st.session_state[f"_watch_{kind}"] = True
    elif watching and s["exit_code"] is not None:
        st.session_state[f"_watch_{kind}"] = False
        tail = next((ln for ln in reversed(s["log"].splitlines()) if ln.strip()), "")
        st.session_state[f"_done_{kind}"] = (s["exit_code"], tail)
        st.rerun(scope="app")
    done = st.session_state.get(f"_done_{kind}")
    if done and not s["running"]:
        code, tail = done
        (st.success if code == 0 else st.error)(f"{run_text.run_line(kind, False, code)} · {tail}")


def _progress(kind: str) -> dict | None:
    """data/pages/<slug>/progress.json of a create / rebuild run (written by the build loop)."""
    head, _, rest = kind.partition("-")
    if head not in ("create", "rebuild") or not rest:
        return None
    try:
        return json.loads((PAGES / rest.split("__")[0] / "progress.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None


def all_checks(html: str, slug: str) -> list:
    """Every check we have today, for one page."""
    return (run_text_checks(html, load_rules())          # keywords: research picks minus drops
            + [check_glossary(html, load_glossary()), kwdb.keyword_check(html, slug, ROOT / "data" / "keywords")])




# ---------- screen 1: pages ----------

def overview_screen() -> None:
    """Overview (docs/workbench_design_system.md R3): header sentence, what waits for the user
    (3 cards visible), the request chat full width, one row per programme, then patterns (with
    proof), budget and activity collapsed to one line each. Nothing pre-listed beyond the
    programmes in config."""
    progs = programmes()
    from pipeline import registry
    for problem in registry.problems(ROOT):          # never a silent gap in the programme list
        st.warning(f"Programmes not shown: {problem}. Fix the file; nothing else is affected.")
    summaries = []
    for p in progs:
        try:
            summaries.append(overview.programme_summary(p, ROOT))
        except (OSError, ValueError, TypeError, KeyError) as err:  # one broken programme never hides the rest
            st.warning(f"{p.get('name', p.get('slug'))}: could not be read ({err}).")
    readable = [p for p in progs if p["slug"] in {s["slug"] for s in summaries}]
    t = overview.totals(summaries)
    last = max((s["last_run"] for s in summaries if s["last_run"]), default=None)
    cards = _current_cards(overview.waits_across(summaries), summaries)
    st.html("<p class='wb-eyebrow'>Overview</p>")
    st.title("Programmes")
    st.caption(overview.header_sentence(t, len(cards), unreadable=len(progs) - len(summaries)))
    waits_panel(summaries, cards)
    request_chat_panel(readable)                                 # full width (item 16)
    st.subheader("Programmes")
    st.html(overview.programme_table_html(pages_index.programme_rows(readable, ROOT),
                                           target=_target_score()))
    # decision 2: one collapsed line each under the table; proof is in the open line
    pats = patterndb.diagnosis_patterns(ROOT, slugs=[s["slug"] for s in summaries])
    with st.expander(overview.patterns_line(pats)):
        if not pats:
            st.html("<p class='wb-notrun'>No pattern across pages yet.</p>")
        for pat in pats:
            st.html(overview.patterns_html([pat]))
            st.caption(f"Proof: {pat['pages']} pages. {pat['why']}")
            st.dataframe(pd.DataFrame([{
                "Programme": x["programme"], "Page": x["label"],
                "Rounds with it": ", ".join(map(str, x["rounds"])),
                "Now": "still failing" if x["still_failing"] else "fixed",
                "Example": x["cause"]} for x in pat["proof"]]), **WIDE)
    broken = any(s.get("log_broken") for s in summaries)
    with st.expander(overview.activity_line(last, broken=broken)):
        if broken:
            st.html("<p class='wb-notrun'>A decision log can't be read; its activity is missing "
                    "here until it is repaired.</p>")
        st.html(overview.activity_html(overview.activity(readable, ROOT)))
    budget = overview.budget(ROOT)                    # the user: keep it, last and quiet
    with st.expander(overview.budget_line(budget)):
        st.caption(f"Model calls run on the Claude Code login: no API bill. "
                   f"{budget['cached_answers']} answers cached; repeat runs reuse them.")


def request_chat_panel(progs: list[dict]) -> None:
    """Reset checklist item 16: just the chat, full width. The model leads; code checks the
    draft and speaks only when it blocks something; one confirmation at the end."""
    from app import request_agent
    from pipeline.llm import claude_code_runner
    hosts = list(((load_yaml("config/sources.yaml").get("tiers") or {}).get(1) or {}).get("domains") or [])
    ask = st.session_state.pop("ask", None)
    if ask or "chat" not in st.session_state:
        st.session_state["chat"] = request_agent.Chat(
            progs, hosts, runner=claude_code_runner,
            model=load_yaml("config/models.yaml")["agents"]["request_agent"])
        if ask == "improve" and st.session_state.get("page") in {p["slug"] for p in progs}:
            slug = st.session_state["page"]
            name = next(p.get("name") or slug for p in progs if p["slug"] == slug)
            st.session_state["chat"].draft = {"kind": "improve", "programme": slug,
                                              "programme_name": name}
    chat = st.session_state["chat"]
    chat.progs = progs
    if not getattr(chat, "brief_fields", None):          # fields IU itself can state
        chat.brief_fields = [f["key"] for f in briefs.brief_fields(load_yaml("config/fact_fields.yaml"))]
    if not getattr(chat, "labels", None):                 # plain labels for the per-fact lines
        chat.labels = {f["key"]: f.get("label") or f["key"]
                       for f in load_yaml("config/fact_fields.yaml").get("fields") or []}
    with st.container(key="wb-ask"):
        head, add = st.columns([4, 1], vertical_alignment="center")
        head.markdown("**Add a programme or improve a page**")
        if add.button("Add a programme", key="ask-add",
                      help="The agent asks for the name and the degree; the agents look for "
                           "the iu.de page and the facts themselves."):
            chat.draft = {"kind": "new"}            # the user 2026-12-04: no "set aside" line
            st.session_state["ask-hold"] = False
            opening = ("Which programme do you want to add? Its name and degree are enough: the "
                       "agents look for its iu.de page and the facts themselves.")
            if not (chat.history and chat.history[-1] == ("agent", opening)):   # never twice
                chat.history.append(("agent", opening))
            st.rerun()
        st.caption("Write what you need in your own words. The agent asks back when something "
                   "is missing and never adds facts: those come only from sources and from "
                   "what you tell it.")
        for who, text in chat.history:
            st.chat_message("user" if who == "user" else "assistant").write(text)
        if (request_agent.ready(chat.draft) and not st.session_state.get("ask-hold")
                and not getattr(chat, "blocked", False)):
            _chat_confirm(chat, progs)
        text = st.chat_input("e.g. “New page about <subject>” or “Make the <programme> page "
                             "clearer about part-time study”", key="ask-input")
        if text:
            st.session_state["ask-hold"] = False
            with st.spinner("The agent is reading…"):
                chat.say(text)
            st.rerun()


def _chat_confirm(chat, progs: list[dict]) -> None:
    """The one confirmation, as buttons under the last message."""
    d = chat.draft
    only_q = d["kind"] == "improve" and d.get("question") and not d.get("change")
    # the role is set once under System and filled in (the user 2026-12-04): no question here
    role = briefs.default_role(ROOT)
    try:
        bar = st.container(horizontal=True)
    except TypeError:
        bar = st.container()
    if d["kind"] == "new":
        go = bar.button("Create page", type="primary", key="ask-create",
                        help="Adds the programme and starts the pipeline for its overview page.")
    elif only_q:
        go = bar.button("Add the question", type="primary", key="ask-question",
                        help="Adds it to this programme's FAQ questions (no run, no spend). The "
                             "next Rebuild researches it; it goes on the page once a fact "
                             "answers it.")
    else:
        go = bar.button("Save and run again", type="primary", key="ask-save",
                        help="Saves the wish for the writer (never a fact) and rebuilds the page.")
    if bar.button("Change something", key="ask-change",
                  help="Keeps the conversation; tell the agent what to change."):
        chat.history.append(("agent", "What should I change?"))
        st.session_state["ask-hold"] = True          # no confirmation until the next message
        st.rerun()
    if not go:
        return
    from app import request_agent
    if only_q:
        chat.history.append(("agent", _add_faq_question(d["programme"], d["question"])))
        chat.draft = {}                   # saved: a second click can't add it twice
        st.rerun()
        return
    try:
        if d["kind"] == "new":
            slug = request_agent.slug_for(d["name"])
            brief = (request_agent.brief_from_draft(d, slug, role, date.today().isoformat())
                     if d.get("brief") else None)
            briefs.add_programme_with_brief(
                ROOT, slug=slug, name=d["name"], degree=d["degree"], hub=d.get("source_url") or "",
                brief=brief, photos={}, fact_fields=load_yaml("config/fact_fields.yaml"),
                sources_cfg=load_yaml("config/sources.yaml"))
        else:
            slug = d["programme"]
            briefs.add_instruction(ROOT, slug, d["change"], "", role,
                                   briefs.load_roles(ROOT / "config" / "briefs.yaml"),
                                   load_yaml("config/fact_fields.yaml"),
                                   request_id=f"{slug}__overview")
            if d.get("question"):
                chat.history.append(("agent", _add_faq_question(slug, d["question"])))
    except (ValueError, OSError) as err:
        chat.history.append(("agent", f"Not saved: {err}."))
        st.rerun()
        return
    chat.draft = {}                       # saved: a second click can't save it twice
    if not start_run(f"create-{slug}", [PY, "-m", "pipeline.run", "create", "--programme", slug]):
        chat.history.append(("agent", "Saved, but the run didn't start. Open the page and use "
                                      "“Rebuild this page”."))
        return
    del st.session_state["chat"]
    st.session_state.update(page=slug, pid=f"{slug}__overview", screen="workspace")
    st.rerun()


def _add_faq_question(slug: str, question: str) -> str:
    """The chat's FAQ question into data/questions/<slug>.json, via Build's own function (the
    same as `python -m pipeline.build.faq add`), in-process so the chat can say at once
    whether it was new. Never an answer: a gap until Facts' research matches facts to it."""
    from pipeline.build import faq
    try:
        out = faq.add_user_question(slug, question, root=ROOT)
    except (ValueError, OSError) as err:
        return f"The question wasn't added: {err}."
    if not out.get("added"):
        return f"“{question}” is already in the FAQ questions; nothing changed."
    return (f"Added “{question}” to the FAQ questions. The next Rebuild researches it; it "
            "goes on the page once a fact answers it.")


def _current_cards(cards: list[dict], summaries: list[dict]) -> list[dict]:
    """Only the latest run speaks (the user after Rebuild, 2026-12-03): run cards older than a
    page's report are superseded; a report's stop card is one link card ("Not released: …")
    in place of that page's run and held-back cards."""
    reps = {s["slug"]: page_picker._report(PAGES / s["slug"]) or {} for s in summaries}
    exc = {e["id"]: (s["slug"], e) for s in summaries for e in s["exceptions"]}
    out, stopped = [], set()
    for c in cards:
        items = [exc[i] for i in c.get("ids") or [] if i in exc]
        gap_open = {sl: any(e.get("exception_kind") == "top_fact_gap" for e in s2["exceptions"])
                    for s2 in summaries for sl in [s2["slug"]]}
        if items and all(loop_view.superseded(e, reps.get(sl) or {}, stop_enabled=loop_view.stop_action_enabled(
                reps.get(sl) or {}, gap_open.get(sl, False))) for sl, e in items):
            continue
        sl0 = c["slugs"][0]
        if c.get("kind") == "held_back" and loop_view.stop_action_enabled(
                reps.get(sl0) or {}, gap_open.get(sl0, False)):
            continue
        out.append(c)
    for s in summaries:
        rep = reps.get(s["slug"]) or {}
        if isinstance(rep.get("stop_card"), dict) and s["slug"] not in stopped:
            stopped.add(s["slug"])
            out.append({"kind": "stop_card", "programmes": [s["name"]], "slugs": [s["slug"]],
                        "ids": [], "page": "overview",
                        "title": f"Not released: {loop_view.stop_sentence(rep)}"})
    return out


def waits_panel(summaries: list[dict], cards: list[dict] | None = None) -> None:
    """At the top of the Overview (the user 2026-12-02). Plain buttons on each card; a reason is
    optional and sits in a small 'Add a note' field; a comment needs text."""
    cards = overview.waits_across(summaries) if cards is None else cards
    st.subheader(f"Waits for you ({len(cards)})" if cards else "Waits for you")
    if not cards:
        st.write("Nothing waits for you: the agents decided everything so far.")
    by_id = {e["id"]: (s["slug"], e) for s in summaries for e in s["exceptions"]}
    SHOWN = overview.CARDS_SHOWN                  # R2: the rest one click away
    from app import request_agent
    chat = st.session_state.get("chat")                  # R1: a ready chat confirmation leads
    talking = bool(chat and request_agent.ready(chat.draft) and not st.session_state.get("ask-hold")
                   and not getattr(chat, "blocked", False))
    lead = not talking                                    # else the first card with buttons leads
    for c in cards[:SHOWN]:
        if _wait_card(c, by_id, lead=lead):
            lead = False
    if len(cards) > SHOWN:
        with st.expander(f"Show {len(cards) - SHOWN} more"):
            for c in cards[SHOWN:]:
                _wait_card(c, by_id)


def _wait_card(c: dict, by_id: dict, lead: bool = False) -> bool:
    """Draws one card; True if it drew decision buttons (so it took the lead if offered)."""
    items = [by_id[x] for x in c["ids"] if x in by_id]
    ident = c["ids"][0] if c["ids"] else f"{c['slugs'][0]}-{c.get('page', '')}"
    if items and items[0][1].get("exception_kind") == "missing_facts":
        with st.container(key=f"wb-exc-ov-{ident}"):
            st.html(f"<p class='wb-eyebrow'>{escape(' · '.join(c['programmes']))}</p>")
            _missing_facts_form(items[0][0], items[0][1], f"ov-{ident}", lead)
        return True
    with st.container(key=f"wb-exc-ov-{ident}"):
        text, act = st.columns([3, 2], vertical_alignment="center")
        text.html(f"<p class='wb-eyebrow'>{escape(' · '.join(c['programmes']))}</p>"
                  f"<p class='wb-small'>{escape(c['title'])}</p>")
        if not items:
            text.html(exception_view.card_html({
                "about": f"{' · '.join(c['programmes'])} · overview page",
                "tried": ["not recorded on this card: the page lists each check and what the "
                          "agents tried"],
                "why_not": c["title"], "ways": ["Open this page to decide"]}, title=c["title"]))
            act.html(f"<a href='?screen=workspace&amp;page={escape(quote(c['slugs'][0], safe=''))}"
                     f"{('&amp;key=' + quote(c['page'], safe='')) if c.get('page') else ''}' "
                     "target='_self'>Open this page to decide</a>")
            return False
        slug0, e0 = items[0]
        proof = len(items) == 1 and _proof_hosts(e0)          # one page: proof can go there
        first = next(((sl, e) for sl, e in items if _untried_gap(sl, e)), None)   # any folded gap
        _card_context(text, slug0, e0, " · ".join(c["programmes"]), _button_ways(e0, proof, bool(first)))
        if first:
            _research_way(act, first[0], first[1], f"ov-{ident}", "primary" if lead else "secondary")
        _decision_buttons(act, items, f"ov-{ident}", primary_first=lead and not first)
        if proof:
            _proof_action(act, slug0, e0, f"ov-{ident}", proof)
        return True


def _missing_facts_form(slug: str, e: dict, key: str, lead: bool) -> None:
    """ONE card for the top facts still missing before Write (the user 2026-12-04): each as a
    question with its own answer field. Saving writes the answers as brief facts under the
    default role (System), leaves the rest as gaps and starts the build again."""
    from app import missing_facts
    fields = missing_facts.fields_of(e)
    st.html(f"<p class='wb-small'>{ui.tag_html('needs', 'Needs you')} "
            "<b>The agents couldn't find these facts.</b> Answer what you know; it is saved in "
            "your words as a brief fact. Saving with a field left empty builds the page without "
            "that fact (it says nothing about it).</p>")
    with st.form(key=f"mf-{key}", border=False):
        answers = {}
        for f in fields:
            if f.get("authority") == "external":
                st.markdown(f"**{f['question']}**  \n:gray[An outside-world fact: only an "
                            "official source can prove it, so it can't be typed in here. The "
                            "agents keep looking; until they find it the page says nothing "
                            "about it.]")
            else:
                answers[f["key"]] = st.text_input(f["question"], key=f"mf-{key}-{f['key']}",
                                                  max_chars=missing_facts.MAX_LEN,
                                                  help=f"{f['label']} · saved under "
                                                       f"{missing_facts.role_for(ROOT, slug)}")
        go = st.form_submit_button("Save and build", type="primary" if lead else "secondary")
    if not go:
        return
    try:
        missing_facts.apply(ROOT, slug, e, answers, who="user")       # the user's click
    except (ValueError, OSError) as err:
        st.error(f"Nothing saved: {err}")
        return
    start_run(f"create-{slug}", [PY, "-m", "pipeline.run", "create", "--programme", slug])
    st.rerun()


def _button_ways(e: dict, proof, research_first: bool = False) -> list[str]:
    """'Ways out' = exactly the buttons _decision_buttons (and the proof popover) draw."""
    return ([f"{advice.RESEARCH_LABEL}: Rebuild runs the research for it online"]
            if research_first else []) + ([f"{label}: {tip}" for choice, label, tip in pages_index.choices_for(e)
             if choice != "comment"]
            + (["Add the proof: give the address of the official page that states it"] if proof else [])
            + ["Add a note: logged with your decision, or on its own"])


def _proof_hosts(e: dict) -> list[str]:
    if e.get("exception_kind") != "top_fact_gap":
        return []
    return exception_view.gap_context(
        e, SOURCES, _cfg("config/build.yaml").get("sections") or [],
        _cfg("config/fact_fields.yaml").get("fields") or [], _cfg("config/sources.yaml"),
        _cfg("config/source_rules.yaml").get("rules") or [],
        blocks_release=bool(e.get("_also_closes")))["proof_hosts"]


def _cfg(rel: str) -> dict:
    """A config file, parsed once per change of the file (cards read it on every rerun)."""
    path = ROOT / rel
    try:
        return _cfg_cached(str(path), path.stat().st_mtime_ns)
    except OSError:
        return {}


@functools.lru_cache(maxsize=32)
def _cfg_cached(path: str, _mtime: int) -> dict:
    return _load_yaml(path)


def _card_context(where, slug: str, e: dict, programme: str,
                  ways: list[str] | None = None) -> None:
    """(a) page and section, (b) what the agents tried, (c) why it didn't work, (d) ways out."""
    where.html(exception_view.card_html(exception_view.card_context(
        e, programme, _cfg("config/build.yaml").get("sections") or [],
        _cfg("config/fact_fields.yaml").get("fields") or [], SOURCES,
        _cfg("config/sources.yaml"), _cfg("config/source_rules.yaml").get("rules") or [], ways,
        _research(slug)), title=e.get("reason")))


def _untried_gap(slug: str, e: dict) -> bool:
    """A missing top fact research hasn't looked for yet: the agents research first (the user
    2026-12-03: "find it out online"); closing it as a gap is not the recommendation."""
    if e.get("exception_kind") != "top_fact_gap":
        return False
    field = (e.get("evidence") or {}).get("field") or str(e.get("subject", "")).removeprefix("field:")
    return advice.untried(field, _research(slug))


def _research_way(where, slug: str, e: dict, key: str, kind: str) -> bool:
    """The card's first button for an untried gap: Rebuild (the create path researches it)."""
    if not _untried_gap(slug, e):
        return False
    pid = f"{slug}__overview"
    if where.button(advice.RESEARCH_LABEL, key=f"{key}-research", type=kind, help=REBUILD_HELP):
        start_run(f"rebuild-{pid}", _rebuild_argv(pid))
    return True


def _proof_action(where, slug: str, e: dict, key: str, hosts: list[str]) -> None:
    """The 'Add the proof' way out of a missing top fact, right on the card (only when an
    official site is listed: otherwise the card doesn't offer it)."""
    with where.popover("Add the proof", help="Give the address of the official page that states it."):
        _proof_form(f"{key}-proof", slug, e, "", hosts, "Save proof and run again")


def _decision_buttons(where, items: list[tuple[str, dict]], key: str,
                      primary_first: bool = False) -> None:
    """Plain buttons (the user 2026-12-02: not every decision needs a comment); an optional
    note in a small popover. No label is ever cut."""
    note_key = f"{key}-note"
    try:
        bar = where.container(horizontal=True)
    except TypeError:
        bar = where.container()
    for i, (choice, label, tip) in enumerate(pages_index.choices_for(items[0][1])):
        kind = "primary" if primary_first and i == 0 else "secondary"
        if choice != "comment" and bar.button(label, key=f"{key}-{choice}", help=tip, type=kind):
            _decide(items, choice, st.session_state.get(note_key, ""))
    if st.session_state.get("note_error"):
        st.error(st.session_state.pop("note_error"))
    with bar.popover("Add a note", help="Optional: logged with your decision, or on its own."):
        st.text_input("Note", key=note_key, label_visibility="collapsed",
                      placeholder="Why, or anything the agents should know")
        st.button("Save note only", key=f"{key}-comment", on_click=_save_note,
                  args=(items, note_key), help="Logs the note; the item stays open.")


def _save_note(items: list[tuple[str, dict]], note_key: str) -> None:
    """Callback: log the note, then empty the box, so the same note isn't sent again with
    the next decision on this item (review 2026-12-02)."""
    note = st.session_state.get(note_key, "")
    try:
        for slug, e in items:
            for kw in pages_index.resolve_kwargs(e, "comment", note):
                decisionlog.append_decision(DECISIONS, slug, **kw)
    except ValueError as err:
        st.session_state["note_error"] = f"Not saved: {err}."
        return
    st.session_state[note_key] = ""


def _decide(items: list[tuple[str, dict]], choice: str, reason: str) -> None:
    try:
        lines = [(slug, kw) for slug, e in items
                 for kw in pages_index.resolve_kwargs(e, choice, reason)]
    except ValueError as err:
        st.error(f"Not saved: {err}.")
        return
    for slug, kw in lines:
        decisionlog.append_decision(DECISIONS, slug, **kw)
    st.rerun()


# ---------- screen 2: page workspace ----------

def workspace_screen() -> None:
    """The page view (reset 2026-12-02): programmes on the left, the selected programme's one
    overview page on the right; an empty programme shows 'No page yet · Create page'."""
    progs = {p["slug"]: p for p in programmes()}
    if not progs:
        st.info("No programme yet. Add one in the chat on the Overview.")
        return
    rows = {r["programme"]: r for r in pages_index.programme_rows(list(progs.values()), ROOT)}
    slug = st.session_state.get("page") if st.session_state.get("page") in progs else None
    left, right = st.columns([1, 4], gap="medium")
    with left:
        st.html("<p class='wb-eyebrow'>Programmes</p>")
        st.html("<nav class='wb-tree'>" + "".join(
            f"<a class='wb-tprog{' wb-tnode-on' if s == slug else ''}' "
            f"href='?screen=workspace&amp;page={escape(quote(s, safe=''))}' target='_self'>"
            f"<span>{escape(p.get('name') or s)}</span>"
            f"<span>{ui.page_tag_html(rows[s]['status'], len(rows[s]['open_items']), bool(rows[s].get('log_broken')))}</span></a>" for s, p in progs.items()) + "</nav>")
    with right:
        if not slug:
            st.subheader("Pick a programme")
            st.caption("Each programme has one overview page. Pick one on the left.")
            return
        page_detail(progs[slug], rows[slug])
    if slug and rows[slug]["built"]:          # full content width; R3: preview, then detail
        st.subheader("The page")
        page_and_versions(progs[slug], rows[slug])
        why_this_page(slug)
        with st.expander("Inputs"):                                      # decision 5
            page_data_panel(progs[slug], nested=True)


def _pick(view: str) -> None:
    """A cell was clicked (runs before the fragment reruns): keep the choice in session_state
    and in the URL, with no browser reload. view = "interest.stage"."""
    st.session_state["pz_view"] = view
    st.query_params["view"] = view


def _map_grid(m: dict) -> None:
    """The journey map as a grid of columns: the row header as text, one button per view."""
    widths = [2] + [3] * len(m["stages"])
    for col, head in zip(st.columns(widths), [None] + m["stages"]):
        col.html("<b>How the visitor arrives → interest</b>" if head is None
                 else f"<div class='wb-jstage'>{variants_view.stage_head_html(head)}</div>")  # html-safe: escaped in stage_head_html
    for r in m["rows"]:
        cols = st.columns(widths if r["skipped"] is None else [2, 3 * len(m["stages"])],
                          vertical_alignment="center")
        cols[0].html(f"<div class='wb-jentry'>{variants_view.entry_html(r)}</div>")  # html-safe: escaped in entry_html
        if r["skipped"] is not None:
            cols[1].html(f"<div class='wb-jskip'>{variants_view.skipped_html(r)}</div>")  # html-safe: escaped in skipped_html
            continue
        by = {c["stage"]: c for c in r["cells"]}
        for col, stg in zip(cols[1:], m["stages"]):
            c = by.get(stg["key"])
            if c is None:
                col.html("<div class='wb-jskip'>no view</div>")
                continue
            col.button(variants_view.cell_label(c),    # the selected one: key "pzcsel-", outlined by CSS (R1: one primary)
                       key=f"{'pzcsel' if c['selected'] else 'pzc'}-{c['interest']}-{c['stage']}",
                       on_click=_pick, kwargs={"view": variants_view.view_value(c)})


@st.fragment
def page_and_versions(prog: dict, row: dict) -> None:
    """The one preview, then (for a page whose page.json has `variants`) the journey map with
    one cell per view. The preview shows the selected version (default x exploring = today's
    page). Any other page, or an unreadable page.json, gets the plain preview and no map; an
    unreadable spec or a view that cannot be built draws a not-run card under the plain preview.
    A fragment: picking a cell or an arm changes only this block (no browser reload); the choice
    lives in session_state and in the URL (?view=, ?arm=), so a shared link opens the same version."""
    from pipeline.build.request import load_page_types
    from pipeline.build.safe_path import segment
    from pipeline.personalise.live import live_segments
    from pipeline.personalise.spec import load_spec
    slug = prog["slug"]
    try:
        folder = PAGES / segment(slug)
        page = json.loads((folder / "page.json").read_text(encoding="utf-8"))
        report = json.loads((folder / "report.json").read_text(encoding="utf-8")) \
            if (folder / "report.json").is_file() else {}
        import hashlib
        page_sha = hashlib.sha256((folder / "default.html").read_bytes()).hexdigest() \
            if (folder / "default.html").is_file() else None
        try:
            recheck = json.loads((folder / "recheck.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            recheck = None                      # no recheck, or an unreadable one: the report alone
    except (OSError, ValueError):
        return page_preview(prog, row)
    if not (isinstance(page, dict) and page.get("variants")):
        return page_preview(prog, row)

    def card(what: str, e: Exception) -> None:
        st.html(f"<p class='wb-notrun'>not run: {escape(what)} "  # html-safe: type name and message escaped
                f"({escape(type(e).__name__)}: {escape(str(e))}).</p>")

    def fail(what: str, e: Exception) -> None:   # the plain preview, then the card
        page_preview(prog, row)
        st.subheader("Personalisation")
        card(what, e)
    try:
        spec = load_spec(ROOT / "config" / "personalisation.yaml")
        if not isinstance(spec, dict):
            raise ValueError("the spec is not a mapping")
    except Exception as e:                      # noqa: BLE001 - YAML, OS or shape errors: a card, never a crash
        return fail("the variation spec could not be read", e)
    try:
        pt = load_page_types(ROOT)
        interest, stage = variants_view.pick_view(page, st.session_state.get("pz_view"))
        from pipeline.serve.server import _keyword_map
        kwmap = _keyword_map(ROOT, slug)
        m = variants_view.journey_map(page, spec, variants_view.results_from_report(report, recheck, page_sha), slug=slug,
                                      selected=(interest, stage), page_types=pt,
                                      keyword_map=kwmap if isinstance(kwmap, list) else None)
        cond = variants_view.view_conditions(spec, interest, stage, page=page, page_types=pt)
        preview = variants_view.highlighted_preview_html(page, interest, stage, spec)
    except Exception as e:                      # noqa: BLE001 - a broken page shows a card, never a crash
        return fail("the personalisation view could not be built", e)
    # the map above the preview it steers, so picking and looking need no scrolling (2026-12-07)
    st.caption("Personalisation: pick a version to preview it. Hover a name to see how a "
               "visitor arrives there.")
    if variants_view.notes_html(m):
        st.html(variants_view.notes_html(m))
    with st.container(key="wb-pzgrid"):
        _map_grid(m)
    with st.expander(f"Conditions and rules · {interest} × {stage}"):
        st.html(variants_view.conditions_html(cond))
        st.html(f"<div class='wb-jentry'>{variants_view.explainer_html(m)}</div>")  # html-safe: escaped in explainer_html
    page_preview(prog, row, version=(preview, f"{interest} × {stage}"))
    if any(variants_view.changes_vs_default(page, interest, stage).values()):
        st.caption("The light-yellow parts in the preview are what this version changes against the default view.")


def page_detail(prog: dict, row: dict) -> None:
    slug = prog["slug"]
    st.html(f"<p class='wb-eyebrow'>{escape(prog.get('name') or slug)} › Overview page</p>")
    st.title(f"{prog.get('name') or slug} ({prog.get('degree', '')})")      # R7: IU-style H1
    if not row["built"]:
        st.caption("No page yet. Create page fetches the sources, extracts the facts, does "
                   "the keywords, writes the page and runs every check. It stops only for "
                   "what needs you.")
        log, _broken = decisionlog.load_decisions_safe(DECISIONS, slug)
        open_exc = decisionlog.open_exceptions(log or [])
        # R1: an open spend approval or a ready version leads; else Create page
        leads = any(e.get("exception_kind") == "spend_approval"
                    or refresh_view.refreshed_versions([e]) for e in open_exc)
        create_page_button(slug, primary=not leads)
        exception_inbox(prog, open_exc)
        with st.expander("Inputs"):                                      # decision 5
            page_data_panel(prog, nested=True)
        return
    # the user 2026-12-04: "move those buttons to the top of the page": filled at the end of
    # this function (which button leads depends on what waits), shown right under the title
    top = st.container(key="wb-pd-actions")
    rep = page_picker._report(row["path"].parent)
    from pipeline.checks.lighthouse import load_result
    lh = load_result(row["path"].parent)
    recheck, sha = None, None
    import hashlib
    try:
        sha = hashlib.sha256(row["path"].read_bytes()).hexdigest()
        recheck = json.loads((row["path"].parent / "recheck.json").read_text("utf-8"))
    except (OSError, ValueError):
        recheck = None
    try:
        has_variants = "variants" in json.loads((row["path"].parent / "page.json").read_text("utf-8"))
    except (OSError, ValueError, TypeError):
        has_variants = False
    from pipeline.lighthouse import load_lighthouse_config
    checks = page_checks.check_rows(rep, lh, load_lighthouse_config(), recheck, sha,
                                    has_variants=has_variants)
    try:                                   # sentence ids in findings -> the sentences themselves
        from pipeline.build.gates import _sentences
        pj = json.loads((row["path"].parent / "page.json").read_text("utf-8"))
        sents = {x["id"]: x.get("text", "") for x in _sentences(pj)
                 if isinstance(x, dict) and x.get("id")}
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        sents = {}
    open_items = (rep or {}).get("open_checks") if isinstance(rep, dict) else None
    from pipeline.lighthouse import lighthouse_enabled, without_switched_off
    if not lighthouse_enabled() and isinstance(open_items, list):   # switched off: nothing to act on
        open_items = [i for i in open_items if not (isinstance(i, dict)
                                                    and i.get("name") in page_checks.SWITCHED_OFF)]
    # the page's one issue list (pipeline/build/issues.py): only a real issue is an open item here;
    # a check that doesn't apply (not run, not required) stays a quiet row (2026-12-07 B2)
    eff = issues_view.effective_for(slug, ROOT, rep, page_id=row["page_id"]) or {"issues": []}
    check_issue = {i["name"]: i for i in eff["issues"] if i["kind"] == "check"}
    if isinstance(open_items, list):
        open_items = [i for i in open_items if isinstance(i, dict) and i.get("name") in check_issue]
    checks = page_checks.merge_open(checks, open_items)
    try:
        bcfg = load_yaml("config/build.yaml")
    except (OSError, yaml.YAMLError):
        bcfg = {}                            # no config: code names, built-in groups
    bcfg = without_switched_off(bcfg)
    gmap = page_checks.group_map(bcfg)
    checks = page_checks.collapse(checks, bcfg)          # one row per catalogue row
    groups = page_checks.grouped(checks, gmap, page_checks.group_order(bcfg))
    from pipeline.build import issues
    # every open check issue is shown ONCE, as its check row with its own Resolve and Accept
    # (_failed_check); the row of a catalogue group also carries its further open members
    def _members(c):
        return [c["name"]] + [m["name"] for m in c.get("more_open") or []]
    needs = [c for g in groups for c in g["rows"]
             if any((check_issue.get(n) or {}).get("state") == "open" for n in _members(c))]
    row_names = {n for g in groups for c in g["rows"] for n in _members(c)}
    done = {n for n, i in check_issue.items() if i["state"] == "accepted"}   # accepted: not open
    built = rep.get("built_at") if isinstance(rep, dict) else None
    # one header sentence; the rest under "Read more about this page" (design doc §2)
    st.html(page_checks.page_sentence(row["status"], _open_count(row, rep, checks, row["page_id"]), len(needs),
                                      row.get("score"), _target_score(),
                                      exception_view.when(built) if built else None,
                                      blockers=page_checks.blocking_labels(rep, bcfg)))
    more = []
    head = page_checks.heading_line(rep)
    if head:
        more.append(("Page heading", head))
    if built:
        more.append(("Built", f"{exception_view.when(built)} by the agents"))
    if isinstance(recheck, dict):
        more.append(("Re-check", f"made {exception_view.when(recheck.get('checked_at'))}"
                     if recheck.get("page_sha256") == sha else
                     "an older re-check exists, made before this version of the page: not used"))
    if more:
        st.html("<details class='wb-more'><summary>Read more about this page</summary>"
                "<dl class='wb-check'>" + "".join(f"<dt>{escape(a)}</dt><dd>{escape(str(b))}</dd>"
                                                  for a, b in more) + "</dl></details>")
    pid = row["page_id"]
    rep = rep if isinstance(rep, dict) else {}
    what_the_agents_did(slug, rep, bcfg)
    try:
        mtime = datetime.fromtimestamp(row["path"].parent.joinpath("report.json").stat().st_mtime,
                                       timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except OSError:
        mtime = None
    if issues.settle(DECISIONS, slug, eff, report_path=f"data/pages/{slug}/report.json",
                     report_mtime=mtime):
        st.rerun()                  # every issue resolved or accepted: released, no rebuild
    by_issue = {i["id"]: i for i in eff["issues"]}
    if eff["issues"]:
        st.html(issues_view.header_html(eff))
    _issue_actions(slug, pid, rep, bcfg, eff, row, row_names)
    # the loop's one stop card replaces this run's scattered run cards (the user, 2026-12-03)
    stop_ctx = loop_view.stop_card_context(rep, prog.get("name") or slug, bcfg)
    try:
        prog_file = json.loads((row["path"].parent / "progress.json").read_text("utf-8"))
    except (OSError, ValueError):
        prog_file = None
    alive = _build_alive(slug)
    if loop_view.build_state(prog_file, alive) == "stopped":
        st.html(f"<p class='wb-small'>{ui.tag_html('needs', 'Stopped')} "
                f"{escape(loop_view.STOPPED_LINE)}</p>")
    died = None if alive else loop_view.error_line(prog_file)   # a new build is on its way
    if died:              # a build that died with an error: where, why, and one way out
        with st.container(key="wb-exc-pd-build-error"):
            text, act = st.columns([3, 2], vertical_alignment="center")
            text.html(f"<p class='wb-small'>{ui.tag_html('needs', 'Build failed')} "
                      f"{escape(died)}.</p>")
            if act.button("Build again", key="pd-build-again",
                          help="Starts the build again from the start; the page on screen "
                               "stays until the new one is ready."):
                start_run(f"rebuild-{row['page_id']}", _rebuild_argv(row["page_id"]))
    stale = loop_view.stale_line(rep, prog_file, exception_view.when)
    if stale:            # the old stop card isn't this run's: say so instead (the user 2026-12-03)
        st.html(f"<p class='wb-small'>{ui.tag_html('needs', 'Last rebuild stopped')} {escape(stale)}</p>")
        stop_ctx = None
    stop = _stop_target(rep, checks, row, pid) if stop_ctx else None   # (button, c, enabled)
    stop_leads = bool(stop and stop[2])
    from app.missing_facts import covered_fields, folded
    covered = covered_fields(row["open_items"])        # single gap cards folded into the one card
    items = [e for e in row["open_items"]
             if not loop_view.superseded(e, rep, stop_enabled=stop_leads) and not folded(e, covered)
             and not _in_issue_list(e, eff)]
    # R1: one primary per screen. The stop card's (enabled) action or something that waits
    # leads; else the first check that needs the user; else Rebuild this page.
    first_need = (None if items or stop_leads else
                  next((c["name"] for c in needs if _leads(c, row, pid, gmap)), None))
    # one issue, one card (Control 2026-12-03): a stop card whose action is a top-fact gap
    # speaks through the gap card (its ways out), which carries the stop line
    gap_stop = bool(stop_ctx and stop and stop[0] in ("upload_source", "accept_gap")
                    and any(e.get("exception_kind") == "top_fact_gap" for e in items))
    if gap_stop:
        stop_ctx, stop_leads = None, False
        gate = [i for x in (rep.get("rounds") or [{}])[-1:] for g in x.get("gates") or []
                if isinstance(g, dict) and g.get("name") == stop[1]["name"] for i in g.get("issues") or []]
        named = advice._fields_of({"issues": gate, "why": (rep["stop_card"].get("action") or {}).get("why")})

        def _field(e):
            return (e.get("evidence") or {}).get("field") or str(e.get("subject", "")).removeprefix("field:")
        # the gap the stop card names leads (first card, the screen's primary, never in "Show more")
        items.sort(key=lambda e: (e.get("exception_kind") != "top_fact_gap",
                                  _field(e) not in named))
        st.html(f"<p class='wb-small'>{ui.tag_html('needs', 'Not released')} "
                f"{escape(loop_view.stop_sentence(rep).rstrip('.'))}. "
                "The missing fact below holds it back.</p>")
    if stop_ctx:
        _stop_card(stop_ctx, rep, row, pid, stop)
    def _item(i, e):
        if e.get("exception_kind") == "missing_facts":
            with st.container(key=f"wb-exc-pd-{e['id']}"):
                _missing_facts_form(slug, e, f"pd-{e['id']}", i == 0 and not stop_leads)
            return
        with st.container(key=f"wb-exc-pd-{e['id']}"):
            text, act = st.columns([3, 2], vertical_alignment="center")
            text.html(f"<p class='wb-small'>{ui.tag_html('needs', 'Needs you')} "
                      f"{escape(e.get('reason', ''))}</p>")
            proof = _proof_hosts(e)
            first = _untried_gap(slug, e)
            _card_context(text, slug, e, prog.get("name") or slug, _button_ways(e, proof, first))
            lead = i == 0 and not stop_leads
            if first:
                _research_way(act, slug, e, f"pd-{e['id']}", "primary" if lead else "secondary")
            _decision_buttons(act, [(slug, e)], f"pd-{e['id']}", primary_first=lead and not first)
            if proof:
                _proof_action(act, slug, e, f"pd-{e['id']}", proof)
    shown = overview.CARDS_SHOWN - bool(stop_ctx)                  # R2
    for i, e in enumerate(items[:shown]):
        _item(i, e)
    if len(items) > shown:
        with st.expander(f"Show {len(items) - shown} more"):
            for i, e in enumerate(items[shown:], shown):
                _item(i, e)
    st.subheader("Checks on this page")
    st.html(page_checks.summary_html(checks))
    st.html(page_checks.overview_html(groups))          # every check and its state, visible
    ordered = [c for g in groups for c in g["rows"]]
    for c in needs:                                   # NEEDS YOU: only the user's decisions
        _failed_check(c, row, pid, gmap, "primary" if c["name"] == first_need else "secondary", sents,
                      (rep, bcfg, eff, by_issue))
    agents = [c for c in ordered if c["status"] in ("fail", "not_run", "note") and c not in needs
              and not any(n in done for n in _members(c))]
    if agents:                                        # the user 2026-12-03: not the user's work
        with st.expander(f"The agents handle these · {len(agents)}"):
            st.caption("Not your work: Rebuild runs the reviser and the checks again on these.")
            st.html(page_checks.rows_html(agents, sents))
    passed = [c for c in ordered if c["status"] == "pass"]
    if passed:
        with st.expander(f"Passed · {len(passed)}"):
            st.html(page_checks.rows_html(passed, sents))
    how_the_agents_work(prog_file)
    with top:
        _page_actions(prog, row, pid, slug, not items and not stop_leads and first_need is None)


def _lighthouse_on() -> bool:
    from pipeline.lighthouse import lighthouse_enabled
    return lighthouse_enabled()


def _page_actions(prog: dict, row: dict, pid: str, slug: str, nothing_waits: bool) -> None:
    """The page's buttons, then the Improve chat and the live run log, under the title."""
    try:
        bar = st.container(horizontal=True)
    except TypeError:
        bar = st.container()
    if bar.button("Rebuild this page", key="pd-rebuild",
                  type="primary" if nothing_waits else "secondary",
                  help=REBUILD_HELP):
        start_run(f"rebuild-{pid}", _rebuild_argv(pid))
    if bar.button("Re-run checks on this page", key="pd-recheck",
                  help="Runs every check again on the page as it is"
                       + (", Lighthouse included (about 40 s)" if _lighthouse_on() else "")
                       + ". No new text, no model call."):
        start_run(f"recheck-{pid}", [PY, "-m", "pipeline.run", "recheck", "--page", pid])
    port = _serve_port()
    if leads_view.server_up(port):              # the user 2026-12-04: "Yes, add both"
        bar.link_button("Open the page locally (test form)", leads_view.page_url(port, slug),
                        help="The built page on the local test server, with the mock lead form. "
                             "Nothing leaves this computer; test entries only.")
    open_key = f"_fb_open_{slug}"
    if bar.button("Improve with the agent", key="pd-improve",
                  help="Opens a small chat here: tell the agent what's wrong with this page. It "
                       "says what it will do, then rebuilds the page; every check runs again."):
        st.session_state[open_key] = not st.session_state.get(open_key)
    if st.session_state.get(open_key):
        _feedback_chat(prog, pid)
    for kind in (f"create-{slug}", f"rebuild-{pid}", f"recheck-{pid}"):
        # a run started from another screen or browser tab still shows (the user 2026-12-03)
        if (st.session_state.get(f"_watch_{kind}") or st.session_state.get(f"_done_{kind}")
                or data.run_status(RUNS, kind)["running"]):
            run_panel(kind)


def _feedback_chat(prog: dict, pid: str) -> None:
    """Improve with the agent: the user says what's wrong; the agent says what it will do, one
    line each; one confirm button rebuilds the page through the normal create path."""
    from app import page_feedback
    from pipeline.llm import claude_code_runner
    slug = prog["slug"]
    key = f"_fb_chat_{slug}"
    chat = st.session_state.get(key)
    if chat is None:
        bcfg = load_yaml("config/build.yaml")
        fields = {f["key"]: f.get("label") or f["key"]
                  for f in load_yaml("config/fact_fields.yaml").get("fields") or []}
        chat = st.session_state[key] = page_feedback.FeedbackChat(
            ROOT, slug, prog.get("name") or slug, claude_code_runner,
            load_yaml("config/models.yaml")["agents"]["request_agent"],
            sections=[{"key": s["key"], "heading": s.get("heading")}
                      for s in bcfg.get("sections") or []], fields=fields)
    with st.container(key="wb-pd-feedback", border=True):
        st.caption("Tell the agent what's wrong with this page, in your own words. It asks back "
                   "once if it's unclear, says what it will do, and never adds facts: a fact "
                   "you ask for is looked up on the sources or asked from you.")
        from pipeline.build.feedback import retire, wishes
        active = wishes(ROOT, slug)
        if active:            # the user 2026-12-04: "Yes, list with Remove"
            st.html("<p class='wb-eyebrow'>Wishes the writer gets on every rebuild</p>")
            for w in active:
                line, rm = st.columns([5, 1], vertical_alignment="center")
                line.html(f"<p class='wb-small'>“{escape(w['text'])}”"
                          + (f" · {escape(w['section'])}" if w["section"] else "") + "</p>")
                if rm.button("Remove", key=f"pd-fb-rm-{w['id']}",
                             help="The writer no longer gets this wish from the next rebuild "
                                  "on. It stays in the page's history."):
                    try:
                        retire(ROOT, slug, w["id"])
                    except ValueError as err:
                        st.error(f"Not removed: {err}.")
                    else:
                        st.rerun()
        for who, text in chat.history:
            st.chat_message("user" if who == "user" else "assistant").write(text)
        if chat.needs_scope():
            row_ = st.container(horizontal=True)
            if row_.button("Only this page", key="pd-fb-page"):
                chat.set_scope("page")
                st.rerun()
            if row_.button("Every page", key="pd-fb-every",
                           help="Saved as a rule proposal for the style guide or blueprint, "
                                "for review. Never applied without approval."):
                chat.set_scope("every")
                st.rerun()
        elif chat.ready() and st.button("Improve the page", type="primary", key="pd-fb-go",
                                        help="Saves the wishes for the writer (never a fact) "
                                             "and rebuilds this page; every check runs again."):
            out = page_feedback.apply(ROOT, slug, chat.items, chat.scope,
                                      role=briefs.default_role(ROOT))
            line = page_feedback.summary(out)
            if out["wishes"] or out["facts"]:
                if data.run_status(RUNS, f"rebuild-{pid}")["running"]:
                    line += (" A rebuild is already running; your wishes are used at the "
                             "next Rebuild.")
                elif start_run(f"rebuild-{pid}", _rebuild_argv(pid)):
                    line += " The page is being rebuilt; its log is below."
                else:
                    line += " The rebuild didn't start; use “Rebuild this page”."
            chat.done(line)
            st.rerun()
        text = st.chat_input("e.g. “The cost part reads stiff” or “Put the FAQ higher up”",
                             key="pd-fb-input")
        if text:
            with st.spinner("The agent is reading…"):
                chat.say(text)
            st.rerun()


REBUILD_HELP = ("Runs the whole create path for this page: sources reused, facts re-read, gaps "
                "researched, keyword plan re-made from cached volumes; no spend. Model calls use "
                "the Claude Code login.")


def _serve_port() -> int:
    """config/settings.yaml leads.port: the local page server (python -m pipeline.run serve)."""
    return int((load_yaml("config/settings.yaml").get("leads") or {}).get("port", 8520))


def _rebuild_argv(pid: str) -> list[str]:
    """Rebuild = the create path for one page (Control 2026-12-03; Build pages 9b163d7)."""
    return [PY, "-m", "pipeline.run", "create", "--page", pid]


def _open_count(row: dict, rep, checks: list[dict], pid: str) -> int:
    """Open decisions the user sees (superseded run cards don't count)."""
    rep = rep if isinstance(rep, dict) else {}
    ok = bool(rep.get("stop_card")) and _stop_target(rep, checks, row, pid)[2]
    return len([e for e in row["open_items"] if not loop_view.superseded(e, rep, stop_enabled=ok)])


def what_the_agents_did(slug: str, rep: dict, bcfg: dict) -> None:
    """After a run: why it stopped (visible), then per round what failed / got fixed / newly
    failed / was rejected, the research per missing fact, the fresh check and readability."""
    if not rep.get("rounds"):
        return
    lines = loop_view.round_lines(rep, bcfg)
    try:
        res = json.loads((ROOT / "data" / "requests" / f"{slug}__facts.result.json").read_text("utf-8"))
    except (OSError, ValueError):
        res = None
    labels = {f["key"]: f.get("label", f["key"]) for f in _cfg("config/fact_fields.yaml").get("fields") or []}
    research = loop_view.research_lines(res, labels)
    kept = loop_view.kept_round(rep)              # None: never another round's numbers
    target = (_cfg("config/text_rules.yaml").get("readability") or {}).get("target_min")
    try:      # the image fit (E6): pictures skipped, read only
        sel = json.loads((images_dir(ROOT) / slug / "selection_log.json").read_text("utf-8"))
    except (OSError, ValueError):
        sel = None
    extra = loop_view.agents_did_extra_html(rep.get("prompt_gate"), sel)
    with st.expander(f"What the agents did · {loop_view.stop_sentence(rep)}"):
        st.html("<ul class='wb-findings'>" + "".join(f"<li>{escape(x)}</li>" for x in lines)
                + "</ul>"
                + ("<p class='wb-small'><b>" + escape(loop_view.research_title(
                    res, exception_view.when(res.get("at")) if isinstance(res, dict) and res.get("at") else None))
                   + "</b></p><ul class='wb-findings'>"
                   + "".join(f"<li>{escape(x)}</li>" for x in research) + "</ul>" if research else "")
                + f"<p class='wb-small'>{escape(loop_view.fresh_line(rep))}</p>"
                + f"<p class='wb-small'>{escape(loop_view.readability_line(kept, target))}</p>"
                + extra)


def how_the_agents_work(progress) -> None:
    """One line: the step a running build is on, and a link to the whole pipeline on the How it
    works screen (the user 2026-12-04: the diagram was too small to read in the page fold)."""
    step = loop_view.running_step(progress)
    st.markdown((f"Running now: {loop_view.loop_parts()[0][step]}." if step else "No build is running.")
                + " [How the agents work: the whole pipeline](?screen=how)")


def _stop_target(rep: dict, checks: list[dict], row: dict, pid: str):
    """(button, the code check the action is for, can it be clicked). The check is
    action.for itself, with its open item from the report, so an accept records check:<for>
    with the item's fingerprint; never the catalogue row's name."""
    act = rep["stop_card"].get("action") if isinstance(rep["stop_card"].get("action"), dict) else {}
    target = act.get("for")
    button = act.get("button") if act.get("button") in page_checks.ACTIONS else "rebuild"
    item = next((i for i in rep.get("open_checks") or []
                 if isinstance(i, dict) and i.get("name") == target), None)
    shown = next((x for x in checks if x["name"] == target), None)
    c = {"name": target or "build", "label": (shown or {}).get("label") or target or "build",
         "status": "fail", "open": item}
    if button == "accept_gap":
        enabled = any(e.get("exception_kind") == "top_fact_gap" for e in row["open_items"])
    elif button in ("accept_keyword_skip", "accept_readability"):
        enabled = bool(target and item) and not _accept_state(c, row["programme"], pid)[1]
    else:
        enabled = True
    return button, c, enabled


def _stop_card(ctx: dict, rep: dict, row: dict, pid: str, stop) -> None:
    """report.stop_card: one card, 4 parts, its one action (the screen's primary when it can
    be clicked; an accept without the check's open item stays disabled)."""
    button, c, enabled = stop
    act = rep["stop_card"].get("action") if isinstance(rep["stop_card"].get("action"), dict) else {}
    fields = _cfg("config/fact_fields.yaml").get("fields") or []
    # the agents' recommendation, plain words, also without an open item in the report
    gate_issues = [i for x in (rep.get("rounds") or [{}])[-1:] for g in x.get("gates") or []
                   if isinstance(g, dict) and g.get("name") == c["name"] for i in g.get("issues") or []]
    # the same check, with the issues that name the missing field: the button's form then
    # lists the sites that may prove THAT field (not every site; the user 2026-12-07)
    c = {**c, "issues": c.get("issues") or gate_issues or [act.get("why") or ""]}
    a = _advice_for({**c, "open": c.get("open") or {"user_action": act}}, row["programme"])
    ctx = {**ctx, "recommendation": a["recommendation"], "missing": a["missing"],
           "why_not": advice.plain(ctx["why_not"], fields),
           "why_lines": advice.why_lines(ctx["why_not"], fields) or ["not recorded"],
           "tried": [advice.plain(t, fields) for t in ctx["tried"]]}
    if a["button"] == button:
        act = {**act, "label": a["label"]}                     # the field's own wording
    elif a["button"] == "accept_gap" and button == "upload_source":
        button, act = "accept_gap", {**act, "label": "Accept as gap"}   # nothing may be uploaded
    elif a["button"] == "rebuild" and button in ("upload_source", "accept_gap"):
        button, act = "rebuild", {**act, "label": a["label"]}  # research hasn't tried it yet
    ctx["ways"] = [act.get("label") or advice.plain(w, fields) for w in (ctx.get("ways") or [])[:1]]
    # new sources: the source evals' result per host, one Overrule each (who = user)
    ctx["approvals"] = source_checks.stop_rows(ctx.get("approvals"), source_checks.rows(ROOT))
    with st.container(key="wb-exc-pd-stop"):
        text, act_col = st.columns([3, 2], vertical_alignment="center")
        text.html(f"<p class='wb-small'>{ui.tag_html('needs', 'Not released')} "
                  f"{escape(loop_view.stop_sentence(rep))}</p>" + exception_view.card_html(ctx))
        with text:
            _overrule_buttons(ctx["approvals"], "pd-sc")
        with act_col:
            if button in ("accept_keyword_skip", "accept_readability") and not c.get("open"):
                st.button(act.get("label") or button, key="stop-card", disabled=True,
                          help="The report doesn't name this check's open item, so an accept "
                               "can't be recorded for it. Rebuild the page.")
                return
            _open_action(button, act.get("label") or "Rebuild this page", c, row, pid,
                         "stop-card", "primary" if enabled else "secondary")


def _overrule_buttons(rows: list[dict], prefix: str) -> None:
    """One small Overrule per evaluated host: the user's call (who = user), logged by
    pipeline.source_evals.overrule; the row's line shows the new state after the rerun."""
    for r in rows:
        o = r.get("overrule")
        if not o:
            continue
        if st.button(f"{o['label']} · {r['host']}", key=f"{prefix}-overrule-{r['host']}",
                     type="tertiary",
                     help="Overrules the source evals for this host. Logged as your decision; "
                          "the next build reads it."):
            try:
                source_checks.overrule(ROOT, r["host"], o["approve"])
            except ValueError as e:
                st.error(str(e))
                return
            st.rerun()


def source_checks_tab() -> None:
    """Rules & knowledge · Source checks: the eval list (editable, validated, logged) and every
    evaluated host with its result and one Overrule."""
    def view(text: str) -> None:
        try:
            evs = (yaml.safe_load(text) or {}).get("evals") or []
        except yaml.YAMLError:
            evs = []
        st.write("A new source is used only when **every** check below passes. Remove a check "
                 "in Edit to switch it off; word lists and patterns are in the editor.")
        st.html("<ul class='wb-findings'>" + "".join(
            f"<li><b>{escape(source_checks._name(e.get('id', '')))}</b>: {escape(str(e.get('description') or ''))}</li>"
            for e in evs if isinstance(e, dict)) + "</ul>")
    text_editor("source_evals", view=view)
    st.subheader("Hosts checked")
    rows = source_checks.rows(ROOT)
    if not rows:
        st.info("No new host has been checked yet: research checks one when it needs a new source.")
        return
    for r in rows:
        st.html(f"<p class='wb-small'>{escape(r['text'])}</p>")
        _overrule_buttons([r], "sc")


def _in_issue_list(e: dict, eff: dict) -> bool:
    """A decision-log card the page's issue list already shows (a failed step, a missing fact)."""
    kind = e.get("exception_kind")
    if kind in ("step_failed", "not_built"):
        return True
    if kind in ("missing_facts", "top_fact_gap"):
        fields = ({f.get("key") for f in (e.get("evidence") or {}).get("fields") or []
                   if isinstance(f, dict)} if kind == "missing_facts" else
                  {(e.get("evidence") or {}).get("field") or str(e.get("subject", "")).removeprefix("field:")})
        return bool(fields & {i["name"] for i in eff.get("issues") or [] if i["kind"] == "fact"})
    return False


def _accept_box(slug: str, pid: str, i: dict, rep: dict, bcfg: dict, eff: dict, key: str) -> None:
    """Accept one issue with the reason the user types (logged as a decision). A fact error has
    no such box: Resolve only (pipeline/build/accepted.py FACT_ERRORS)."""
    from pipeline.build import issues
    if not i.get("acceptable"):
        st.caption("A wrong or unproven fact, or a Write that made no page, can't be accepted: "
                   "fix it with the button above.")
        return
    with st.popover("Accept with a reason", key=f"{key}-accept-pop",
                    help="Leaves the issue as it is and logs your reason. It holds only while "
                         "the facts, keywords and page text stay the same."):
        reason = st.text_input("Your reason", key=f"{key}-accept-why", max_chars=300,
                               placeholder="Why this is fine (logged)")
        if st.button("Accept", key=f"{key}-accept-go", disabled=not reason.strip()):
            try:
                if i["kind"] == "check":
                    issues.accept_check(DECISIONS, slug, rep, i["name"], reason, page_id=pid,
                                        build_cfg=bcfg, inputs_fp=eff.get("inputs_fp"))
                elif i["kind"] == "step":
                    issues.accept_step(DECISIONS, slug, i["name"], reason)
                else:
                    issues.accept_fact(DECISIONS, slug, i["name"], reason)
            except ValueError as err:
                st.error(f"Not accepted: {err}")
                return
            st.rerun()          # the page header recomputes; all settled = released, no rebuild


def _issue_actions(slug: str, pid: str, rep: dict, bcfg: dict, eff: dict, page_row: dict,
                   row_names: set) -> None:
    """The open facts and steps of the page's issue list (and a score issue that has no check
    row), each once, with its Resolve and its Accept. An open check is its row below
    (_failed_check). A missing fact is answered in the missing-facts form (one per card), else
    researched again or proven with an upload."""
    row = {"programme": slug, "open_items": page_row["open_items"]}
    labels = {f["key"]: f.get("label") or f["key"] for f in _cfg("config/fact_fields.yaml").get("fields") or []}
    forms = set()
    for i in eff.get("issues") or []:
        if i["state"] != "open" or (i["kind"] == "check" and i["name"] in row_names):
            continue
        card = i.get("card") or {}
        key = f"is-{card.get('id') or i['id']}-{i['name']}"
        with st.container(key=f"wb-issue-{i['id']}"):
            text, act = st.columns([3, 2], vertical_alignment="center")
            name = labels.get(i["name"], page_checks.NAMES.get(i["name"], i["name"])) \
                if i["kind"] != "step" else i["name"].capitalize()
            text.html(f"<p class='wb-small'>{ui.tag_html('needs', 'Needs you')} "
                      f"<b>{escape(issues_view.KIND_WORD.get(i['kind'], ''))} · {escape(str(name))}</b>: "
                      f"{escape(str(i['reason']))}</p>")
            with act:
                if i["kind"] == "step":
                    _open_action("rebuild", i["action"].get("label") or "Try again",
                                 {"name": i["name"]}, row, pid, key, "secondary")
                elif i["kind"] == "check":      # e.g. the score target: no check row of its own
                    _open_action("rebuild", i["action"].get("label") or "Rebuild the page",
                                 {"name": i["name"]}, row, pid, key, "secondary")
                else:
                    ask = card.get("exception_kind") == "missing_facts" and any(
                        f.get("key") == i["name"] and f.get("authority") != "external"
                        for f in (card.get("evidence") or {}).get("fields") or [])
                    if ask:
                        st.caption("Resolve: answer it in the form below.")
                    else:
                        _open_action("rebuild", "Research again", {"name": i["name"]}, row, pid,
                                     key, "secondary")
                        _open_action("upload_source", "Add the page that shows it",
                                     {"name": i["name"], "issues": [f"top fact is a gap: {i['name']}"]},
                                     row, pid, f"{key}-up", "secondary")
                _accept_box(slug, pid, i, rep, bcfg, eff, key)
        if i["kind"] == "fact" and card.get("exception_kind") == "missing_facts" \
                and card["id"] not in forms and any(
                    f.get("authority") != "external" for f in (card.get("evidence") or {}).get("fields") or []):
            forms.add(card["id"])
            with st.container(key=f"wb-exc-pd-{card['id']}"):
                _missing_facts_form(slug, card, f"pd-{card['id']}", False)


def _failed_check(c: dict, row: dict, pid: str, group_of: dict | None = None,
                  kind: str = "secondary", sents: dict | None = None,
                  accept_ctx: tuple | None = None) -> None:
    """One visible line (tag · name · one-sentence reason) with its button right under it;
    what the agents tried, why it still fails, what the button does and what the check
    measures sit under Read more (the user's decision 1, 2026-12-03; R4, R10). The build
    report's open_checks decide the action; otherwise the round history does."""
    if isinstance(c.get("open"), dict):
        x = page_checks.explain_open(c["open"])
    else:
        x = page_checks.explain_failure(c, open_items=page_checks.fact_items(row["open_items"]),
                                        group_of=group_of)
    sents = sents or {}
    a = _advice_for(c, row["programme"])
    if a["button"] == x.get("button") and "label" in x:
        x = {**x, "label": a["label"], "do": a["label"]}   # the field's own wording
    elif a["button"] == "rebuild" and x.get("button") in ("upload_source", "accept_gap"):
        # research hasn't tried this fact: the button does what the recommendation says
        x = {**x, "button": "rebuild", "label": a["label"], "do": a["label"], "also": []}
    st.html(f"<div class='wb-check-line'>{ui.tag_html('needs', 'Needs you')} <b>{escape(c['label'])}</b></div>"
            + advice.lines_html(a))
    kws = (c.get("open") or {}).get("keywords") if isinstance(c.get("open"), dict) else None
    _check_buttons(c, row, pid, x, kind)
    for m in c.get("more_open") or []:              # a second open part of the same row
        _check_buttons(m, row, pid, page_checks.explain_open(m["open"]))
    if accept_ctx:                                  # Resolve above, Accept (with a reason) here
        rep_, bcfg_, eff_, by_ = accept_ctx
        for part in [c] + list(c.get("more_open") or []):
            i = by_.get(f"check:{part['name']}")
            if i and i["state"] == "open":
                _accept_box(row["programme"], pid, i, rep_, bcfg_, eff_, f"fc-{part['name']}")
    st.html(page_checks.read_more_html(c, x, keywords=kws, sentences=sents))


def _research(slug: str):
    try:
        return json.loads((ROOT / "data" / "requests" / f"{slug}__facts.result.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None


def _field_hosts(key: str) -> list[str]:
    """Who may prove a field: an external fact the official sites listed for it, an IU fact
    the IU pages (tier 1)."""
    spec = next((f for f in _cfg("config/fact_fields.yaml").get("fields") or [] if f.get("key") == key), {})
    if spec.get("authority") == "external":
        return _proof_hosts({"exception_kind": "top_fact_gap", "subject": f"field:{key}",
                             "evidence": {"field": key, "authority": "external"}})
    return list(((_cfg("config/sources.yaml").get("tiers") or {}).get(1) or {}).get("domains") or [])


def _advice_for(c: dict, slug: str) -> dict:
    keys = advice._fields_of(c)
    return advice.for_check(c, _cfg("config/fact_fields.yaml").get("fields") or [],
                            {k: _field_hosts(k) for k in keys}, _research(slug))


def _check_buttons(c: dict, row: dict, pid: str, x: dict, kind: str = "secondary") -> None:
    key = f"fc-{c['name']}"
    if "label" in x:                                   # an open check from the report
        _open_action(x["button"], x["label"], c, row, pid, key, kind)
        for i, a in enumerate(x.get("also") or []):
            _open_action(a["button"], a.get("label") or a["button"], c, row, pid, f"{key}-also{i}")
        return
    label = page_checks.BUTTON_TEXT[x["button"]]
    if x["button"] == "improve":
        st.link_button(label, f"?screen=pages&page={quote(row['programme'], safe='')}&ask=improve",
                       help="Opens the chat about this page.", key=key, type=kind)
    elif x["button"] == "rebuild":
        if st.button(label, key=key, type=kind, help=REBUILD_HELP):
            start_run(f"rebuild-{pid}", _rebuild_argv(pid))
    elif x["button"] == "recheck":
        if st.button(label, key=key, type=kind, help="Runs every check again, no new text."):
            start_run(f"recheck-{pid}", [PY, "-m", "pipeline.run", "recheck", "--page", pid])
    else:
        st.link_button(label, f"?screen=workspace&page={quote(row['programme'], safe='')}",
                       help="The open decision is at the top of this page.", key=key, type=kind)


def _accept_state(c: dict, slug: str, pid: str) -> tuple[dict, bool]:
    """The evidence an accept records, and whether the user already accepted exactly that."""
    item = c.get("open") if isinstance(c.get("open"), dict) else {}
    ev = {**(item.get("accept_evidence") if isinstance(item.get("accept_evidence"), dict)
             else {"check": c["name"]}), "page": pid}
    done = any(d.get("action") == "accept" and d.get("who") == "user"
               and d.get("subject") == f"check:{c['name']}" and d.get("evidence") == ev
               for d in decisionlog.load_decisions_safe(DECISIONS, slug)[0] or [])
    return ev, done


def _leads(c: dict, row: dict, pid: str, group_of: dict) -> bool:
    """Can this check's main button take the primary (R1)? Only an enabled one can: an
    accept_gap without an open gap or an accept already given is disabled."""
    x = (page_checks.explain_open(c["open"]) if isinstance(c.get("open"), dict) else
         page_checks.explain_failure(c, open_items=page_checks.fact_items(row["open_items"]),
                                     group_of=group_of))
    b = x["button"]
    if b == "accept_gap":
        return any(e.get("exception_kind") == "top_fact_gap" for e in row["open_items"])
    if b in ("accept_keyword_skip", "accept_readability"):
        return not _accept_state(c, row["programme"], pid)[1]
    return b in page_checks.ACTIONS or b in page_checks.BUTTON_TEXT


def _open_action(button: str, label: str, c: dict, row: dict, pid: str, key: str,
                 kind: str = "secondary") -> None:
    """One handler per report button (config/build.yaml check_fixes). Each does what its label
    says; nothing here is a link to nowhere."""
    slug = row["programme"]
    if button == "rebuild":
        if st.button(label, key=key, type=kind, help=REBUILD_HELP):
            start_run(f"rebuild-{pid}", _rebuild_argv(pid))
    elif button == "run_lighthouse":
        if st.button(label, key=key, type=kind, help="Runs every check again on the page as it is"
                                          + (", Lighthouse included (about 40 s)" if _lighthouse_on() else "")
                                          + ". No new text."):
            start_run(f"recheck-{pid}", [PY, "-m", "pipeline.run", "recheck", "--page", pid])
    elif button == "run_keywords":
        if st.button(label, key=key, type=kind, help="Runs the whole process again, keyword step "
                                          "included; saved sources and answers are reused. Paid "
                                          "volumes still need your approval."):
            start_run(f"create-{slug}", [PY, "-m", "pipeline.run", "create", "--programme", slug])
    elif button == "edit_rule":
        st.link_button(label, "?screen=rules", key=key, type=kind,
                       help="Opens Rules & knowledge, where the style and template rules live.")
    elif button == "open_facts":
        with st.popover(label, key=key, type=kind):
            doc = _facts_doc(slug) or {}
            facts = [f for f in doc.get("facts") or [] if isinstance(f, dict)]
            if not facts:
                st.caption("No facts saved for this programme yet.")
            else:
                st.dataframe(pd.DataFrame([{"Fact": f.get("field"), "Value": f.get("value"),
                                            "Status": f.get("status"), "Id": f.get("id")}
                                           for f in facts]), **WIDE)
                st.caption("To change one, use the Facts tab below.")
    elif button == "upload_source":
        keys = advice._fields_of(c)
        # no field named: the independent sites, never IU's own (those can't be added here)
        hosts = _field_hosts(keys[0]) if keys else exception_view.independent_hosts(
            _cfg("config/sources.yaml"))
        with st.popover(label, key=key, type=kind):
            gap = next((e for e in row["open_items"]
                        if e.get("exception_kind") == "top_fact_gap"), None)
            _proof_form(key, slug, gap or {"step": "facts", "subject": f"check:{c['name']}",
                                           "id": None, "evidence": {"field": keys[0]} if keys else {}},
                        "", hosts, "Save source and run again")
    elif button == "accept_gap":
        gaps = [e for e in row["open_items"] if e.get("exception_kind") == "top_fact_gap"]
        if not gaps:
            st.button(label, key=key, disabled=True,
                      help="No open gap to accept: the decision log has none for this page.")
        for i, e in enumerate(gaps):
            field = (e.get("evidence") or {}).get("field") or str(e.get("subject", "")).removeprefix("field:")
            if st.button(f"{label}: {field}" if len(gaps) > 1 else label, key=f"{key}-{i}",
                         type=kind if i == 0 else "secondary",
                         help="The page says nothing about it. It is checked again when a "
                              "source appears."):
                _user_resolves(slug, e, "gap accepted by the user",
                               also_closes=e.get("_also_closes") or [])
    elif button in ("accept_keyword_skip", "accept_readability"):
        ev, done = _accept_state(c, slug, pid)
        if st.button(label, key=key, disabled=done, type=kind,
                     help="Already accepted for this version of the facts and keywords." if done
                     else "The build keeps this check open-but-accepted until the facts or "
                          "keywords change."):
            decisionlog.append_decision(
                DECISIONS, slug, step="seo" if button == "accept_keyword_skip" else "write",
                subject=f"check:{c['name']}", action="accept", who="user",
                reason=f"{label} (the user, page view)", evidence=ev)
            st.rerun()
    elif button == "report_bug":
        item = c.get("open") if isinstance(c.get("open"), dict) else {"name": c["name"]}
        text = page_checks.bug_text(item, pid)
        if st.button(label, key=key, type=kind, help="Logs it and shows the text to send to the "
                                          "pipeline team."):
            decisionlog.append_decision(DECISIONS, slug, step="write",
                                        subject=f"check:{c['name']}", action="report_bug",
                                        who="user", reason=f"{label} (the user, page view)",
                                        evidence={"check": c["name"], "page": pid})
            st.session_state[f"{key}-shown"] = True
        if st.session_state.get(f"{key}-shown"):
            st.caption("Logged. Copy this and send it to the pipeline team:")
            st.code(text, language=None)
    else:                                     # explain_open never lets one through
        st.caption("No action is known for this check.")


def page_preview(prog: dict, row: dict, version: tuple[str, str] | None = None) -> None:
    """Full width; the only dropdown left: ours, today's iu.de page, or side by side. No check
    bar on top (reset checklist 15): the checks are in the panel above. `version` = (html, name)
    of the selected personalised version: shown as "Our page" instead of the default page."""
    slug = prog["slug"]
    own = [s for s in data.list_sources(SOURCES) if s["programme"] == slug and s["status"] == "ok"]
    hub = page_picker._norm(prog.get("hub_url"))
    before = next((s for s in own if page_picker._norm(s.get("url")) == hub), None) if hub else None
    view = st.selectbox("View", ["Our page", "Before: today's iu.de page", "Side by side"],
                        key=f"view-{row['page_id']}", label_visibility="collapsed")

    def ours():
        if version:
            st.caption(f"Showing the version: {version[1]}")
        show_annotated(version[0] if version else row["path"].read_text(encoding="utf-8"), "", slug, row["page_id"])

    def theirs():
        if not before:
            st.html("<p class='wb-notrun'>not run: no saved iu.de page for this programme.</p>")
            return
        src = data.load_source(SOURCES, before["id"])
        show_annotated(src["html"], src["meta"].get("url", ""), slug, before["id"])
    if view == "Our page":
        ours()
    elif view.startswith("Before"):
        theirs()
    else:
        c1, c2 = st.columns(2)
        with c1:
            ours()
        with c2:
            theirs()


RATIONALE_LABEL = {"keywords": "Keywords", "sections": "Sections", "facts": "Facts",
                   "decisions": "Decisions", "checks": "Checks"}


def why_this_page(slug: str) -> None:
    """Between the strip and the preview (Stefan, 2026-12-02): 5-line TL;DR always visible,
    the full report one click away. Source: data/pages/<slug>/rationale.json."""
    r = rationale.load_rationale(slug, PAGES)
    with st.container(key="wb-why"):
        st.html("<p class='wb-eyebrow'>Why this page</p>")
        if r["status"] != "ok":
            st.html(f"{ui.check_tag_html('not_run')} <span class='wb-notrun'>{escape(r['missing'])}</span>")
            return
        st.markdown(rationale.tldr_markdown(r["tldr"]))      # escaped: shown as text only
        if r["tldr_more"]:
            st.caption(f"+{r['tldr_more']} more line(s): the page builder wrote more than 5")
        with st.expander("Full report: keywords, sections, facts, decisions, checks"):
            for part, rows in r["parts"].items():
                st.markdown(f"**{RATIONALE_LABEL[part]}**")
                if rows:
                    try:
                        st.dataframe(pd.DataFrame(rows), **WIDE)
                    except Exception:            # never let one odd part break the screen
                        st.caption("not run: these rows can't be shown as a table")
                else:
                    st.caption("not run: the page builder wrote nothing for this part")




def page_data_panel(prog: dict, nested: bool = False) -> None:
    """Sources, brief, facts and keywords of the programme behind its overview page (kept in
    the reset: 'facts and keyword panels'). No daily-check switch: nothing schedules it."""
    slug = prog["slug"]
    t_src, t_facts, t_kw = st.tabs(["Sources", "Facts", "Keywords"])
    with t_src:
        has_brief = (ROOT / "data" / "briefs" / f"{slug}.yaml").exists()
        st.write(f"iu.de page: {prog.get('hub_url') or ('— (the programme brief is the source)' if has_brief else '— (new programme, needs a brief: tell the agent in the chat)')}")
        own = [s for s in data.list_sources(SOURCES) if s["programme"] == slug]
        st.caption(f"{len(own)} saved pages · {sum(s['status'] != 'ok' for s in own)} broken")
        st.caption("To add or change facts IU's page lacks, tell the agent in the chat on the "
                   "Overview (Improve a page). It asks only for what is missing.")
    with t_facts:
        decision_log_panel(prog)
    with t_kw:
        keyword_panel(prog)


DECISIONS = ROOT / "data" / "decisions"


def create_page_button(slug: str, key: str = "create", primary: bool = True) -> None:
    """One action for the whole defined process (Stefan, 2026-12-02). Stops only for
    exceptions, which land in the exception inbox."""
    kind = f"create-{slug}"
    c1, c2 = st, st                       # button on its own line: never squeezed
    built = (PAGES / slug / "default.html").exists()
    label, help_text = exception_view.button_label(built)   # "Create page" / "Rebuild this page"
    if c1.button(label, width="content", key=f"{key}_{slug}",
                 type="primary" if primary else "secondary", help=help_text):
        start_run(kind, [PY, "-m", "pipeline.run", "create", "--programme", slug])
    if built:
        c2.caption(help_text)
    run_panel(kind)
    line = refresh_view.last_run_line(RUNS, slug)    # Workbench, CLI and source-check runs
    if line:
        c2.caption(line)
EXC_TITLE = {"top_fact_gap": "Top fact missing", "unresolved_conflict": "Conflict the rules "
             "can't resolve", "hard_fail_3x": "A check still fails after 3 rounds",
             "ready_to_publish": "Ready to publish (local)",
             "release_blocked": "Page not released", "step_failed": "A step failed",
             "not_built": "A step is not built yet", "budget_cap": "Search volume over budget",
             "stale_data": "Data out of date",
             "spend_approval": "Approve spend", "missing_facts": "Missing facts",
             "layout_not_checked": "Layout not checked"}


def _segments() -> dict:
    """Study-model names for scope labels (config/fact_fields.yaml model_url_segments)."""
    return load_yaml("config/fact_fields.yaml").get("model_url_segments") or {}


def _labels(slug: str | None) -> dict:
    """Short page names per scope from the layers file ('Duales myStudium'); {} when none."""
    if not slug:
        return {}
    return {}                          # no layer pages since the scope reduction (2026-12-02)


def _facts_doc(slug: str) -> dict:
    path = FACTS / f"{slug}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}




def exception_inbox(prog: dict, open_exc: list[dict]) -> None:
    """Only what the pipeline could not decide, with the evidence and the actions."""
    if not open_exc:
        return
    slug = prog["slug"]
    log = _decision_log(slug)
    lead = True                                       # R1: only the first leading button
    for e in exception_view.merge_causes(open_exc):   # one card per cause
        with st.container(key=f"wb-exc-{e['id']}"):
            st.html(f"<p class='wb-eyebrow'>Exception · {escape(e['step'])}</p>")
            is_version = bool(refresh_view.refreshed_versions([e]))
            st.markdown("**New version ready**" if is_version else
                        f"**{EXC_TITLE.get(e.get('exception_kind'), 'Exception')}**")
            if spend_view.show_reason(e):     # the spend card says the cost itself, once
                st.write(e["reason"])
            kind = e.get("exception_kind")
            if kind != "top_fact_gap":                      # gap_card explains itself below
                ways = (["Keep this one: the chosen fact stays, the others are dropped"]
                        if kind == "unresolved_conflict" else
                        None if kind == "spend_approval" else      # its own Approve / Decline
                        ["Publish this version (local), once it is ready to publish"]
                        if refresh_view.refreshed_versions([e]) else
                        ["Resolve: close it with your reason"])
                _card_context(st, slug, e, prog.get("name") or slug, ways)
            note = st.text_input("Your reason (optional)", key=f"exc_note_{e['id']}",
                                 placeholder="Why you decide this (logged)")
            if e.get("exception_kind") == "unresolved_conflict":
                ids = e["evidence"].get("fact_ids", [])
                facts = {f["id"]: f for f in _facts_doc(slug).get("facts", [])}
                for fid in ids:
                    f = facts.get(fid, {})
                    c1, c2 = st.columns([3, 1])
                    c1.caption(f"{review.value_with_scope(f, _segments(), _labels(slug)) if f else fid} — "
                               f"“{f.get('quote', '')}”")
                    if c2.button("Keep this one", key=f"keep_{e['id']}_{fid}"):
                        _user_resolves(slug, e, note or "kept by the user",
                                       lambda: factsdb.keep_one(FACTS, SOURCES, fid, ids,
                                                                note or "kept by the user",
                                                                FACT_LOG, who="user"))
            elif e.get("exception_kind") == "top_fact_gap":
                gap_card(slug, e, note, log)
            elif e.get("exception_kind") == "spend_approval":
                spend_card(slug, e, "inbox", note, primary=lead)
                lead = False
            elif e.get("exception_kind") == "layout_not_checked":
                pid = f"{slug}__overview"          # the card's working action (check_fixes)
                if st.button("Run Lighthouse again", key=f"lh_{e['id']}",
                             type="primary" if lead else "secondary",
                             help="Runs every check again on the page as it is, Lighthouse "
                                  "included (about 40 s). No new text."):
                    start_run(f"recheck-{pid}", [PY, "-m", "pipeline.run", "recheck", "--page", pid])
                if st.button("Resolve", key=f"res_{e['id']}"):        # no Chrome here: close it with a reason
                    _user_resolves(slug, e, note or "resolved by the user")
                lead = False
            elif is_version:
                version = (e.get("evidence") or {}).get("version", "")
                st.caption(f"The daily source check found changes and built a new version "
                           f"(data/pages/{slug}/versions/{version}/). The live page in the "
                           "Workbench stays as it is until you click Publish.")
                busy = st.session_state.get(f"_publishing_{e['id']}", False)
                ready, why_not = refresh_view.version_ready(ROOT, slug, version, open_exc, e)
                for reason in why_not:
                    st.caption(f"Not ready to publish (local): {reason}")
                if ready:
                    st.caption(refresh_view.LOCAL_PUBLISH.replace("<slug>", slug))
                if ready and st.button("Publish this version", key=f"pub_{e['id']}",
                                       type="primary" if lead else "secondary", disabled=busy,
                                       help=refresh_view.LOCAL_PUBLISH):
                    st.session_state[f"_publishing_{e['id']}"] = True   # no double publish
                    try:
                        refresh_view.publish_version(slug, version, ROOT,
                                                     refresh_view.refresh_api()[1])
                    except RuntimeError as err:
                        st.session_state[f"_publishing_{e['id']}"] = False
                        st.error(str(err))
                    else:
                        st.rerun()
                lead = lead and not ready
            else:
                if st.button("Resolve", key=f"res_{e['id']}"):
                    _user_resolves(slug, e, note or "resolved by the user")


def gap_card(slug: str, e: dict, note: str, log: list[dict]) -> None:
    """A missing top fact with its context and three choices (the user, 2026-12-02): add the
    proof by hand, accept the gap, or check again later. Each choice is logged with the reason."""
    also = e.get("_also_closes") or []
    c = exception_view.gap_context(
        e, SOURCES, load_yaml("config/build.yaml").get("sections") or [],
        load_yaml("config/fact_fields.yaml").get("fields") or [], load_yaml("config/sources.yaml"),
        load_yaml("config/source_rules.yaml").get("rules") or [], blocks_release=bool(also))
    since = exception_view.waiting(e, log)
    if since:
        st.info(f"Waiting for a source since {exception_view.when(since)}. The next source "
                "check or Run again tries again. You can still decide now.")
    st.markdown(f"**Why it matters:** {c['matters']}")
    if c["checked"]:
        st.markdown("**What was checked:**\n" + "\n".join(f"- {x}" for x in c["checked"]))
    st.markdown(f"**If nobody acts:** {c['if_nothing']}")
    st.markdown("**Your choices**")
    if c["proof_hosts"]:
        with st.expander("Add the proof by hand"):
            _proof_form(f"proof_{e['id']}", slug, e, note, c["proof_hosts"],
                        "Save proof and run again")
    c1, c2 = st.columns(2)
    if c1.button("Accept the gap", key=f"gap_{e['id']}",
                 help="The page says nothing about it. It is checked again when a source "
                      "appears."):
        _user_resolves(slug, e, note or "gap accepted by the user", also_closes=also)
    if not since and c2.button("Check again later", key=f"wait_{e['id']}",
                               help="Leaves this open; the next source check tries again."):
        decisionlog.append_decision(DECISIONS, slug, step=e["step"], subject=e["subject"],
                                    action="wait", who="user",
                                    reason=note or "the user waits for a source",
                                    evidence={"exception_id": e["id"]})
        st.rerun()


def _proof_form(key: str, slug: str, e: dict, note: str, hosts: list[str], go: str) -> None:
    """Add the proof. First way (the user 2026-12-07, F24: "past the link let the user approve
    that this is correct save it as users approved"): paste the link, type what the page states,
    approve; saved as the user's approval, not machine-checked, nothing fetched. Second way:
    the Workbench fetches the page (upload only as the fallback)."""
    from pipeline import user_proof
    field = (e.get("evidence") or {}).get("field") or (
        str(e.get("subject", "")).removeprefix("field:") if str(e.get("subject", "")).startswith("field:") else "")
    url = st.text_input("The page's address", key=f"{key}-url",
                        placeholder=f"https://{hosts[0]}/…" if hosts else "https://…")
    if field:
        mine = next((d for d in user_proof.active(decisionlog.load_decisions(DECISIONS, slug))
                     if d["evidence"]["field"] == field), None)
        if mine:
            st.caption("Approved by you, not machine-checked: „"
                       + exception_view.plain(mine["evidence"]["statement"]) + "“ ("
                       + exception_view.plain(mine["evidence"]["url"]) + ", "
                       + exception_view.when(mine["at"]) + ").")
            if st.button("Withdraw my approval", key=f"{key}-withdraw", type="tertiary",
                         help="The fact goes again and the gap comes back at the next run."):
                user_proof.withdraw(DECISIONS, slug, mine["id"])
                start_run(f"create-{slug}", [PY, "-m", "pipeline.run", "create", "--programme", slug])
                st.rerun()
        statement = st.text_area("What the page states (copy its sentence)", key=f"{key}-stmt",
                                 max_chars=user_proof.MAX_STATEMENT, height=68,
                                 help="Saved word for word as the fact. Nothing is added or guessed.")
        why = st.text_input("Note (optional)", key=f"{key}-why")
        warn = user_proof.host_note(url, hosts) if url else None
        if warn:
            st.caption(exception_view.plain(warn))
        st.caption("Saved as approved by you, not machine-checked; the page then runs again.")
        if st.button("Approve as correct and run again", key=f"{key}-approve",   # one primary per card
                     disabled=not (url and statement and statement.strip())):
            try:
                user_proof.approve(DECISIONS, slug, field=field, statement=statement, url=url,
                                   note=why or note)
                if e.get("id"):
                    for kw in exception_view.resolve_lines(
                            {**e, "_also_closes": list(e.get("_also_closes") or [])},
                            "the user approved a page as proof"):
                        decisionlog.append_decision(DECISIONS, slug, **kw)
            except ValueError as err:
                st.error(f"Not saved: {exception_view.plain(err)}")
                return
            start_run(f"create-{slug}", [PY, "-m", "pipeline.run", "create", "--programme", slug])
            st.success("Approved. The page runs again with it.")
        st.markdown("**Or let the Workbench check the page itself**")
    with st.container():
        st.caption("The page is fetched from its address and then runs again with it. Sites: "
                   + (", ".join(hosts) or "none listed yet") + ".")
        sources_cfg = load_yaml("config/sources.yaml")
        must_upload = bool(url) and exception_view.upload_needed(url, sources_cfg)
        if must_upload:
            st.caption("This site blocks automated visits, so the page can't be fetched from "
                       "its address. Open it, save it as HTML (browser: File → Save page as) "
                       "and upload it here.")
        up = st.file_uploader("Saved page (.html)" + ("" if must_upload else ": only if the "
                              "fetch fails"), type=["html", "htm"], key=f"{key}-file")
        if st.button(go, key=f"{key}-go", disabled=not url or (must_upload and not up)):
            _save_proof(slug, e, url, up, note, hosts)


def _fetch_link(url: str, slug: str) -> tuple[str | None, str | None]:
    """The page from its address, with the pipeline's fetch rules and settings."""
    from pipeline.fetch import DEFAULT_USER_AGENT, fetch_source
    from pipeline.snapshot_quality import load_quality
    fs = load_yaml("config/settings.yaml").get("fetch") or {}
    with st.spinner("Fetching the page…"):
        return fetch_source(url, load_yaml("config/sources.yaml"), SOURCES, programme=slug,
                            quality=load_quality(),
                            retries=fs.get("retries", 2),
                            backoff_seconds=fs.get("backoff_seconds", 2.0),
                            user_agent=fs.get("user_agent", DEFAULT_USER_AGENT),
                            pause_seconds=0)


def _import_upload(url: str, body: bytes, name: str, slug: str) -> str:
    import tempfile
    from pipeline.fetch import import_source
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / briefs.safe_name(name or "page.html")
        f.write_bytes(body)
        return import_source(url, f, load_yaml("config/sources.yaml"), SOURCES,
                             programme=slug).name


def _save_proof(slug: str, e: dict, url: str, upload, note: str, hosts: list[str]) -> None:
    """Fetch the page from its address (upload only as the fallback), store it as an
    independent source, log it, then start Run again."""
    if not exception_view.proof_host_ok(url, hosts):
        st.warning("This site is not one that may prove this fact, so the card will likely "
                   "stay open. Saved anyway if the site is allowed at all.")
    try:
        out = exception_view.add_proof(
            url, upload.getvalue() if upload else None, getattr(upload, "name", "") or "",
            fetch=lambda u: _fetch_link(u, slug),
            import_upload=lambda u, b, n: _import_upload(u, b, n, slug))
    except ValueError as err:
        st.error(f"Not saved: {err}")
        return
    except OSError as err:
        st.error(f"Not saved: the file could not be stored ({err.strerror or err}).")
        return
    st.caption(out["message"])
    decisionlog.append_decision(DECISIONS, slug, step=e["step"], subject=e["subject"],
                                action="add_source", who="user",
                                reason=note or ("the user gave the page's address"
                                                if out["method"] == "fetched"
                                                else "the user saved the proof by hand"),
                                evidence={"exception_id": e["id"], "source": out["source"],
                                          "url": url.strip(), "method": out["method"]})
    kind = f"create-{slug}"
    if data.start_run(RUNS, kind, [PY, "-m", "pipeline.run", "create", "--programme", slug]):
        st.session_state[f"_watch_{kind}"] = True
        st.success("Proof saved. The page runs again with it; the card closes if the source "
                   "proves the fact.")
    else:
        st.info("Proof saved. A run is already going; the proof is used on the next run "
                "(click Run again when it ends).")


def spend_card(slug: str, req: dict, where: str, note: str | None = None,
               primary: bool = True, nested: bool = False) -> None:
    """A paid search-volume request (written by the pipeline): estimate, caps, age, and one
    'Approve $X' button that calls pipeline.keywords.spend.approve. Then the keyword run can
    start here and spends exactly the approved amount."""
    c = spend_view.card_info(req)
    ev = req.get("evidence") or {}
    money = spend_view.money
    st.write(f"Paid search volume for **{c['keywords']} keywords**: estimate "
             f"**{money(c['estimate_usd'])}**. Spent so far {money(c['spent_usd'])} of the "
             f"{money(c['total_cap_usd'])} cap ({money(c['remaining_usd'])} left"
             + (f"; per run max {money(c['per_run_cap_usd'])}" if c["per_run_cap_usd"]
                is not None else "") + ")."
             + (f" Asked {c['age_days']} day(s) ago." if c["age_days"] is not None else ""))
    kw_list = ", ".join(ev.get("keywords") or []) or "none"
    if nested:                            # inside Inputs: no second expander (R4)
        st.caption(f"Keywords that need a paid lookup: {kw_list}")
    else:
        with st.expander("Keywords that need a paid lookup"):
            st.write(kw_list)
    if c["expired"]:
        st.caption("This request is older than 7 days, so an approval would be void. Run "
                   "keyword research again for a fresh estimate.")
    if not c["valid"]:
        st.caption("This request has no usable estimate or cap. Run keyword research again.")
    elif not c["within_cap"]:
        st.caption("The estimate is above what is left of the cap or above the per-run cap: "
                   "raise the cap in the keyword settings first.")
    if note is None:                      # step 4 has no inbox reason field of its own
        note = st.text_input("Your reason (optional)", key=f"spend_note_{where}_{req['id']}",
                             placeholder="Why you decide this (logged)")
    key, nokey = f"_approved_{req['id']}", f"_declined_{req['id']}"
    done = st.session_state.get(key, False) or st.session_state.get(nokey, False)
    try:                                  # both buttons at full width, one row
        row = st.container(horizontal=True)                   # Streamlit 1.46+
        b1, b2 = row.empty(), row.empty()
    except TypeError:                     # older Streamlit (requirements say >=1.40)
        b1, b2, _ = st.columns([2, 1, 2])
    if b2.button("Decline", key=f"spend_no_{where}_{req['id']}", disabled=done,
                 help="No paid lookup: these keywords get no search volume, and the same set "
                      "isn't asked again for 30 days."):
        st.session_state[nokey] = True                  # one click = one answer
        try:
            spend_view.decline_request(req, DECISIONS, slug, spend_view.decline_api(),
                                       reason=note)
        except RuntimeError as err:
            st.session_state[nokey] = False
            st.error(str(err))
        else:
            st.success("Declined and logged. These keywords stay without search volume; "
                       "you won't be asked about them again for 30 days.")
    if b1.button(f"Approve {money(c['estimate_usd'])}", key=f"spend_{where}_{req['id']}",
                 type="primary" if primary else "secondary",
                 disabled=done or c["expired"] or not c["valid"] or not c["within_cap"]):
        st.session_state[key] = True                    # one click = one approval
        try:
            spend_view.approve_request(req, DECISIONS, slug, spend_view.spend_api(),
                                       reason=note)
        except RuntimeError as err:
            st.session_state[key] = False
            st.error(str(err))
        else:
            st.success("Approved and logged. Start the keyword run below, or Create page.")
    if st.session_state.get(key):
        if st.button("Run keyword research now (uses the approval)",
                     key=f"kwrun_{where}_{req['id']}"):
            start_run(f"keywords-{slug}", [PY, "-m", "pipeline.keywords", slug,
                                           "--volume", "live"])
        run_panel(f"keywords-{slug}", nested=nested)          # step 4 sits in Inputs


def _user_resolves(slug: str, exc: dict, reason: str, action=None,
                   also_closes: list[str] = ()) -> None:
    """Close the exception (and any folded into its card: one cause, one decision)."""
    try:
        if action:
            action()
        for kw in exception_view.resolve_lines({**exc, "_also_closes": list(also_closes)},
                                               reason):
            decisionlog.append_decision(DECISIONS, slug, **kw)
    except ValueError as err:
        st.session_state["fact_error"] = str(err)
    st.rerun()


def decision_log_panel(prog: dict) -> None:
    """Step 3: what the pipeline decided about each fact and why; the user can overrule."""
    slug = prog["slug"]
    if st.session_state.get("fact_error"):
        st.error(st.session_state.pop("fact_error"))
    doc = _facts_doc(slug)
    if not doc:
        st.write("No facts yet. **Create page** collects and decides them.")
        return
    facts = {f["id"]: f for f in doc["facts"]}
    labels = {f["key"]: f["label"] for f in load_yaml("config/fact_fields.yaml")["fields"]}
    now = decisionlog.latest([d for d in _decision_log(slug)
                              if d["step"] == "facts"])
    acc = sum(f.get("status") in ("auto_accepted", "approved") for f in facts.values())
    st.write(f"**{acc} accepted** · {sum(f.get('status') == 'rejected' for f in facts.values())} "
             f"rejected or merged · gaps: "
             f"{', '.join(g['field'] for g in doc.get('gaps', [])) or 'none'}")
    # the fact format (docs/fact_model.md §1): statement · source · where the page uses it
    bcfg = load_yaml("config/build.yaml")
    shown_facts = fact_view.fact_rows(list(facts.values()), labels, bcfg.get("sections") or [],
                                      tuple(bcfg.get("allowed_statuses") or ()))
    st.markdown("**Facts the page may use**")
    if shown_facts:
        st.dataframe(pd.DataFrame(shown_facts), height=320,
                     column_config={"Link": st.column_config.LinkColumn("Link")}, **WIDE)
    else:
        st.caption("None yet: no fact is accepted.")
    st.markdown("**Decisions per fact**")
    rows, labels = [], _labels(slug)
    for subj, d in now.items():
        f = facts.get(subj, {})
        what = (f"{labels.get(f.get('field'), f.get('field'))} · "
                f"{review.scope_label(f, _segments(), labels) or f.get('model') or 'all'}"
                if f else labels.get(subj, subj))
        rows.append({"fact": what, "decision": d["action"],
                     "value": review.value_with_scope({"value": f.get("value", "")}),
                     "reason": d["reason"], "by": d["who"], "id": subj})
    pick = st.selectbox("Show", ["all", "accept", "trim", "merge", "reject", "gap", "hold"],
                        key="dec_filter")
    shown = [r for r in rows if pick == "all" or r["decision"] == pick]
    st.dataframe(pd.DataFrame(shown).drop(columns=["id"]) if shown else pd.DataFrame(),
                 height=320, **WIDE)
    with st.form("overrule"):
        st.caption("Overrule a decision (logged with your reason; a re-run keeps it).")
        options = [r["id"] for r in rows if r["id"] in facts]
        fid = st.selectbox("Fact", options, format_func=lambda i: next(
            (f"{r['fact']}: {r['value'][:60]} ({r['decision']})" for r in rows if r["id"] == i), i))
        new = st.radio("New decision", ["accept", "reject"], horizontal=True)
        reason = st.text_input("Why?")
        if st.form_submit_button("Overrule") and fid:
            try:
                factsdb.update_fact(FACTS, SOURCES, fid,
                                    {"status": "approved" if new == "accept" else "rejected"},
                                    reason, FACT_LOG, who="user")
                decisionlog.append_decision(
                    DECISIONS, slug, step="facts", subject=fid, action=new,
                    reason=reason or "overruled by the user", evidence={}, who="user",
                    overrules=now[fid]["id"] if fid in now else None)
                st.rerun()
            except ValueError as e:
                st.error(str(e))
    if doc.get("rejected"):
        st.markdown("**Rejected by the gates** (never used on a page)")
        rejected_panel(doc)


EXCEPTIONS = ("Exceptions go to the user: a key fact (top fact) is missing, a conflict the rules can't "
              "settle, a check is still open when the write-and-check cycle (loop) gives up "
              "({max_rounds} tries, or the same problems again after a different approach), or a "
              "step failed or isn't built. Everything else is decided by the system and written "
              "down (logged) with its reason; the user can overrule any decision.")


def _build_alive(slug: str) -> bool:
    """Does a process still work on this programme's build? The create run's own page lock
    (pipeline/create.page_lock) or a Workbench create / rebuild run of it. Dead locks are
    removed on the way (audit 2026-12-05: never "running" forever)."""
    if data.lock_alive(PAGES / slug / "build.lock", remove_stale=False):   # read only: the
        return True                                  # next run's page_lock replaces a dead lock
    locks = [RUNS / f"create-{slug}.lock", *RUNS.glob(f"rebuild-{slug}__*.lock")]
    # read only: run_status would save and clear a finished run here, before its own panel
    return any(data.lock_alive(p, remove_stale=False) for p in locks)


def running_builds() -> list[tuple[str, str]]:
    """(programme name, loop step) for every programme whose progress.json says a build is
    running. Every programme, not only the one in the workspace: the How it works screen is
    opened from the sidebar without a page, and a build anywhere is what it should show."""
    names = {p["slug"]: p.get("name") or p["slug"]
             for p in programmes()}
    out = []
    for f in sorted(PAGES.glob("*/progress.json")):
        try:
            step = loop_view.running_step(json.loads(f.read_text("utf-8")))
        except (OSError, ValueError):
            continue
        if step and _build_alive(f.parent.name):      # a killed build is not "running now"
            out.append((names.get(f.parent.name, f.parent.name), step))
    return out


def create_max_rounds() -> int:
    """The round cap the pipeline itself uses (one reader of settings.yaml, one default)."""
    from pipeline.create import _max_rounds
    return _max_rounds()


SLIDE_HEIGHT = 515   # px: the longest slide (the journey) at a 1280 px window; lower it when slides get shorter


def case_answer_box() -> None:
    """The case as slides from docs/case_slides.md: one at a time, Back / Next, "n / N". A missing
    file is one plain line, never a crash. Switched off by config/settings.yaml how_it_works.case_block."""
    if not how_view.case_block_enabled(_load_yaml(ROOT / "config" / "settings.yaml")):
        return
    slides = how_view.case_slides()
    with st.container(key="wb-case"):
        if slides is None:
            st.write(how_view.MISSING)
            return
        last = len(slides) - 1
        n = min(max(st.session_state.get("case_slide", 0), 0), last)
        title, body, graphic = slides[n]
        with st.container(height=SLIDE_HEIGHT, border=False):     # same size on every slide
            st.subheader(title)
            def picture() -> None:
                if graphic in how_view.GRAPHICS:
                    st.graphviz_chart(how_view.GRAPHICS[graphic](), width="content")
            below = graphic in how_view.PICTURE_BELOW         # else the picture first, then the words
            if not below:
                picture()
            st.markdown(how_view.slide_text(body))
            if below:
                picture()

        def go(step: int) -> None:
            st.session_state["case_slide"] = min(max(n + step, 0), last)
        with st.container(horizontal=True, vertical_alignment="center", gap="small", key="wb-case-nav"):
            st.button("Back", key="case_back", disabled=n == 0, on_click=go, args=(-1,))
            st.caption(f"{n + 1} / {len(slides)}", width="content")
            st.button("Next", key="case_next", disabled=n == last, on_click=go, args=(1,))


def input_and_agents() -> None:
    """What the user gives, then the agent table: job, why, model, evals, what happens on failure."""
    st.subheader(how_view.INPUT_TITLE)
    st.markdown("\n".join(f"{i}. **{how_view._md(t['title'])}.** {how_view._md(t['text'])}"
                          for i, t in enumerate(how_view.INPUT_NEEDED, 1)))
    st.subheader(how_view.AGENTS_TITLE)
    agents = _load_yaml(ROOT / "config" / "models.yaml").get("agents") or {}
    st.table(how_view.agent_table(how_view.agent_rows(agents)))


def step_evals_table() -> None:
    """Under picture 1: how each create step is checked, with the module that does it."""
    st.markdown("**How each step is checked**")
    st.markdown("\n".join(
        f"- **{how_view._md(label)}**: "
        + ("; ".join(f"{how_view._md(name)} ({how_view._md(when)}): {how_view._md(what)} "
                     f"({how_view._md(path)})" for name, what, path, when in evals)
           or how_view.NR)
        for label, evals in how_view.step_eval_rows()))


def build_loop_explained() -> None:
    """The build loop for a reader with no context, all from code and config."""
    cfg = _load_yaml(ROOT / "config" / "build.yaml")
    st.subheader("The write-and-check cycle (loop), step by step")
    st.caption("The page is written once. Then checks and fixes repeat until the page is "
               "good, or the cycle stops and asks.")
    st.markdown("\n".join(f"{i}. {how_view.step_line(label, why)}" for i, (_, label, why)
                          in enumerate(how_view.loop_step_rows(), 1)))
    st.markdown("**Which check wins when two clash** (most important first)")
    st.markdown(how_view.tiers_md(cfg))
    st.markdown(how_view.rules_md(cfg))
    st.markdown(how_view.rounds_line(_load_yaml(ROOT / "config" / "settings.yaml")))


def checks_list() -> None:
    """Every check a reader sees: what it does and why, grouped by the loop's priority tiers."""
    cfg = _load_yaml(ROOT / "config" / "build.yaml")
    groups, hidden = how_view.check_rows(cfg)
    st.subheader("3 · The checks")
    st.caption("Most important first. A check still open after the cycle goes to a card (stop card) "
               "for the user."
               + (f" {hidden} more checks show only when they fail: they test the page "
                  "template, so a failure is an error in the system, not a problem of the page."
                  if hidden else ""))
    for tier, rows in groups:
        st.markdown(f"**{how_view._md(how_view.tier_name(tier))}**")
        st.markdown("\n".join(f"- **{how_view._md(r['name'])}.** {how_view._md(r['what'])} "
                              f"Why: {how_view._md(r['why'])}" for r in rows))


def trust_section() -> None:
    st.subheader("Why you can trust it")
    st.caption("The rules and tests that make sure a page that goes out is right, and the file "
               "behind each (in brackets).")
    st.markdown("\n".join(f"- {t}" for t in how_view.trust_items(
        _load_yaml(ROOT / "config" / "build.yaml"),
        _load_yaml(ROOT / "config" / "models.yaml"))))


def how_it_works_screen() -> None:
    st.html("<p class='wb-eyebrow'>How it works</p>")
    st.title("The user describes the page and marks it live. AI helpers (agents) do the rest, "
             "write down why, and stop only for exceptions.")
    st.caption("Publish is local: no content system (CMS) is connected, nothing goes to iu.de.")
    case_answer_box()
    # every section below the slides folds away, one-line summary in its title (the user
    # 2026-12-07: "the how it works area is hard to read make sections collapsable")
    agents = _load_yaml(ROOT / "config" / "models.yaml").get("agents") or {}
    with st.expander(f"What the user does and the AI helpers: {len(how_view.INPUT_NEEDED)} "
                     f"inputs, {len(how_view.agent_rows(agents))} agents"):
        input_and_agents()
    runs = running_builds()
    labels = loop_view.loop_parts()[0]
    st.caption("Running now: " + "; ".join(f"{n} at {labels[s]}" for n, s in runs) + "."
               if runs else "No build is running.")
    marked = {s for _, s in runs}
    with st.expander("1 · From request to live page: the steps and how each is checked"):
        st.subheader("1 · From request to live page")
        st.caption("The whole system (pipeline) in one row. Each step is done once. After each step "
                   "before Write, an automatic check asks: is this good enough? A step is "
                   "done again only after something changed: Facts, whose research looks only for "
                   "the missing facts on new sources. No check stops the build: every build "
                   "reaches Write and the checks, and a step that fell short becomes an issue on "
                   "the page (a programme needs no iu.de page). Key facts (top facts) still "
                   "missing show as gaps on the page and as ONE card that asks you for each; your "
                   "answers become brief facts, empty ones stay gaps (left empty). Every issue "
                   "is resolved or accepted with your reason; then the page is released.")
        with st.container(key="wb-pipeline"):
            st.graphviz_chart(loop_view.overview_dot(marked))
        step_evals_table()
    with st.expander(f"2 · How a page is written and checked: the cycle, up to "
                     f"{create_max_rounds()} rounds"):
        st.subheader("2 · How a page is written and checked")
        st.caption(EXCEPTIONS.format(max_rounds=create_max_rounds()))
        with st.container(key="wb-loop"):
            st.graphviz_chart(loop_view.loop_dot(marked))
        st.caption("Bold arrows are the cycle: automatic checks, safety check, decision, AI fixer, "
                   "and back to the checks. Dashed arrows leave it.")
        build_loop_explained()
    with st.expander("3 · The checks: what each one does and why, most important first"):
        checks_list()
    with st.expander("4 · Personalisation: how the page adapts to the visitor"):
        personalisation_how()
    with st.expander("Why you can trust it: the tests on the system itself"):
        trust_section()


def personalisation_how() -> None:
    """How it works, section 4 (after "3 · The checks"): what personalisation is here, where it comes from, the user
    journey, what is stored, how we learn. All of it is read from config/personalisation.yaml and
    config/page_types.yaml (loop_view), so it stays true when a rule changes."""
    spec, ptypes = load_yaml("config/personalisation.yaml"), load_yaml("config/page_types.yaml")
    what, where, made, store, learn = loop_view.personalisation_text(spec, ptypes)
    st.subheader("4 · Personalisation")
    st.markdown(what)
    st.markdown(where)
    with st.container(key="wb-personalisation"):
        st.graphviz_chart(loop_view.personalisation_dot(spec, ptypes))
    st.caption("Left to right: the signals, the interest and stage they give, and the one checked "
               "view that is served. Dashed arrows: a link or a move during the visit. The "
               "visitor never picks an interest.")
    st.markdown("**The user journey.** A visitor moves up the stages, never down. What moves "
                "them in, and what changes on the page:")
    st.dataframe(pd.DataFrame([{"Stage": r["stage"], "Starts here when": ", ".join(r["starts"]) or "-",
                                "Moves here when": ", ".join(r["moves"]) or "-",
                                "Page change: second button": r["secondary"]}
                               for r in loop_view.journey_rows(spec, ptypes)]), **WIDE)
    st.caption("The hook line follows the interest, not the stage. The main button never changes.")
    st.markdown(made)
    st.markdown(store)
    with st.container(key="wb-data-levels"):
        st.graphviz_chart(loop_view.data_levels_dot())
    st.markdown(learn)


def rejected_panel(doc: dict) -> None:
    labels = _labels(doc.get("programme"))
    summary = review.rejected_summary(doc)
    for g in summary:
        st.write(f"{g['count']} × {g['why']}")
    rows = [{"why": g["why"], "field": e.get("field"),
             "value": review.value_with_scope(e, _segments(), labels),
             "detail": e.get("problem")} for g in summary for e in g["examples"]]
    st.dataframe(pd.DataFrame(rows), height=220, **WIDE)




def _decision_log(slug: str) -> list[dict]:
    """The programme's decision log for one panel. A broken line is said once, never a crash
    (audit 2026-12-05): the panel shows nothing from the log until the file is fixed."""
    rows, broken = decisionlog.load_decisions_safe(DECISIONS, slug)
    if rows is None:
        st.warning(f"Not shown: {broken}. Fix or remove that line; nothing else is affected.")
        return []
    return rows


def keyword_panel(prog: dict) -> None:
    """Step 4: what keyword research picked for this page and why (data/keywords/<slug>.json).
    No checkboxes, no manual approve: the user only overrules."""
    slug = prog["slug"]
    log = _decision_log(slug)
    for req in spend_view.all_requests(log, decisionlog.open_exceptions(log)):
        spend_card(slug, req, "step4", primary=False, nested=True)   # inside Inputs (R1, R4)
    view = kwdb.keyword_view(slug, ROOT / "data" / "keywords", log)
    if not view:
        st.write("No keyword research yet. **Create page** runs it; until then the keyword "
                 "check is *not run*.")
        return
    n = sum(len(v) for v in view.values())
    no_vol = sum(r["volume"] == "no volume data" for v in view.values() for r in v)
    st.write(f"**{n} keywords** picked by keyword research"
             + (f" · {no_vol} without search volume data" if no_vol else ""))
    for intent, rows in view.items():
        st.markdown(f"**{intent.capitalize()} intent** ({len(rows)})")
        st.dataframe(pd.DataFrame(rows).drop(columns=["decision_id"]), **WIDE)
    with st.form(f"kw_overrule_{slug}"):
        st.caption("Overrule a keyword decision. It is logged, and the page checks use it at once "
                   "(a dropped keyword is no longer looked for).")
        all_rows = [r for v in view.values() for r in v]
        kw = st.selectbox("Keyword", [r["keyword"] for r in all_rows])
        action = st.radio("New decision", ["drop", "keep as primary", "keep as secondary"],
                          horizontal=True)
        note = st.text_input("Note (optional)")
        if st.form_submit_button("Overrule") and kw:
            row = next(r for r in all_rows if r["keyword"] == kw)
            try:
                decisionlog.append_decision(
                    DECISIONS, slug, step="seo", subject=kw, action=action.replace(" ", "_"),
                    reason=note or f"{action} (the user overruled)", evidence={},
                    who="user", overrules=row["decision_id"] if any(
                        d["id"] == row["decision_id"] for d in log) else None)
                st.rerun()
            except ValueError as e:
                st.error(str(e))


def show_annotated(html: str, url: str, slug: str, target_id: str) -> None:
    """The page as it is, scripts removed. No check bar on top (reset checklist 15)."""
    from app.data import preview_html
    st.iframe(preview_html(html, url, []), height=1100)


# ---------- screen 3: rules & knowledge ----------



def rules_screen() -> None:
    st.header("Rules & knowledge")
    st.caption("Click Edit on any document to change it in place. Every save is logged "
               "(who, when, what changed).")
    tabs = st.tabs(["Checks", "Style guide", "Glossary", "Word lists", "Keywords", "FAQ",
                    "Page blueprint", "SEO rules", "Design system", "Facts DB", "Patterns",
                    "Source checks", "Change log"])
    with tabs[0]:
        st.write("**Gate** = must pass, or the page fails. **Score** = 0–100. A check whose "
                 "input is missing is **not run**: grey, never a pass.")
        st.dataframe(pd.DataFrame([{"check": e["label"], "what it checks": e["what"],
                                    "how": e["how"], "threshold (where set)": e["threshold"]}
                                   for e in load_explanations().values()]), **WIDE)
        st.caption("Coming with Phase 3: quote in source, numbers in the fact DB, every claim "
                   "has a fact, core facts identical across variants, claim support (AI judge).")
    with tabs[1]:
        text_editor("style_guide", markdown=True)
    with tabs[2]:
        glossary_editor()
    with tabs[3]:
        word_lists_editor()
    with tabs[4]:
        text_editor("keywords")
    with tabs[5]:
        faq_tab()
    with tabs[6]:
        text_editor("page_blueprint", markdown=True)
    with tabs[7]:
        text_editor("seo_rules", markdown=True)
    with tabs[8]:
        text_editor("design_system", markdown=True)
    with tabs[9]:
        facts_editor()
    with tabs[10]:
        patterns()
    with tabs[11]:
        source_checks_tab()
    with tabs[12]:
        logs = data.load_decisions(RULE_LOG) + data.load_decisions(FACT_LOG)
        if logs:
            st.dataframe(pd.DataFrame(logs), **WIDE)
        else:
            st.info("No changes yet.")


def faq_tab() -> None:
    """The user 2026-12-03: "lets have FAQs under rules and knowldege". Read-only: per
    programme where the questions come from, which are on the page and why, which are not, what
    changed, and the rules. Adding a question stays in the chat."""
    qdir = ROOT / "data" / "questions"
    slugs = sorted(p.stem for p in qdir.glob("*.json")) if qdir.is_dir() else []
    topics = {t["key"]: t.get("label") or t["key"] for t in _cfg("config/question_topics.yaml").get("topics") or []
              if isinstance(t, dict) and t.get("key")}
    rules = faq_view.rules_html(_cfg("config/build.yaml").get("faq") or {}, topics)
    if not slugs:
        st.html("<div class='wb-faq-plan'><p class='wb-small'>No programme has researched FAQ "  # html-safe: rules is faq_view.rules_html()
                "questions yet: Create page or Rebuild researches them.</p>" + rules + "</div>")
        return
    names = {p["slug"]: p.get("name") or p["slug"] for p in programmes()}
    slug = st.selectbox("Programme", slugs, format_func=lambda s: names.get(s, s), key="faq-prog")
    try:
        qdoc = json.loads((qdir / f"{slug}.json").read_text("utf-8"))
    except (OSError, ValueError):
        qdoc = None
    rep = page_picker._report(PAGES / slug) or {}
    flabels = {f["key"]: f.get("label") or f["key"] for f in _cfg("config/fact_fields.yaml").get("fields") or []
               if isinstance(f, dict) and f.get("key")}
    st.html("<div class='wb-faq-plan'>" + faq_view.sources_html(qdoc) + "</div>"
            + faq_view.plan_html(rep, qdoc, exception_view.when, topics, flabels)
            + "<div class='wb-faq-plan'>" + rules + "</div>")
    st.caption("To add a question, ask for it in the chat on the Overview.")


def text_editor(key: str, markdown: bool = False, view=None) -> None:
    """The document as it is, with an Edit button that turns this same block into the
    editor (Save / Cancel). Edits are plain text, so comments and extra fields survive."""
    path = ROOT / rulesdb.EDITABLE[key]
    current = path.read_text(encoding="utf-8")
    flag = f"editing_{key}"
    if not st.session_state.get(flag):
        top = st.columns([8, 1])
        top[0].caption(rulesdb.EDITABLE[key])
        if top[1].button("Edit", key=f"edit_{key}"):
            st.session_state[flag] = True
            st.rerun()
        if view:
            view(current)
        elif markdown:
            st.markdown(current)
        else:
            st.code(current, language="yaml")
        return
    new = st.text_area(rulesdb.EDITABLE[key], current, height=560, key=f"ta_{key}")
    c1, c2, _ = st.columns([1, 1, 6])
    if c1.button("Save", key=f"save_{key}", type="primary"):
        try:
            rulesdb.save_rule_file(ROOT, key, new, "", RULE_LOG)
            st.session_state[flag] = False
            st.rerun()
        except ValueError as e:
            if "nothing changed" in str(e):
                st.session_state[flag] = False
                st.rerun()
            st.error(str(e))
    if c2.button("Cancel", key=f"cancel_{key}"):
        st.session_state[flag] = False
        st.rerun()


def _glossary_view(text: str) -> None:
    g = yaml.safe_load(text) or {}
    st.write("**Preferred terms**: the words we use. **Forbidden terms** fail a page.")
    pref = [{k: (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
             for k, v in e.items()} for e in g.get("preferred") or [] if isinstance(e, dict)]
    forb = [{k: (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
             for k, v in e.items()} for e in g.get("forbidden") or [] if isinstance(e, dict)]
    st.dataframe(pd.DataFrame(pref), **WIDE)
    st.dataframe(pd.DataFrame(forb), **WIDE)


def glossary_editor() -> None:
    text_editor("glossary", view=_glossary_view)


def word_lists_editor() -> None:
    def view(text: str) -> None:
        rules = yaml.safe_load(text) or {}
        for name in rulesdb.WORD_LISTS:
            st.write(f"**{name}**: " + (", ".join(f"`{w}`" for w in rules.get(name) or [])
                                       or "empty"))
        st.caption("Thresholds, abbreviations and the rest of the file show in the editor.")
    text_editor("text_rules", view=view)
    with st.expander("Add or remove one phrase with a test sentence"):
        with st.form("wordlist"):
            name = st.selectbox("List", rulesdb.WORD_LISTS)
            c1, c2 = st.columns(2)
            action = c1.radio("Change", ["add", "remove"], horizontal=True)
            word = c2.text_input("Phrase")
            example = st.text_input("Example sentence from a real page",
                                    help="Checked against the new rule now, then kept as a test.")
            expect = st.radio("On that sentence the check should…", rulesdb.EXAMPLE_EXPECT,
                              horizontal=True)
            if st.form_submit_button("Save"):
                try:
                    rulesdb.update_word_list(ROOT, RULE_LOG, EXAMPLES, name, action, word,
                                             example, expect, "")
                    st.success("Saved and logged; the example is now a test.")
                except ValueError as e:
                    st.error(str(e))


def facts_editor() -> None:
    rows = factsdb.load_facts(FACTS)
    if not rows:
        st.info("The facts database fills in Phase 2. Each fact carries a value, an exact quote "
                "and its source; you can approve, reject or correct it here.")
        return
    st.dataframe(pd.DataFrame(rows), **WIDE)
    with st.form("fact_edit"):
        fid = st.selectbox("Fact", [r["id"] for r in rows])
        c1, c2 = st.columns(2)
        value = c1.text_input("New value (empty = keep)")
        quote = c2.text_input("New quote (empty = keep)")
        status = st.selectbox("Status", ["(keep)"] + list(factsdb.STATUSES))
        reason = st.text_input("Why?")
        if st.form_submit_button("Save fact"):
            changes = {k: v for k, v in (("value", value), ("quote", quote)) if v}
            if status != "(keep)":
                changes["status"] = status
            try:
                new = factsdb.update_fact(FACTS, SOURCES, fid, changes, reason, FACT_LOG)
                st.success(f"Saved. Status: {new['status']}")
            except ValueError as e:
                st.error(str(e))


@st.cache_data(show_spinner="Scanning pages…")
def _pattern_rows(versions: tuple, rules_version: tuple) -> list[dict]:
    """Cached per page version AND rule version, so rule edits show at once."""
    out = []
    for sid, _hash in versions:
        src = data.load_source(SOURCES, sid)
        for r in all_checks(src["html"], src["meta"].get("programme") or ""):
            out += [{"check": r.name, "hit": h, "page": src["meta"].get("url")} for h in r.hits]
    return out


def patterns() -> None:
    st.write("What the checks find across all saved pages: which rules fire, and how often.")
    versions = tuple((s["id"], s["hash_short"]) for s in data.list_sources(SOURCES)
                     if s["status"] == "ok")
    rule_files = ("config/text_rules.yaml", "docs/glossary.yaml", "config/keywords.yaml")
    rules_version = tuple((ROOT / f).read_text(encoding="utf-8") for f in rule_files)
    rows = _pattern_rows(versions, rules_version)
    if not rows:
        st.info("No hits on the saved pages.")
        return
    df = pd.DataFrame(rows)
    st.dataframe(df.groupby(["check", "hit"]).size().reset_index(name="pages")
                 .sort_values("pages", ascending=False), **WIDE)
    st.caption("Best practices with sources are in SEO rules. Turn a pattern into a rule via "
               "Word lists or Glossary.")


# ---------- system ----------

def system_screen() -> None:
    st.header("System")
    # No "Check sources daily" switch (the user 2026-12-03: nothing on screen that doesn't
    # really work): nothing schedules the check; sources are re-fetched by `make refresh`.
    st.caption("Developer things: tests and a full data refresh.")
    for kind, label, args in (("pytest", "Run tests", [PY, "-m", "pytest", "-q", "--color=no"]),
                              ("fetch", "Re-fetch all pages", [PY, "-m", "pipeline.run", "fetch"])):
        run = data.last_run(RUNS, kind)
        st.write(f"**{label}:** " + (f"{'ok' if run['ok'] else 'failed'} · {run['at']}"
                                     if run else "never run here"))
        if st.button(label, key=f"btn_{kind}"):
            start_run(kind, args)
        run_panel(kind)
    st.subheader("Local page server")
    port = _serve_port()
    state = leads_view.server_state(port)
    if state == "ours":
        st.write(f"**Local page server:** running at http://127.0.0.1:{port}/ (this computer "
                 "only). The page view links each page's local copy with the test form.")
    elif state == "other":
        st.write(f"**Local page server:** port {port} is taken by another program, so the "
                 "server can't start there. Stop that program, or set another port in "
                 "config/settings.yaml (leads.port).")
    else:
        st.write("**Local page server:** not running. It shows built pages with the mock lead "
                 "form on this computer only.")
        if st.button("Start local page server", key="btn_serve",
                     help="Runs `python -m pipeline.run serve` (127.0.0.1 only). Nothing leaves "
                          "this computer; test entries only."):
            start_run("serve", [PY, "-m", "pipeline.run", "serve"])
    run_panel("serve")
    st.subheader("Leads (mock)")
    names = {p["slug"]: p.get("name") or p["slug"]
             for p in programmes()}
    st.html(leads_view.leads_html(leads_view.load(ROOT), names))
    st.subheader("Review decisions")
    rows = data.load_decisions(REVIEWS)
    if rows:
        st.dataframe(pd.DataFrame(rows), **WIDE)
    else:
        st.info("None yet.")


SCREENS = {"how": ("How it works", how_it_works_screen),
           "pages": ("Overview", overview_screen), "workspace": ("Page workspace", workspace_screen),
           "rules": ("Rules & knowledge", rules_screen), "system": ("System", system_screen)}

st.html(theme.workbench_css(theme.load_tokens()))     # IU tokens from templates/page.css

# Links (sidebar, chips, page links) are full page loads, so each starts a new session: read
# the URL once per session. Later reruns (widgets) keep their own state.
if not st.session_state.get("_nav_from_url"):
    nav = theme.resolve_nav(dict(st.query_params), SCREENS,
                            {s["key"] for s in workflow.load_steps()})
    st.session_state.update(screen=nav["screen"], open_step=nav["open_step"],
                            pid=nav["pid"], page_key=nav["key"], _nav_from_url=True,
                            ask=nav["ask"], ask_programme=nav["programme"], ask_parent=nav["parent"],
                            pz_view=nav["view"])
    if nav["page"]:
        st.session_state["page"] = nav["page"]
screen = st.session_state["screen"] if st.session_state.get("screen") in SCREENS else "how"
nav_slot = st.sidebar.empty()


def draw_nav() -> None:
    """Sidebar links + URL from the current state. Drawn before the screen (so a running or
    crashing screen never hides them) and again after it (a page just picked)."""
    page, step = st.session_state.get("page"), st.session_state.get("open_step")
    pid = st.session_state.get("pid") if screen == "workspace" else None
    st.query_params.from_dict({"screen": screen, **({"page": page} if page else {}),
                               **({"pid": pid} if pid else {}),
                               **({"step": step} if step and screen == "workspace" else {}),
                               **({"view": st.session_state["pz_view"]}
                                  if screen == "workspace" and page and st.session_state.get("pz_view") else {})})
    nav_slot.html(theme.nav_html({k: label for k, (label, _) in SCREENS.items()}, screen,
                                 page, step))


theme.render_with_nav(draw_nav, SCREENS[screen][1])
