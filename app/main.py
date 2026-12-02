"""IU Programme Page Workbench v2 (Handover §10 "Workbench v2").

Run: .venv/bin/streamlit run app/main.py
Organised around building a page: pick a page, follow its 8 steps, see the checks on the page.
"""
from __future__ import annotations

import json
from datetime import date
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
from app import (briefs, monitor, page_checks, pages_index, data, facts as factsdb, keywords as kwdb, rationale,  # noqa: E402
                 exception_view, overview, page_picker, patterns as patterndb, refresh_view, review,
                 spend_view,
                 rules as rulesdb, theme, workflow)
from app.annotate import annotate  # noqa: E402
from pipeline.checks.text import (check_glossary, explain,  # noqa: E402
                                  load_explanations, load_glossary, load_rules,
                                  run_text_checks)
from pipeline.checks.text import status as check_status  # noqa: E402

SOURCES = ROOT / "data" / "sources"
FACTS = ROOT / "data" / "facts"
PAGES = ROOT / "data" / "pages"
REVIEWS = ROOT / "data" / "reviews" / "decisions.jsonl"
RULE_LOG = ROOT / "data" / "reviews" / "rule_changes.jsonl"
FACT_LOG = ROOT / "data" / "reviews" / "fact_changes.jsonl"
EXAMPLES = ROOT / "tests" / "rule_examples.yaml"
RUNS = ROOT / "data" / "runs"
PROGRAMMES = ROOT / "config" / "programmes.yaml"
PY = sys.executable
ICON = {"done": "✅", "todo": "⬜", "failed": "❌", "not_built": "○"}
WIDE = {"hide_index": True, "width": "stretch"}

st.set_page_config(page_title="IU Workbench", layout="wide")


# ---------- helpers ----------

def load_yaml(rel: str) -> dict:
    return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8")) or {}


def programmes() -> list[dict]:
    return load_yaml("config/programmes.yaml").get("programmes", [])


def start_run(kind: str, args: list[str]) -> None:
    """Start a pipeline command in the background (bug fix 2026-12-02: the app never waits on
    a run). One run per kind at a time; run_panel shows its live log."""
    if data.start_run(RUNS, kind, args) is None:
        if data.run_status(RUNS, kind)["running"]:
            st.warning(f"A {kind} run is already going. Its log is below.")
        else:
            st.error(f"Could not start {kind}: the command didn't launch. Nothing was changed.")
            return
    st.session_state[f"_watch_{kind}"] = True


@st.fragment(run_every=2)
def run_panel(kind: str) -> None:
    """Live log of a background run, refreshed every 2 s without blocking the app. When the
    run ends, the whole screen reloads once so strip and inbox show the outcome."""
    s = data.run_status(RUNS, kind)
    watching = st.session_state.get(f"_watch_{kind}")
    if s["running"]:
        st.info(f"{kind} is running. You can switch screens; it keeps going.")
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
        (st.success if code == 0 else st.error)(
            f"{kind}: {tail}" if code == 0 else f"{kind}: failed (exit {code}) · {tail}")


def all_checks(html: str, slug: str) -> list:
    """Every check we have today, for one page."""
    return (run_text_checks(html, load_rules())          # keywords: research picks minus drops
            + [check_glossary(html, load_glossary()), kwdb.keyword_check(html, slug)])


def review_form(target_type: str, target_id: str, key: str, source_hash: str | None = None):
    with st.form(f"review_{key}"):
        c1, c2 = st.columns(2)
        decision = c1.radio("Decision", data.DECISIONS, horizontal=True)
        cls = c2.selectbox("This is about a…", data.CLASSES)
        comment = st.text_area("Comment (required for reject)")
        if st.form_submit_button("Save decision"):
            try:
                data.add_decision(REVIEWS, target_type, target_id, decision, cls, comment,
                                  source_hash=source_hash)
                st.success("Saved.")
            except ValueError as e:
                st.error(str(e))


# ---------- screen 1: pages ----------

def overview_screen() -> None:
    """Overview (Part 1 step 4, approved by the user via Control 2026-12-02): a pages table with
    filters (only what's relevant by default), counts, budget, what waits for the user (decided in
    place), patterns with their proof, activity. No programme is pre-listed."""
    progs = programmes()
    summaries = []
    for p in progs:
        try:
            summaries.append(overview.programme_summary(p, ROOT))
        except (OSError, ValueError, TypeError, KeyError) as err:  # one broken programme never hides the rest
            st.warning(f"{p.get('name', p.get('slug'))}: could not be read ({err}).")
    readable = [p for p in progs if p["slug"] in {s["slug"] for s in summaries}]
    t = overview.totals(summaries)
    last = max((s["last_run"] for s in summaries if s["last_run"]), default=None)
    st.html("<p class='wb-eyebrow'>Overview</p>")
    st.title("Pages")
    st.caption(f"Agents: last activity {exception_view.when(last) if last else 'none yet'} · "
               f"{t['programmes']} programmes · {t['built']} pages built")
    waits_panel(summaries)                       # the user 2026-12-02: "further up"
    budget = overview.budget(ROOT)
    st.html(overview.kpis_html(t, budget))
    request_chat_panel(readable)

    left, right = st.columns([3, 2], gap="large")
    with left:
        pages_table_panel(readable)
    with right:
        st.subheader("Patterns across pages")
        pats = patterndb.diagnosis_patterns(ROOT, slugs=[s["slug"] for s in summaries])
        if not pats:
            st.html("<p class='wb-notrun'>No pattern across pages yet.</p>")
        for pat in pats:
            st.html(overview.patterns_html([pat]))
            with st.expander(f"Proof: {pat['pages']} pages"):
                st.caption(pat["why"])
                st.dataframe(pd.DataFrame([{
                    "Programme": x["programme"], "Page": x["label"],
                    "Rounds with it": ", ".join(map(str, x["rounds"])),
                    "Now": "still failing" if x["still_failing"] else "fixed",
                    "Example": x["cause"]} for x in pat["proof"]]), **WIDE)
        st.subheader("Budget")
        st.write("Keyword volumes (paid): " + overview.money_line(budget))
        st.caption(f"Model calls run on the Claude Code login: no API bill. "
                   f"{budget['cached_answers']} answers cached; repeat runs reuse them.")
        st.subheader("Recent agent activity")
        st.html(overview.activity_html(overview.activity(readable, ROOT)))


