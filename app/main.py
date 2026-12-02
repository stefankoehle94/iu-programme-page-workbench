"""IU Programme Page Workbench v2 (Handover §10 "Workbench v2").

Run: .venv/bin/streamlit run app/main.py
Organised around building a page: pick a page, follow its 8 steps, see the checks on the page.
"""
from __future__ import annotations

import json
from datetime import date
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from html import escape  # noqa: E402

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
import yaml  # noqa: E402

from pipeline import decisions as decisionlog  # noqa: E402
from app import (briefs, monitor, data, facts as factsdb, keywords as kwdb, rationale,  # noqa: E402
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
        st.warning(f"A {kind} run is already going. Its log is below.")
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
    """Overview across all programmes (v3, approved 2026-12-02): what the agents did, what waits
    for the user, patterns, budget, activity. Replaces the Pages list."""
    progs = programmes()
    summaries = []
    for p in progs:
        try:
            summaries.append(overview.programme_summary(p, ROOT))
        except (OSError, ValueError, TypeError, KeyError) as err:  # one broken programme never hides the rest
            st.warning(f"{p.get('name', p.get('slug'))}: could not be read ({err}).")
    t = overview.totals(summaries)
    last = max((s["last_run"] for s in summaries if s["last_run"]), default=None)
    st.html("<p class='wb-eyebrow'>Overview · all programmes</p>")
    st.title("All programmes")
    st.caption(f"Agents: last activity {exception_view.when(last) if last else 'none yet'} · "
               f"{t['programmes']} programmes · {t['built']} pages built")
    budget = overview.budget(ROOT)
    st.html(overview.kpis_html(t, budget))

    with st.container(key="wb-ask"):
        st.markdown("**Add or improve a page**")
        st.caption("Pick a programme to improve, or add a new one. The agents build and check "
                   "the pages; you only answer what they can't decide.")
        st.html(" · ".join(f"<a href='?screen=workspace&amp;page={escape(s['slug'])}' "
                           f"target='_self'>Improve: {escape(s['name'])}</a>"
                           for s in summaries))
        with st.expander("+ New programme"):
            new_page_form()

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Waits for you")
        cards = overview.waits_across(summaries)
        if not cards:
            st.write("Nothing waits for you: the agents decided everything so far.")
        for i, c in enumerate(cards):
            with st.container(key=f"wb-exc-ov-{i}"):
                st.html(f"<p class='wb-eyebrow'>{escape(' · '.join(c['programmes']))}</p>")
                st.write(c["title"])
                st.html(" · ".join(f"<a href='?screen=workspace&amp;page={escape(sl)}' "
                                   f"target='_self'>Open {escape(n)}</a>"
                                   for sl, n in zip(c["slugs"], c["programmes"])))
        st.subheader("Programmes")
        st.html(overview.programmes_html(summaries))
    with right:
        st.subheader("Patterns across programmes")
        st.html(overview.patterns_html(patterndb.diagnosis_patterns(
            ROOT, slugs=[s["slug"] for s in summaries])))
        st.subheader("Budget")
        st.write("Keyword volumes (paid): " + overview.money_line(budget))
        st.caption(f"Model calls run on the Claude Code login: no API bill. "
                   f"{budget['cached_answers']} answers cached; repeat runs reuse them.")
        st.subheader("Recent agent activity")
        readable = {s["slug"] for s in summaries}
        st.html(overview.activity_html(overview.activity(
            [p for p in progs if p["slug"] in readable], ROOT)))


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


def pages_table(rows: list[dict], steps: list[dict]) -> str:
    """Plain HTML table; the page name is a normal link that opens the workspace."""
    head = "".join(f"<th class='wb-step' title='{s['id']}. "
                   f"{escape(s['name'])}: {escape(s.get('hint', ''))}'>"
                   f"{escape(s.get('short', str(s['id'])))}</th>" for s in steps)
    body = ""
    for r in rows:
        link = f"?page={escape(r['slug'])}"
        cells = "".join("<td>" + r[f"{s['id']} {s['key']}"] + "</td>" for s in steps)
        status = workflow.PAGE_STATUSES.get(r.get("status"), "")
        body += (f"<tr><td><a href='{link}' target='_self'>{escape(r['page'])}</a></td>"
                 f"<td>{escape(r['degree'])}</td><td>{r['progress']}</td>"
                 f"<td class='wb-st-{escape(r.get('status', ''))}'>{escape(status)}</td>{cells}"
                 f"<td class='wb-checked'>{escape(r.get('checked', ''))}</td></tr>")
    return ("<table class='wb-pages'><thead><tr><th>Page</th><th>Degree</th><th>Done</th>"
            f"<th>Status</th>{head}<th>Sources</th></tr></thead><tbody>{body}</tbody></table>")


# ---------- screen 2: page workspace ----------

def workspace_screen() -> None:
    progs = {p["slug"]: p for p in programmes()}
    if not progs:
        st.info("No pages yet.")
        return
    current = st.session_state.get("page") if st.session_state.get("page") in progs \
        else next(iter(progs))
    st.html("<p class='wb-eyebrow'>Programme monitor</p>")
    slug = st.selectbox("Programme", list(progs), index=list(progs).index(current),
                        format_func=lambda s: f"{progs[s]['name']} ({progs[s].get('degree', '')})")
    st.session_state["page"] = slug
    prog = progs[slug]
    summaries = []
    for p in progs.values():
        try:
            summaries.append(overview.programme_summary(p, ROOT))
        except (OSError, ValueError, TypeError, KeyError):
            summaries.append({"slug": p["slug"], "name": p.get("name") or p["slug"],
                              "state": "can't be read", "waits": 0})
    st.html(monitor.chips_html(summaries, slug))
    st.header(f"{prog['name']} ({prog.get('degree', '')})")
    rows = monitor.agent_rows(slug, ROOT)
    st.caption(monitor.run_line(rows))
    create_page_button(slug)               # first, so everything below shows the run's outcome
    steps = workflow.load_steps()
    status = workflow.page_progress(prog, steps, SOURCES, FACTS, PAGES)["steps"]
    log = decisionlog.load_decisions(DECISIONS, slug)
    open_exc = decisionlog.open_exceptions(log)
    lines = step_lines(prog, open_exc)
    st.caption(refresh_view.last_checked_text(slug, ROOT, refresh_view.refresh_api()[0]))
    cards = exception_view.merge_causes(open_exc)
    held = sum(bool(exception_view.waiting(c, log)) for c in cards)
    mine = next((x for x in summaries if x["slug"] == slug), {})
    extra = monitor.waits_caption(mine) if "held_pages" in mine else ""
    st.caption(((f"{len(cards) - held} exception(s) wait for you"
                 + (f" · {held} waiting for a source" if held else "")) if cards
                else "" if extra else
                "Nothing waits for you: the pipeline decided everything so far.")
               + (" · " if cards and extra else "") + extra)
    open_step = st.session_state.get("open_step")
    st.html(workflow.progress_strip_html(slug, steps, status, lines,
                                         {e["step"] for e in open_exc}, open_step))
    exception_inbox(prog, open_exc)
    agents_did(slug, rows)
    step = next((x for x in steps if x["key"] == open_step), None)
    if step:                       # the clicked chip's details, directly under the strip
        with st.container(key=f"wb-card-step-{step['key']}"):
            st.html(f"<p class='wb-eyebrow'>Step {step['id']} · click the chip again to close</p>")
            st.markdown(f"**{step['name']}**")
            step_panel(step, prog)
    why_this_page(prog["slug"])
    st.subheader("Page with checks")
    preview_panel(prog)


def agents_did(slug: str, rows: list[dict]) -> None:
    """v3 monitor table: what the agents did per page and why. Overrides sit behind '⋯'."""
    st.subheader("What the agents did")
    if not rows:
        st.html("<p class='wb-notrun'>No page tree yet: the agents haven't built this programme.</p>")
        return
    widths = [3, 2, 2, 6, 1]
    for col, head in zip(st.columns(widths), ["Page", "Last action", "Result", "Why (from the report)", ""]):
        col.markdown(f"**{head}**")
    for i, r in enumerate(rows):
        c = st.columns(widths, vertical_alignment="top")
        c[0].write(r["label"])
        c[1].write(r["action"])
        c[2].write(r["result"] + (f" · {r['score']:.1f}" if isinstance(r["score"], (int, float)) else ""))
        c[3].html(f"<span class='wb-row-why'>{escape(r['why'])}</span>")
        if r["page_type"] in ("study_model", "variant"):
            with c[4].popover("⋯", help="Overrides"):
                st.caption("Overrides: the agents decide by default.")
                if r["switch"] in ("off", "waits"):
                    if st.button("Add back", key=f"wb-add-{i}"):
                        _set_page_switch(slug, r, True)
                elif st.button("Remove", key=f"wb-rm-{i}"):
                    _set_page_switch(slug, r, False)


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


def show_annotated(html: str, url: str, slug: str, target_id: str, source_hash) -> None:
    results = all_checks(html, slug)
    st.caption("Checks on the page: green = pass, red = fail, yellow = warning, grey = not "
               "run (input missing). Hover a check in the dark bar for what it checks and "
               "this page's numbers; click it to jump to the first mark.")
    rules = load_rules()
    # annotate() strips every page script and on* attribute; only our own wb-script stays
    st.iframe(annotate(html, url, results, rules), height=800)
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
                            _nav_from_url=True)
    if nav["page"]:
        st.session_state["page"] = nav["page"]
screen = st.session_state["screen"] if st.session_state.get("screen") in SCREENS else "pages"
nav_slot = st.sidebar.empty()


def draw_nav() -> None:
    """Sidebar links + URL from the current state. Drawn before the screen (so a running or
    crashing screen never hides them) and again after it (a page just picked)."""
    page, step = st.session_state.get("page"), st.session_state.get("open_step")
    st.query_params.from_dict({"screen": screen, **({"page": page} if page else {}),
                               **({"step": step} if step and screen == "workspace" else {})})
    nav_slot.html(theme.nav_html({k: label for k, (label, _) in SCREENS.items()}, screen,
                                 page, step))


theme.render_with_nav(draw_nav, SCREENS[screen][1])