def request_chat_panel(progs: list[dict]) -> None:
    """Part 1 step 6: the request chat (Sonnet). Asks new or improve, finds the page by URL or
    search, infers what it can, proposes defaults and saves only after the user confirms."""
    from app import request_agent
    from pipeline.build.request import load_page_types
    from pipeline.llm import claude_code_runner
    rows = pages_index.list_pages(progs, ROOT)
    pt = load_page_types(ROOT)
    ask = st.session_state.pop("ask", None)
    if ask or "chat" not in st.session_state:
        chat = request_agent.Chat(pt, rows, runner=claude_code_runner,
                                  model=load_yaml("config/models.yaml")["agents"]["request_agent"])
        chat.state = request_agent.preset(ask, st.session_state.get("pid"),
                                          st.session_state.pop("ask_programme", None),
                                          st.session_state.pop("ask_parent", None), rows)
        st.session_state["chat"] = chat
    chat = st.session_state["chat"]
    chat.rows = rows
    with st.container(key="wb-ask"):
        st.markdown("**Add or improve a page**")
        st.caption("Tell the agent what you need. It asks back when something is unclear and "
                   "never adds facts: those come only from sources.")
        if chat.state:
            st.caption("Starting from: " + request_agent.summary(chat.state, pt, rows).split("\n")[0])
        for said, reply in chat.history:
            st.chat_message("user").write(said)
            st.chat_message("assistant").write(reply)
        text = st.chat_input("e.g. “Make the Fernstudium page more about part-time study”",
                             key="ask-input")
        if text:
            with st.spinner("The agent is reading your request…"):
                chat.say(text)
            st.rerun()
        if chat.state and not request_agent.missing(chat.state, pt):
            st.markdown("**Confirm**")
            st.text(request_agent.summary(chat.state, pt, rows))
            if chat.state["mode"] == "improve":
                role = st.selectbox("Who asks for it (a role, never a name)",
                                    briefs.load_roles(ROOT / "config" / "briefs.yaml"), key="ask-role")
                if st.button("Save this wish for the page", type="primary", key="ask-save",
                             help="Saved as a writer instruction (never a fact); the next "
                                  "rebuild of this page uses it."):
                    row = next(r for r in rows if r["page_id"] == chat.state["page"])
                    try:
                        briefs.add_instruction(ROOT, row["programme"], chat.state["goal"],
                                               row["scope"], role,
                                               briefs.load_roles(ROOT / "config" / "briefs.yaml"),
                                               load_yaml("config/fact_fields.yaml"),
                                               request_id=row["page_id"])
                    except ValueError as err:
                        st.error(f"Not saved: {err}.")
                    else:
                        st.success("Saved. The next rebuild of this page uses it.")
                        del st.session_state["chat"]
            elif isinstance(chat.state.get("parent"), dict):
                st.caption("A new programme starts with the programme form below; then add "
                           "its pages here.")
            elif (prow := next((r for r in rows if r["page_id"] == chat.state.get("parent")), None)) \
                    and prow.get("registry_broken"):
                st.error(prow["registry_broken"] + " New pages can't be saved until it is fixed.")
            elif st.button("Save this new page", type="primary", key="ask-save-new",
                           help="Adds it to the page tree under the chosen page; the agents "
                                "build it on the next rebuild. Logged as your decision."):
                from pipeline import registry
                try:
                    if registry.get(chat.state["parent"], root=ROOT) is None:
                        raise ValueError("the parent page isn't in the page list yet; it appears "
                                         "after the programme's next sync")
                    entry = request_agent.save_new(chat.state, pt, registry.add_page, ROOT)
                except (ValueError, OSError) as err:
                    st.error(f"Not saved: {err}.")
                else:
                    st.success(f"Added “{chat.state['label']}” to the page tree.")
                    st.html(f"<a href='?screen=workspace&amp;page={escape(quote(entry['programme'], safe=''))}"
                            f"&amp;pid={escape(quote(entry['id'], safe=''))}' target='_self'>Open the new page</a>")
                    del st.session_state["chat"]
        if chat.history or chat.state:
            if st.button("Start over", key="ask-reset", help="Clears this conversation; nothing saved is changed."):
                del st.session_state["chat"]
                st.rerun()
        with st.expander("+ New programme (form)"):     # until the registry saves new programmes
            new_page_form()


def pages_table_panel(progs: list[dict]) -> None:
    rows = pages_index.list_pages(progs, ROOT)
    st.subheader("Pages")
    names = {p["slug"]: p.get("name") or p["slug"] for p in progs}
    c = st.columns([2, 2, 2, 3])
    prog = c[0].selectbox("Programme", [None, *names], format_func=lambda s: names.get(s, "All"),
                          key="ov-f-prog")
    ptype = c[1].selectbox("Type", [None, *sorted({r["page_type"] for r in rows})],
                           format_func=lambda s: s.replace("_", " ") if s else "All", key="ov-f-type")
    status = c[2].selectbox("Status", [None, *sorted({r["status"] for r in rows})],
                            format_func=lambda s: s or "All", key="ov-f-status")
    search = c[3].text_input("Search", key="ov-f-q", placeholder="page or programme")
    show_all = st.toggle("Show all pages", key="ov-f-all",
                         help="Off: only pages that aren't released, have open items, or are out of date "
                         "(known only for pages built with source tracking).")
    for msg in sorted({r["registry_broken"] for r in rows if r.get("registry_broken")}):
        st.error(msg)
    shown = pages_index.filter_pages(rows, prog, ptype, status, search, show_all)
    st.caption(f"{len(shown)} of {len(rows)} pages")
    if not shown:
        st.html(overview.pages_html([]))
    filtered = bool(prog or ptype or status or search.strip())
    ids = {r["page_id"] for r in shown}
    groups = [g for g in pages_index.group_by_programme(rows)      # counts over all its pages
              if any(r["page_id"] in ids for r in g["rows"])]
    for g in groups:                              # the user 2026-12-02: "group it into the programmes"
        mine = [r for r in g["rows"] if r["page_id"] in ids]
        more = "" if len(mine) == len(g["rows"]) else f" · {len(mine)} shown"
        with st.expander(f"**{g['name']}** · {g['summary']}{more}", expanded=filtered or len(groups) == 1):
            st.html(overview.pages_html(mine, show_programme=False))


def waits_panel(summaries: list[dict]) -> None:
    """At the top of the Overview (the user 2026-12-02). Plain buttons on each card; a reason is
    optional and sits in a small 'Add a note' field; a comment needs text."""
    cards = overview.waits_across(summaries)
    st.subheader(f"Waits for you ({len(cards)})" if cards else "Waits for you")
    if not cards:
        st.write("Nothing waits for you: the agents decided everything so far.")
    by_id = {e["id"]: (s["slug"], e) for s in summaries for e in s["exceptions"]}
    SHOWN = 4                                     # the rest one click away: the screen stays short
    for c in cards[:SHOWN]:
        _wait_card(c, by_id)
    if len(cards) > SHOWN:
        with st.expander(f"Show {len(cards) - SHOWN} more"):
            for c in cards[SHOWN:]:
                _wait_card(c, by_id)


def _wait_card(c: dict, by_id: dict) -> None:
    items = [by_id[x] for x in c["ids"] if x in by_id]
    ident = c["ids"][0] if c["ids"] else f"{c['slugs'][0]}-{c.get('page', '')}"
    with st.container(key=f"wb-exc-ov-{ident}"):
        text, act = st.columns([3, 2], vertical_alignment="center")
        text.html(f"<p class='wb-eyebrow'>{escape(' · '.join(c['programmes']))}</p>"
                  f"<p class='wb-small'>{escape(c['title'])}</p>")
        if not items:
            page = f"&amp;key={quote(c['page'], safe='')}" if c.get("page") else ""
            act.html(f"<a href='?screen=workspace&amp;page={escape(quote(c['slugs'][0], safe=''))}"
                     f"{page}' target='_self'>Open this page to decide</a>")
            return
        _decision_buttons(act, items, f"ov-{ident}")


def _decision_buttons(where, items: list[tuple[str, dict]], key: str) -> None:
    """Plain buttons (the user 2026-12-02: not every decision needs a comment); an optional
    note in a small popover. No label is ever cut."""
    note_key = f"{key}-note"
    try:
        bar = where.container(horizontal=True)
    except TypeError:
        bar = where.container()
    for choice, label, tip in pages_index.choices_for(items[0][1]):
        if choice != "comment" and bar.button(label, key=f"{key}-{choice}", help=tip):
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


def _brief_inputs(key: str, prefill: dict | None, fields: list[dict]) -> dict:
    """The programme-brief inputs (inside a form), prefilled from an existing brief."""
    pre = prefill or {}
    label_of = {f["key"]: f["label"] for f in fields}
    roles = [""] + briefs.load_roles()
    b1, b2 = st.columns(2)
    provided_by = b1.selectbox("Provided by (role)", roles,
                               index=roles.index(pre["provided_by"])
                               if pre.get("provided_by") in roles else 0, key=f"{key}_by",
                               help="A role or team at IU, never a person's name. "
                                    "Roles: config/briefs.yaml")
    try:
        at = date.fromisoformat(str(pre.get("provided_at"))) if pre.get("provided_at") else None
    except ValueError:
        at = None
    provided_at = b2.date_input("Provided on", value=at, format="YYYY-MM-DD", key=f"{key}_at")
    pre_rows = [{"field": label_of.get(k, k), "study model": r.get("model") or "",
                 "statement": r.get("text", "")}
                for k, rows in (pre.get("fields") or {}).items() for r in rows
                if k in label_of]
    models = sorted({r["study model"] for r in pre_rows if r["study model"]})
    model_text = st.text_input("Study models (comma separated)", value=", ".join(models),
                               placeholder="e.g. fernstudium, duales-studium", key=f"{key}_models")
    st.caption("One row per statement, written as IU states it (the pipeline quotes it word "
               "for word). Leave the study model empty when it holds for all. Fields: "
               + " · ".join(f["label"] + (f" ({f['hint']})" if f["hint"] else "") for f in fields))
    cols = ["field", "study model", "statement"]
    rows = st.data_editor(
        pd.DataFrame(pre_rows, columns=cols) if pre_rows
        else pd.DataFrame({c: pd.Series(dtype="str") for c in cols}),
        num_rows="dynamic", key=f"{key}_rows", **WIDE,
        column_config={"field": st.column_config.SelectboxColumn(
            "field", options=list(label_of.values()), required=True)})
    img = pre.get("images") or {}
    mode = st.selectbox("Pictures", briefs.IMAGE_MODES,
                        index=briefs.IMAGE_MODES.index(img.get("mode", "none"))
                        if img.get("mode") in briefs.IMAGE_MODES else 0, key=f"{key}_mode",
                        format_func=lambda m: {
                            "none": "none: IU design without photos (cyan hero, icons)",
                            "upload": "upload: IU's own photos attached to this brief",
                            "pool": "pool: photos from other IU pages, picked by rule",
                            "generate": "generate: AI pictures (not available yet)"}[m])
    topics = st.text_input("Picture topics (only for pool, comma separated)",
                           value=", ".join(img.get("topics") or []), key=f"{key}_topics",
                           placeholder="e.g. campus, studierende, beratung")
    photos = st.file_uploader("Photos (only for upload)", type=["jpg", "jpeg", "png", "webp"],
                              accept_multiple_files=True, key=f"{key}_photos")
    st.caption("One row per photo: its file name, the place on the page, who took it and when, "
               "a German alt text that only describes the picture, and the rights.")
    pcols = ["file name", "slot", "source", "alt", "rights"]
    pre_photos = [{"file name": f.get("file", "").rsplit("/", 1)[-1], "slot": f.get("slot", ""),
                   "source": f.get("source", ""), "alt": f.get("alt", ""),
                   "rights": f.get("rights", "")} for f in img.get("files") or []]
    photo_rows = st.data_editor(
        pd.DataFrame(pre_photos, columns=pcols) if pre_photos
        else pd.DataFrame({c: pd.Series(dtype="str") for c in pcols}),
        num_rows="dynamic", key=f"{key}_photo_rows", **WIDE,
        column_config={"slot": st.column_config.SelectboxColumn(
            "slot", options=list(briefs.SLOTS), required=True)})
    return {"provided_by": provided_by, "provided_at": provided_at, "models": model_text,
            "rows": rows, "mode": mode, "topics": topics,
            "photos": {briefs.safe_name(p.name): p.getvalue() for p in photos or []},
            "photo_rows": photo_rows, "label_to_key": {v: k for k, v in label_of.items()}}


def new_page_form() -> None:
    """Step 1 'Define a new page' (2026-12-02): an existing iu.de page and/or a programme brief
    (data/briefs/<slug>.yaml) that the pipeline quotes like a page."""
    fact_fields = load_yaml("config/fact_fields.yaml")
    fields = briefs.brief_fields(fact_fields)
    with st.form("new_page"):
        c1, c2 = st.columns(2)
        new_slug = c1.text_input("Short name (slug)", placeholder="e.g. informatik")
        name = c2.text_input("Name", placeholder="e.g. Informatik")
        degree = c1.text_input("Degree", placeholder="e.g. B.Sc.")
        hub = c2.text_input("Existing iu.de page (optional)",
                            help="Leave empty for a new programme without a public page; "
                                 "then fill in the programme brief below.")
        st.html("<p class='wb-eyebrow'>Programme brief (needed without an iu.de page)</p>")
        raw = _brief_inputs("new", None, fields)
        if st.form_submit_button("Add page"):
            brief, photos, err = briefs.collect_brief(new_slug, name, degree, raw)
            if err:
                st.error(err)
                return
            try:
                briefs.add_programme_with_brief(
                    ROOT, slug=new_slug, name=name, degree=degree, hub=hub, brief=brief,
                    photos=photos, fact_fields=fact_fields,
                    sources_cfg=load_yaml("config/sources.yaml"))
            except ValueError as e:
                st.error(str(e))
                return
            st.success(f"Added {name}" + (" with its brief" if brief else "")
                       + ". Open it and click Create page.")


REFRESH_CFG = ROOT / "config" / "refresh.yaml"


def _log_switch(slug: str, subject: str, mode: str) -> None:
    decisionlog.append_decision(
        DECISIONS, slug, step="research", subject=subject, action=f"auto_refresh_{mode}",
        who="user", evidence={"file": "config/refresh.yaml", "mode": mode},
        reason=f"The user set the daily source check to '{mode}'.")


def _apply_switch(slug: str | None, widget_key: str, to_mode) -> None:
    """on_change: runs only on a real click, so a hand edit of the file is never overwritten."""
    mode = to_mode(st.session_state[widget_key])
    try:
        refresh_view.set_auto_refresh(REFRESH_CFG, slug, mode)
        _log_switch(slug or "all-programmes", f"auto_refresh:{slug}" if slug else "auto_refresh",
                    mode)
    except ValueError as e:
        st.session_state["_switch_error"] = str(e)


def refresh_switch(slug: str) -> None:
    """Per page: check its sources daily? use the global setting / on / off (default: global,
    which is off). A refresh that changes the page makes a new version that waits for the
    user's Publish click (local only)."""
    state = refresh_view.auto_refresh_state(REFRESH_CFG, slug)
    labels = {"global": f"Use the setting for all pages (now {'on' if state['global'] else 'off'})",
              "on": "On: check this page's sources every day",
              "off": "Off: never check automatically"}
    key = f"refresh_{slug}_{state['mode']}_{state['global']}"     # follows the file
    st.selectbox("Check sources daily", list(labels), format_func=labels.get,
                 index=list(labels).index(state["mode"]), key=key,
                 on_change=_apply_switch, args=(slug, key, lambda m: m),
                 help="A change found by the daily check becomes a new version that waits "
                      "for your Publish click (local only: nothing goes to iu.de); the live "
                      "page never changes by itself.")
    if err := st.session_state.pop("_switch_error", None):
        st.error(err)


def edit_brief_form(prog: dict) -> None:
    """Improve an existing programme (2026-12-02): add or edit the brief that supplements its
    IU page. Logged who=user; Create page uses it on the next run."""
    slug = prog["slug"]
    fact_fields = load_yaml("config/fact_fields.yaml")
    fields = briefs.brief_fields(fact_fields)
    current = briefs.load_brief(ROOT, slug)
    folder = ROOT / "data" / "briefs" / slug
    stored = {p.name for p in folder.glob("*") if p.is_file()} if folder.is_dir() else set()
    with st.expander("Edit programme brief" if current else "Add a programme brief"):
        st.caption("IU-internal facts the IU page lacks, and the picture choice. Only fields IU "
                   "itself can prove; outside-world claims need an official source.")
        with st.form(f"brief_{slug}"):
            raw = _brief_inputs(f"edit_{slug}", current, fields)
            if st.form_submit_button("Save brief"):
                brief, photos, err = briefs.collect_brief(slug, prog["name"],
                                                          prog.get("degree", ""), raw, stored)
                if err or not brief:
                    st.error(err or "Fill in at least one statement.")
                    return
                try:
                    briefs.edit_brief(ROOT, brief, photos=photos, fact_fields=fact_fields)
                except ValueError as e:
                    st.error(str(e))
                    return
                st.success("Brief saved and logged. Click Create page to use it.")


# ---------- screen 2: page workspace ----------

def workspace_screen() -> None:
    """Page workspace (Part 1 step 5, mock page_tree_workspace_v1 approved by the user
    2026-12-02, check rows failed first): the page tree on the left, the selected page or
    programme on the right. No programme is picked by default."""
    progs = {p["slug"]: p for p in programmes()}
    if not progs:
        st.info("No programme yet. Add one from the Overview.")
        return
    rows = pages_index.list_pages(list(progs.values()), ROOT)
    slug = st.session_state.get("page") if st.session_state.get("page") in progs else None
    pid = st.session_state.get("pid")
    if not pid and st.session_state.get("page_key") and slug:        # link by page key
        pid = next((r["page_id"] for r in rows if r["programme"] == slug
                    and r["key"] == st.session_state["page_key"]), None)
    row = next((r for r in rows if r["page_id"] == pid), None)
    if row:
        slug = row["programme"]
    st.session_state.update(page=slug, pid=row["page_id"] if row else None)
    left, right = st.columns([2, 5], gap="medium")
    with left:
        st.html("<p class='wb-eyebrow'>Pages</p>")
        q = st.text_input("Search pages", key="ws-q", label_visibility="collapsed",
                          placeholder="Search pages…")
        if q.strip():
            hits = pages_index.filter_pages(rows, search=q, show_all=True)
            st.html("".join(
                f"<a class='wb-tnode' href='?screen=workspace&amp;page={escape(quote(h['programme'], safe=''))}"
                f"&amp;pid={escape(quote(h['page_id'], safe=''))}' target='_self'>"
                f"<span>{escape(h['programme_name'])} · {escape(h['label'])}</span></a>" for h in hits)
                or "<p class='wb-notrun'>No page matches.</p>")
        else:
            with st.container(height=560, border=False):     # scrolls on its own: the page
                st.html(page_checks.tree_html(page_checks.tree_nodes(rows), slug,  # stays short
                                              row["page_id"] if row else None))
    with right:
        if row:
            page_detail(progs[slug], row)
        elif slug:
            programme_detail(progs[slug], [r for r in rows if r["programme"] == slug])
        else:
            st.subheader("Pick a page in the tree")
            st.caption("Every programme and page is in the tree on the left. Open a programme "
                       "to see its pages, or search.")
    if row:                     # full content width (the user 2026-12-02: "the preview is too small")
        st.subheader("The page")
        page_preview(progs[slug], row)


def programme_detail(prog: dict, rows: list[dict]) -> None:
    """A programme node shows only an aggregate; the checks are on each page."""
    slug = prog["slug"]
    node = page_checks.tree_nodes(rows)[0] if rows else {"summary": "no pages yet"}
    broken = next((r["registry_broken"] for r in rows if r.get("registry_broken")), None)
    if broken:
        st.error(broken)
    st.html(f"<p class='wb-eyebrow'>Programme</p>")
    st.header(f"{prog['name']} ({prog.get('degree', '')})")
    st.caption(f"{node['summary']} · " + monitor.run_line(monitor.agent_rows(slug, ROOT)))
    create_page_button(slug)
    blocked = [r for r in rows if r["status"] != "removed"
               and (r["status"] in page_checks.BLOCKED or r["open_items"])]
    if blocked:
        st.markdown("**Blocked pages**")
        st.html("<ul class='wb-feed'>" + "".join(
            f"<li><a href='?screen=workspace&amp;page={escape(quote(slug, safe=''))}"
            f"&amp;pid={escape(quote(r['page_id'], safe=''))}' target='_self'>{escape(r['label'])}</a>"
            f" · {escape(r['status'])}"
            + (f" · {len(r['open_items'])} open item(s)" if r["open_items"] else "") + "</li>"
            for r in blocked) + "</ul>")
    log, _broken = decisionlog.load_decisions_safe(DECISIONS, slug)
    open_exc = decisionlog.open_exceptions(log or [])
    exception_inbox(prog, open_exc)
    with st.expander("Programme steps: brief, sources, facts, keywords"):
        steps = workflow.load_steps()
        status = workflow.page_progress(prog, steps, SOURCES, FACTS, PAGES)["steps"]
        st.caption(refresh_view.last_checked_text(slug, ROOT, refresh_view.refresh_api()[0]))
        open_step = st.session_state.get("open_step")
        st.html(workflow.progress_strip_html(slug, steps, status, step_lines(prog, open_exc),
                                             {e["step"] for e in open_exc}, open_step))
        step = next((x for x in steps if x["key"] == open_step), None)
        if step:
            st.markdown(f"**{step['name']}**")
            step_panel(step, prog)


ICON = {"fail": "✕", "not_run": "○", "note": "!", "pass": "✓"}


def page_detail(prog: dict, row: dict) -> None:
    slug = prog["slug"]
    rep = page_picker._report(row["path"].parent) if row["path"] else None
    from pipeline.checks.lighthouse import load_result
    lh = load_result(row["path"].parent) if row["path"] else None
    recheck, sha = None, None
    if row["path"]:
        import hashlib
        try:
            sha = hashlib.sha256(row["path"].read_bytes()).hexdigest()
            recheck = json.loads((row["path"].parent / "recheck.json").read_text("utf-8"))
        except (OSError, ValueError):
            recheck = None
    checks = page_checks.check_rows(rep, lh, load_yaml("config/lighthouse.yaml"), recheck, sha)
    n = {k: sum(c["status"] == k for c in checks) for k in ICON}
    st.html(f"<p class='wb-eyebrow'>{escape(prog['name'])} › {escape(row['label'])}</p>")
    st.header(row["label"])
    score = f" · score {row['score']:.1f}" if isinstance(row.get("score"), (int, float)) else ""
    built = rep.get("built_at") if isinstance(rep, dict) else None
    st.caption(f"{row['page_type'].replace('_', ' ')} · {row['status']}{score}"
               + (f" · built {exception_view.when(built)} by the agents" if built else "")
               + f" · {n['fail']} failing, {n['not_run']} not run")
    if row.get("stale") is True:
        st.warning(f"Out of date: {row.get('stale_reason') or 'a source changed since the build'}")
    elif row.get("stale") is None and row["built"]:
        st.caption("Freshness: not run (built before source tracking).")
    try:
        bar = st.container(horizontal=True)
    except TypeError:                       # older Streamlit: one per line
        bar = st.container()
    b = [bar] * 4
    if isinstance(recheck, dict):
        st.caption((f"Re-checked {exception_view.when(recheck.get('checked_at'))}: "
                    f"{len(recheck.get('failed') or [])} failed, {len(recheck.get('not_run') or [])} not run.")
                   if recheck.get("page_sha256") == sha else
                   "An older re-check exists, made before this version of the page: not used.")
    pid = row["page_id"]
    if row.get("registry_broken"):
        st.error(row["registry_broken"] + " Rebuild and re-check are off until it is fixed.")
    off = row["status"] in ("removed", "waits for your decision") or bool(row.get("registry_broken"))
    if b[0].button("Rebuild this page", key="pd-rebuild", disabled=off,
                   help="Writer + reviser run again on this page only (model calls on the "
                        "Claude Code login). Off for a page that isn't in the build."):
        start_run(f"rebuild-{pid}", [PY, "-m", "pipeline.run", "build", "--page", pid])
    if b[1].button("Re-run checks on this page", key="pd-recheck",
                   disabled=not row["built"] or bool(row.get("registry_broken")),
                   help="Runs every check again on the page as it is, Lighthouse included "
                        "(about 40 s). No new text, no model call."):
        start_run(f"recheck-{pid}", [PY, "-m", "pipeline.run", "recheck", "--page", pid])
    b[2].link_button("Improve with the agent", f"?screen=pages&ask=improve&pid={quote(row['page_id'], safe='')}",
                     help="Opens the request chat about this page.")
    if row["page_type"] in ("study_model", "variant"):
        if row["status"] in ("removed", "waits for your decision"):
            if b[3].button("Add this page to the build", key="pd-add",
                           help="The agents build it on the next programme rebuild; logged as your decision."):
                _set_page_switch(slug, row, True)
        elif b[3].button("Remove this page from the build", key="pd-rm",
                         help="The agents stop building it; logged as your decision."):
            _set_page_switch(slug, row, False)
    for e in row["open_items"]:
        with st.container(key=f"wb-exc-pd-{e['id']}"):
            text, act = st.columns([3, 2], vertical_alignment="center")
            text.html(f"<p class='wb-small'><b>Waits for you:</b> {escape(e.get('reason', ''))}</p>")
            _decision_buttons(act, [(slug, e)], f"pd-{e['id']}")
    for kind in (f"rebuild-{pid}", f"recheck-{pid}"):
        if st.session_state.get(f"_watch_{kind}") or st.session_state.get(f"_done_{kind}"):
            run_panel(kind)
    # Compact checks (the user 2026-12-02): one summary line; only failures open; all on a click.
    st.subheader("Checks on this page")
    st.html(page_checks.summary_html(checks))
    for c in [c for c in checks if c["status"] == "fail"]:
        title = f"{ICON[c['status']]} {c['label']}" + (f" · {c['checked']}" if c["checked"] else "")
        with st.expander(title, expanded=True):
            parts = []
            if c["why"]:
                parts.append(("Why", c["why"]))
            if c["evidence"]:
                parts.append(("Evidence", " · ".join(map(str, c["evidence"][:5]))))
            if c["history"]:
                parts.append(("Auto-fix history", " · ".join(c["history"])))
            parts.append(("What happens next", c["next"]))
            st.html("<dl class='wb-check'>" + "".join(
                f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in parts) + "</dl>")
    with st.expander(f"All {len(checks)} checks"):
        st.html(page_checks.rows_html(checks))
    if row["page_type"] == "overview":
        why_this_page(slug)


def page_preview(prog: dict, row: dict) -> None:
    """The only dropdown left: which view of this page (ours, today's iu.de, side by side)."""
    slug = prog["slug"]
    own = [s for s in data.list_sources(SOURCES) if s["programme"] == slug and s["status"] == "ok"]
    try:
        from pipeline.build.request import load_layers
        layers = load_layers(slug, ROOT)
    except (OSError, ValueError):
        layers = None
    pages = {p["key"]: p for p in page_picker.our_pages(slug, ROOT, layers, own, None)}
    page = pages.get(row["key"]) or {}
    before = next((s for s in own if s["id"] == page.get("before")), None)
    view = st.selectbox("View", ["Our page", "Before: today's iu.de page", "Side by side"],
                        key=f"view-{row['page_id']}", label_visibility="collapsed")

    def ours():
        if row["path"]:
            show_annotated(row["path"].read_text(encoding="utf-8"), "", slug,
                           f"page:{slug}:{row['key']}", None, row["page_type"])
        else:
            st.info("Not built yet: no page to show.")

    def theirs():
        if not before:
            st.html("<p class='wb-notrun'>not run: no saved iu.de page for this one.</p>")
            return
        src = data.load_source(SOURCES, before["id"])
        show_annotated(src["html"], src["meta"].get("url", ""), slug, before["id"],
                       src["meta"].get("hash"), row["page_type"])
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


def _set_page_switch(slug: str, r: dict, build: bool) -> None:
    from pipeline import page_selection
    try:
        page_selection.set_switch(slug, r["page_type"], r["scope"], build, "", ROOT, DECISIONS)
    except (OSError, ValueError) as err:
        st.error(f"Not saved: {err}")
        return
    st.rerun()


RATIONALE_LABEL = {"keywords": "Keywords", "sections": "Sections", "facts": "Facts",
                   "decisions": "Decisions", "checks": "Checks"}


def why_this_page(slug: str) -> None:
    """Between the strip and the preview (Stefan, 2026-12-02): 5-line TL;DR always visible,
    the full report one click away. Source: data/pages/<slug>/rationale.json."""
    r = rationale.load_rationale(slug, PAGES)
    with st.container(key="wb-why"):
        st.html("<p class='wb-eyebrow'>Why this page</p>")
        if r["status"] != "ok":
            st.html(f"<span class='wb-notrun'>⚪ not run: {escape(r['missing'])}</span>")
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


def step_panel(step: dict, prog: dict) -> None:
    key = step["key"]
    if not step["built"]:
        st.caption(f"Comes in phase {step['phase']}.")
    if key == "define":
        st.write(f"Hub page: {prog.get('hub_url') or '— (new programme, needs a brief)'}")
        refresh_switch(prog["slug"])
        edit_brief_form(prog)
    elif key == "research":
        own = [s for s in data.list_sources(SOURCES) if s["programme"] == prog["slug"]]
        st.write(f"{len(own)} saved pages · {sum(s['status'] != 'ok' for s in own)} broken")
        for s in own:
            st.caption(f"{s['role']} {s['model'] or ''} · {s['fetched_at']} · {s['status']}")
    elif key == "facts":
        decision_log_panel(prog)
    elif key == "seo":
        keyword_panel(prog)


DECISIONS = ROOT / "data" / "decisions"


def create_page_button(slug: str, key: str = "create") -> None:
    """One action for the whole defined process (Stefan, 2026-12-02). Stops only for
    exceptions, which land in the exception inbox."""
    kind = f"create-{slug}"
    c1, c2 = st, st                       # button on its own line: never squeezed
    built = (PAGES / slug / "default.html").exists()
    label, help_text = exception_view.button_label(built)   # "Run again" once the page exists
    if c1.button(label, width="content", key=f"{key}_{slug}", type="primary", help=help_text):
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
             "spend_approval": "Approve spend"}


def _segments() -> dict:
    """Study-model names for scope labels (config/fact_fields.yaml model_url_segments)."""
    return load_yaml("config/fact_fields.yaml").get("model_url_segments") or {}


def _labels(slug: str | None) -> dict:
    """Short page names per scope from the layers file ('Duales myStudium'); {} when none."""
    if not slug:
        return {}
    try:
        from pipeline.build.request import load_layers
        return review.layer_labels(load_layers(slug, ROOT))
    except (OSError, ValueError, ImportError):   # a broken layers file never breaks the page
        return {}


def _facts_doc(slug: str) -> dict:
    path = FACTS / f"{slug}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def step_lines(prog: dict, open_exc: list[dict]) -> dict:
    """One line per step for the progress strip."""
    slug, out = prog["slug"], {}
    sources = data.list_sources(SOURCES)
    own = [s for s in sources if s["programme"] == slug]
    out["define"] = "Page chosen" if prog.get("hub_url") else "New programme"
    out["research"] = workflow.research_line(slug, sources)
    doc = _facts_doc(slug)
    if doc:
        acc = sum(f.get("status") in ("auto_accepted", "approved") for f in doc["facts"])
        n_exc = sum(e["step"] == "facts" for e in open_exc)
        out["facts"] = f"{acc} accepted · {len(doc.get('gaps', []))} gaps" + (
            f" · {n_exc} exception(s)" if n_exc else "")
    kws = kwdb.page_keywords(slug)          # keyword research's picks minus user drops
    out["seo"] = f"{len(kws)} keywords" if kws else "No keyword research yet"
    out["tracking"] = workflow.track_line(slug, load_yaml("config/experiments.yaml"),
                                          ROOT / "data" / "experiments")
    out["write"] = "Page built" if (PAGES / slug / "default.html").exists() else "Not built yet"
    return out


def exception_inbox(prog: dict, open_exc: list[dict]) -> None:
    """Only what the pipeline could not decide, with the evidence and the actions."""
    if not open_exc:
        return
    slug = prog["slug"]
    log = decisionlog.load_decisions(DECISIONS, slug)
    for e in exception_view.merge_causes(open_exc):   # one card per cause
        with st.container(key=f"wb-exc-{e['id']}"):
            st.html(f"<p class='wb-eyebrow'>Exception · {escape(e['step'])}</p>")
            is_version = bool(refresh_view.refreshed_versions([e]))
            st.markdown("**New version ready**" if is_version else
                        f"**{EXC_TITLE.get(e.get('exception_kind'), 'Exception')}**")
            if spend_view.show_reason(e):     # the spend card says the cost itself, once
                st.write(e["reason"])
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
                spend_card(slug, e, "inbox", note)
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
                                       type="primary", disabled=busy,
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
            st.caption("Open one of these official sites, find the page that states it, save "
                       "the page as HTML (browser: File → Save page as) and upload it here. "
                       "Then the page runs again with it.")
            st.markdown(" · ".join(f"[{h}](https://{h}/)" for h in c["proof_hosts"]))
            url = st.text_input("The page's address", key=f"proof_url_{e['id']}",
                                placeholder=f"https://{c['proof_hosts'][0]}/…")
            up = st.file_uploader("Saved page (.html)", type=["html", "htm"],
                                  key=f"proof_file_{e['id']}")
            if st.button("Save proof and run again", key=f"proof_go_{e['id']}",
                         disabled=not (url and up)):
                _save_proof(slug, e, url, up, note, c["proof_hosts"])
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


def _save_proof(slug: str, e: dict, url: str, upload, note: str, hosts: list[str]) -> None:
    """Store the hand-saved page as an independent source (pipeline.fetch.import_source checks
    the host), log it, then start Run again."""
    import tempfile
    from pipeline.fetch import import_source
    body = upload.getvalue() if upload else b""
    if not body.strip():
        st.error("Not saved: the uploaded file is empty.")
        return
    if not exception_view.proof_host_ok(url, hosts):
        st.warning("This site is not one that may prove this fact, so the card will likely "
                   "stay open. Saved anyway if the site is allowed at all.")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / briefs.safe_name(upload.name or "page.html")
            f.write_bytes(body)
            d = import_source(url.strip(), f, load_yaml("config/sources.yaml"), SOURCES,
                              programme=slug)
    except ValueError as err:
        st.error(f"Not saved: {err}")
        return
    except OSError as err:
        st.error(f"Not saved: the file could not be stored ({err.strerror or err}).")
        return
    decisionlog.append_decision(DECISIONS, slug, step=e["step"], subject=e["subject"],
                                action="add_source", who="user",
                                reason=note or "the user saved the proof by hand",
                                evidence={"exception_id": e["id"], "source": d.name,
                                          "url": url.strip()})
    kind = f"create-{slug}"
    if data.start_run(RUNS, kind, [PY, "-m", "pipeline.run", "create", "--programme", slug]):
        st.session_state[f"_watch_{kind}"] = True
        st.success("Proof saved. The page runs again with it; the card closes if the source "
                   "proves the fact.")
    else:
        st.info("Proof saved. A run is already going; the proof is used on the next run "
                "(click Run again when it ends).")


def spend_card(slug: str, req: dict, where: str, note: str | None = None) -> None:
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
    with st.expander("Keywords that need a paid lookup"):
        st.write(", ".join(ev.get("keywords") or []) or "none")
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
                 type="primary",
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
        run_panel(f"keywords-{slug}")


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
    now = decisionlog.latest([d for d in decisionlog.load_decisions(DECISIONS, slug)
                              if d["step"] == "facts"])
    acc = sum(f.get("status") in ("auto_accepted", "approved") for f in facts.values())
    st.write(f"**{acc} accepted** · {sum(f.get('status') == 'rejected' for f in facts.values())} "
             f"rejected or merged · gaps: "
             f"{', '.join(g['field'] for g in doc.get('gaps', [])) or 'none'}")
    rows, labels = [], _labels(slug)
    for subj, d in now.items():
        f = facts.get(subj, {})
        what = (f"{labels.get(f.get('field'), f.get('field'))} · "
                f"{review.scope_label(f, _segments(), labels) or f.get('model') or 'all'}"
                if f else labels.get(subj, subj))
        rows.append({"fact": what, "decision": d["action"], "value": f.get("value", ""),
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


def how_it_works_screen() -> None:
    st.html("<p class='wb-eyebrow'>How it works</p>")
    st.title("The user defines the page and marks it live. Agents do the rest, log why, "
             "and stop only for exceptions.")
    st.caption("Publish is local: no CMS is connected, nothing goes to iu.de.")
    st.html(workflow.how_it_works_html(load_yaml("config/models.yaml")["agents"]))


def rejected_panel(doc: dict) -> None:
    labels = _labels(doc.get("programme"))
    summary = review.rejected_summary(doc)
    for g in summary:
        st.write(f"{g['count']} × {g['why']}")
    rows = [{"why": g["why"], "field": e.get("field"),
             "value": review.value_with_scope(e, _segments(), labels),
             "detail": e.get("problem")} for g in summary for e in g["examples"]]
    st.dataframe(pd.DataFrame(rows), height=220, **WIDE)




def keyword_panel(prog: dict) -> None:
    """Step 4: what keyword research picked for this page and why (data/keywords/<slug>.json).
    No checkboxes, no manual approve: the user only overrules."""
    slug = prog["slug"]
    log = decisionlog.load_decisions(DECISIONS, slug)
    for req in spend_view.all_requests(log, decisionlog.open_exceptions(log)):
        spend_card(slug, req, "step4")
    view = kwdb.keyword_view(slug, None, log)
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


def preview_panel(prog: dict) -> None:
    """'Our page': every page of the tree with its own status and score (the user, 2026-12-02);
    'Before': the iu.de page, preset to the one paired with the page picked in 'Our page'."""
    from pipeline.build.request import load_layers, load_page_types
    slug = prog["slug"]
    own_sources = [s for s in data.list_sources(SOURCES)
                   if s["programme"] == slug and s["status"] == "ok"]
    try:
        layers = load_layers(slug, ROOT)
    except (OSError, ValueError):            # a broken layers file: overview only
        layers = None
    from pipeline import page_selection
    if isinstance(layers, list):
        try:
            page_selection.seed(slug, layers, ROOT)  # first view: today's pages start "on"
        except OSError as err:                       # a read-only folder never breaks the panel
            st.warning(f"Page switches could not be set up: {err.strerror or err}")
    pages = page_picker.our_pages(slug, ROOT, layers, own_sources, load_page_types(ROOT))
    names = review.layer_labels(layers)
    tab_ours, tab_before = st.tabs(["Our page", "Before: today's iu.de page"])
    with tab_ours:
        keys = [p["key"] for p in pages]
        by_key = {p["key"]: p for p in pages}
        pick = st.selectbox("Which page", keys, key=f"ours_{slug}",
                            format_func=lambda k: page_picker.option_label(by_key[k]))
        page = by_key[pick]
        if page["switch"] == "waits":       # said once, in the error colour
            st.html(f"<p class='wb-st-waits'>{escape(page_picker.status_line(page))}</p>")
        else:
            st.caption(page_picker.status_line(page))
        if page["built"]:
            show_annotated(page["path"].read_text(encoding="utf-8"), "", slug,
                           f"page:{slug}:{pick}", None)
        else:
            st.info("This page is not built yet. Run again builds every page of the tree; "
                    "until then, the 'before' tab shows the same checks on today's iu.de page.")
    with tab_before:
        if not own_sources:
            st.info("No saved iu.de page yet. Run step 2 (research).")
            return
        by_url = {page_picker._norm(x.get("url")): str(x.get("scope") or "").strip("/")
                  for x in (layers if isinstance(layers, list) else []) if isinstance(x, dict)}

        def name(s):
            scope = by_url.get(page_picker._norm(s.get("url")))
            if scope is not None:
                return "Overview" if scope == "" else names.get(scope) or scope
            return f"{s['role']} {s['model'] or ''}".strip()
        labels = {s["id"]: name(s) for s in own_sources}
        ids = list(labels)
        paired = page.get("before")
        sid = st.selectbox("Which page", ids, format_func=labels.get, key=f"before_{slug}_{pick}",
                           index=ids.index(paired) if paired in ids else 0)
        src = data.load_source(SOURCES, sid)
        show_annotated(src["html"], src["meta"].get("url", ""), slug, sid,
                       src["meta"].get("hash"))


def show_annotated(html: str, url: str, slug: str, target_id: str, source_hash,
                   page_type: str = "overview") -> None:
    results = page_checks.preview_checks(all_checks(html, slug), page_type)
    st.caption("Checks on the page: green = pass, red = fail, yellow = warning, grey = not "
               "run (input missing). Hover a check in the dark bar for what it checks and "
               "this page's numbers; click it to jump to the first mark.")
    rules = load_rules()
    # annotate() strips every page script and on* attribute; only our own wb-script stays
    st.iframe(annotate(html, url, results, rules), height=1100)
    with st.expander("What the checks mean", expanded=False):
        rows = []
        for r in results:
            try:
                e = explain(r, rules)
            except KeyError:
                e = {"label": r.name, "what": "", "how": "", "threshold": "",
                     "numbers": "", "missing": ""}
            rows.append({"check": e["label"], "result": check_status(r).replace("_", " "),
                         "this page": e["numbers"], "missing input": e["missing"],
                         "what it checks": e["what"], "how": e["how"],
                         "threshold (where set)": e["threshold"],
                         "problems": "; ".join(i for i in r.issues if not i.startswith("not run:"))})
        st.dataframe(pd.DataFrame(rows), **WIDE)


# ---------- screen 3: rules & knowledge ----------



def rules_screen() -> None:
    st.header("Rules & knowledge")
    st.caption("Click Edit on any document to change it in place. Every save is logged "
               "(who, when, what changed).")
    tabs = st.tabs(["Checks", "Style guide", "Glossary", "Word lists", "Keywords",
                    "Page blueprint", "SEO rules", "Design system", "Facts DB", "Patterns",
                    "Change log"])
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
        text_editor("page_blueprint", markdown=True)
    with tabs[6]:
        text_editor("seo_rules", markdown=True)
    with tabs[7]:
        text_editor("design_system", markdown=True)
    with tabs[8]:
        facts_editor()
    with tabs[9]:
        patterns()
    with tabs[10]:
        logs = data.load_decisions(RULE_LOG) + data.load_decisions(FACT_LOG)
        if logs:
            st.dataframe(pd.DataFrame(logs), **WIDE)
        else:
            st.info("No changes yet.")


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
    glob = refresh_view.auto_refresh_state(REFRESH_CFG, "")["global"]
    key = f"refresh_global_{glob}"                               # follows the file
    st.toggle("Check sources daily (all pages)", value=glob, key=key,
              on_change=_apply_switch, args=(None, key, lambda on: "on" if on else "off"),
              help="Off by default. Each page can override this in its step 1. A change found "
                   "by the check becomes a new version that waits for your Publish click (local only).")
    if err := st.session_state.pop("_switch_error", None):
        st.error(err)
    st.caption("Developer things: tests and a full data refresh.")
    for kind, label, args in (("pytest", "Run tests", [PY, "-m", "pytest", "-q", "--color=no"]),
                              ("fetch", "Re-fetch all pages", [PY, "-m", "pipeline.run", "fetch"])):
        run = data.last_run(RUNS, kind)
        st.write(f"**{label}:** " + (f"{'ok' if run['ok'] else 'failed'} · {run['at']}"
                                     if run else "never run here"))
        if st.button(label, key=f"btn_{kind}"):
            start_run(kind, args)
        run_panel(kind)
    st.subheader("Review decisions")
    rows = data.load_decisions(REVIEWS)
    if rows:
        st.dataframe(pd.DataFrame(rows), **WIDE)
    else:
        st.info("None yet.")


SCREENS = {"pages": ("Overview", overview_screen), "workspace": ("Page workspace", workspace_screen),
           "how": ("How it works", how_it_works_screen),
           "rules": ("Rules & knowledge", rules_screen), "system": ("System", system_screen)}

st.html(theme.workbench_css(theme.load_tokens()))     # IU tokens from templates/page.css

# Links (sidebar, chips, page links) are full page loads, so each starts a new session: read
# the URL once per session. Later reruns (widgets) keep their own state.
if not st.session_state.get("_nav_from_url"):
    nav = theme.resolve_nav(dict(st.query_params), SCREENS,
                            {s["key"] for s in workflow.load_steps()})
    st.session_state.update(screen=nav["screen"], open_step=nav["open_step"],
                            pid=nav["pid"], page_key=nav["key"], _nav_from_url=True,
                            ask=nav["ask"], ask_programme=nav["programme"], ask_parent=nav["parent"])
    if nav["page"]:
        st.session_state["page"] = nav["page"]
screen = st.session_state["screen"] if st.session_state.get("screen") in SCREENS else "pages"
nav_slot = st.sidebar.empty()


def draw_nav() -> None:
    """Sidebar links + URL from the current state. Drawn before the screen (so a running or
    crashing screen never hides them) and again after it (a page just picked)."""
    page, step = st.session_state.get("page"), st.session_state.get("open_step")
    pid = st.session_state.get("pid") if screen == "workspace" else None
    st.query_params.from_dict({"screen": screen, **({"page": page} if page else {}),
                               **({"pid": pid} if pid else {}),
                               **({"step": step} if step and screen == "workspace" else {})})
    nav_slot.html(theme.nav_html({k: label for k, (label, _) in SCREENS.items()}, screen,
                                 page, step))


theme.render_with_nav(draw_nav, SCREENS[screen][1])
