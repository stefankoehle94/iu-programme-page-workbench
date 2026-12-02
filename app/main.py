"""IU Programme Page Workbench v2 (Handover §10 "Workbench v2").

Run: .venv/bin/streamlit run app/main.py
Organised around building a page: pick a page, follow its 8 steps, see the checks on the page.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from html import escape  # noqa: E402

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
import streamlit.components.v1 as components  # noqa: E402
import yaml  # noqa: E402

from app import data, facts as factsdb, keywords as kwdb, review, rules as rulesdb, workflow  # noqa: E402
from app.annotate import annotate  # noqa: E402
from pipeline.checks.text import (check_glossary, check_keywords, load_glossary,  # noqa: E402
                                  load_rules, run_text_checks)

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


def run_live(kind: str, args: list[str]) -> int | None:
    """Run a pipeline command with a live log. One run per kind at a time."""
    if not data.acquire_lock(RUNS, kind):
        st.warning(f"A {kind} run is already going. Wait for it to finish.")
        return None
    box, lines = st.empty(), []
    try:
        proc = subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, bufsize=1)
        for line in proc.stdout:
            lines.append(line.rstrip("\n"))
            box.code("\n".join(lines))
        code = proc.wait()
    finally:
        data.release_lock(RUNS, kind)
    data.save_run(RUNS, kind, code, "\n".join(lines))
    (st.success if code == 0 else st.error)(f"{kind}: {'done' if code == 0 else 'failed'}")
    return code


def all_checks(html: str, slug: str) -> list:
    """Every check we have today, for one page."""
    keywords = (load_yaml("config/keywords.yaml").get("pages") or {}).get(slug) or []
    return (run_text_checks(html, load_rules())
            + [check_glossary(html, load_glossary()), check_keywords(html, keywords)])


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

def pages_screen() -> None:
    st.header("Pages")
    steps = workflow.load_steps()
    rows = []
    for p in programmes():
        prog = workflow.page_progress(p, steps, SOURCES, FACTS, PAGES)
        done = sum(v == "done" for v in prog["steps"].values())
        rows.append({"page": p["name"], "slug": p["slug"], "degree": p.get("degree", ""),
                     "progress": f"{done}/{len(steps)}",
                     **{f"{s['id']} {s['key']}": ICON[prog["steps"][s["key"]]] for s in steps}})
    st.caption("Click a page name to open it. ✅ done · ⬜ to do · ❌ failed · "
               "○ not built yet (lights up with its phase)")
    st.html(pages_table(rows, steps))
    st.subheader("How the pipeline works")
    st.caption("Blue = agent (model in brackets) · grey = code and coded checks · "
               "orange = you decide · dashed = not built yet. Dotted arrows are loops.")
    st.graphviz_chart(workflow.pipeline_dot(steps, load_yaml("config/models.yaml")["agents"]),
                      use_container_width=True)

    with st.expander("+ New page"):
        with st.form("new_page"):
            c1, c2 = st.columns(2)
            new_slug = c1.text_input("Short name (slug)", placeholder="e.g. informatik")
            name = c2.text_input("Name", placeholder="e.g. Informatik")
            degree = c1.text_input("Degree", placeholder="e.g. B.Sc.")
            hub = c2.text_input("Existing iu.de page (optional)",
                                help="Leave empty for a new programme without a public page "
                                     "(then a programme brief is needed, Handover §3.6).")
            if st.form_submit_button("Add page"):
                try:
                    workflow.add_programme(PROGRAMMES, new_slug, name, degree, hub,
                                           load_yaml("config/sources.yaml"))
                    st.success(f"Added {name}. Open it and run step 2 (research).")
                except ValueError as e:
                    st.error(str(e))


def pages_table(rows: list[dict], steps: list[dict]) -> str:
    """Plain HTML table; the page name is a normal link that opens the workspace."""
    head = "".join(f"<th class='wb-step' title='{s['id']}. "
                   f"{escape(s['name'])}: {escape(s.get('hint', ''))}'>"
                   f"{escape(s.get('short', str(s['id'])))}</th>" for s in steps)
    body = ""
    for r in rows:
        link = f"?page={escape(r['slug'])}"
        cells = "".join("<td>" + r[f"{s['id']} {s['key']}"] + "</td>" for s in steps)
        body += (f"<tr><td><a href='{link}' target='_self'>{escape(r['page'])}</a></td>"
                 f"<td>{escape(r['degree'])}</td><td>{r['progress']}</td>{cells}</tr>")
    return ("<style>.wb-pages{border-collapse:collapse;width:100%;font-size:15px}"
            ".wb-pages th,.wb-pages td{padding:8px 10px;border-bottom:1px solid #444;"
            "text-align:left}.wb-pages a{font-weight:600}"
            ".wb-step{cursor:help;text-decoration:underline dotted;white-space:nowrap}</style>"
            "<table class='wb-pages'><thead><tr><th>Page</th><th>Degree</th><th>Done</th>"
            f"{head}</tr></thead><tbody>{body}</tbody></table>")


# ---------- screen 2: page workspace ----------

def workspace_screen() -> None:
    progs = {p["slug"]: p for p in programmes()}
    if not progs:
        st.info("No pages yet.")
        return
    current = st.session_state.get("page") if st.session_state.get("page") in progs \
        else next(iter(progs))
    slug = st.selectbox("Page", list(progs), index=list(progs).index(current),
                        format_func=lambda s: progs[s]["name"])
    st.session_state["page"] = slug
    prog = progs[slug]
    steps = workflow.load_steps()
    status = workflow.page_progress(prog, steps, SOURCES, FACTS, PAGES)["steps"]
    st.header(f"{prog['name']} ({prog.get('degree', '')})")

    left, right = st.columns([2, 3], gap="large")
    with left:
        st.subheader("Steps")
        for s in steps:
            with st.expander(f"{ICON[status[s['key']]]} {s['id']}. {s['name']}",
                             expanded=s["key"] == "research"):
                step_panel(s, prog)
    with right:
        st.subheader("Page with checks")
        preview_panel(prog)


def step_panel(step: dict, prog: dict) -> None:
    key = step["key"]
    if not step["built"]:
        st.caption(f"Comes in phase {step['phase']}.")
    if key == "define":
        st.write(f"Hub page: {prog.get('hub_url') or '— (new programme, needs a brief)'}")
    elif key == "research":
        own = [s for s in data.list_sources(SOURCES) if s["programme"] == prog["slug"]]
        st.write(f"{len(own)} saved pages · {sum(s['status'] != 'ok' for s in own)} broken")
        for s in own:
            st.caption(f"{s['role']} {s['model'] or ''} · {s['fetched_at']} · {s['status']}")
        if prog.get("hub_url") and st.button("Run research for this page", key="run_research"):
            run_live("fetch", [PY, "-m", "pipeline.run", "fetch", "--programme", prog["slug"]])
    elif key == "facts":
        fact_review_panel(prog)
    elif key == "seo":
        keyword_panel(prog)


ACTION_LABEL = {"approve": "✅ Recommend: approve", "reject": "⛔ Recommend: reject",
                "edit": "✏️ Recommend: edit the value", "choose": "⚖️ Recommend: choose one",
                "mixed": "🔀 Recommend: per version"}
FACT_REC = {"approve": "✅ approve", "reject": "⛔ reject", "edit": "✏️ edit"}


def _decide(fid: str, changes: dict, note: str, who: str = "Stefan") -> bool:
    """Write one decision; an error is kept for the next run instead of being wiped."""
    try:
        factsdb.update_fact(FACTS, SOURCES, fid, changes,
                            note or f"{changes.get('status', 'edited')} in review queue",
                            FACT_LOG, who)
        return True
    except ValueError as e:
        st.session_state["fact_error"] = f"{fid}: {e}"
        return False


def fact_review_panel(prog: dict) -> None:
    """Step 3: proof for every fact, a coded recommendation, Stefan decides the exceptions."""
    path = FACTS / f"{prog['slug']}.json"
    if not path.exists():
        st.write("No facts yet. Run: `python -m pipeline.run facts --programme "
                 f"{prog['slug']}`")
        return
    if st.session_state.get("fact_error"):
        st.error(st.session_state.pop("fact_error"))
    doc = json.loads(path.read_text(encoding="utf-8"))
    labels = {f["key"]: f["label"] for f in load_yaml("config/fact_fields.yaml")["fields"]}
    degree = prog.get("degree", "")
    queue = review.review_queue(doc)
    recs = [(it, review.recommend(it, degree, SOURCES)) for it in queue]
    facts = doc.get("facts", [])
    auto = [f for f in facts if f.get("status") == "auto_accepted"]
    decided = [f for f in facts if f.get("decided_by")]
    n_open = sum(len(it["facts"]) for it in queue)
    st.write(f"**{n_open} open** · {len(auto)} auto-accepted · {len(decided)} decided by you · "
             f"{len(doc.get('rejected', []))} rejected by the gates · "
             f"gaps: {', '.join(g['field'] for g in doc.get('gaps', [])) or 'none'}")
    approvable = review.bulk_approvable(recs)
    if approvable and st.button(f"Apply all 'approve' recommendations ({len(approvable)} facts)",
                                key="apply_recs", type="primary",
                                help="Each passed every check and is no conflict. Logged as "
                                     "your decision, marked 'bulk'. The cards below stay for "
                                     "the exceptions."):
        for f in approvable:
            if not _decide(f["id"], {"status": "approved"},
                           "bulk: recommendation accepted, all checks passed",
                           who="Stefan (bulk)"):
                break
        st.rerun()

    for it, rec in recs:
        with st.container(border=True):
            kind = {"conflict": "Conflict", "same_meaning": "Same meaning?"}.get(it["kind"], "")
            st.markdown(f"**{escape(labels.get(it['field'], it['field']))}** · "
                        f"{escape(it.get('model') or 'all study models')}"
                        + (f" · _{kind}_" if kind else ""))
            st.markdown(f"**{ACTION_LABEL[rec['action']]}** — {escape(rec['because'])}")
            st.caption("Why you see this: " + " ".join(it["why"]))
            group = [f["id"] for f in it["facts"]]
            for f in it["facts"]:
                fact_card(f, degree, rec, group if it["kind"] == "conflict" else None)
    if doc.get("rejected"):
        st.markdown("**Rejected by the gates** (never used on a page)")
        rejected_panel(doc)


def fact_card(f: dict, degree: str, rec: dict, conflict_group: list[str] | None) -> None:
    mine = rec["per_fact"].get(f["id"], "")
    tag = "← keep this one" if rec.get("pick") == f["id"] else FACT_REC.get(mine, "")
    st.markdown(f"**{escape(f['value'])}**  ·  {tag}")
    ctx = review.quote_context(f["quote"], f["source_id"], SOURCES)
    if ctx:
        before, q, after = (escape(x) for x in ctx)
        st.markdown(f"<div style='font-size:13px;opacity:.85'>…{before}"
                    f"<mark>{q}</mark>{after}…</div>", unsafe_allow_html=True)
    checks = review.proof(f, SOURCES)
    st.caption("Proof: " + " · ".join(("✅ " if c["passed"] else "❌ ") + c["check"]
                                      for c in checks)
               + "  \n" + escape("; ".join(c["detail"] for c in checks if not c["passed"])
                                 or checks[0]["detail"]))
    for w in review.value_warnings(f, degree, " ".join(ctx) if ctx else None):
        st.warning(escape(w))
    fid = f["id"]
    if mine == "edit":
        new_value = st.text_input("Corrected value", value=f["value"], key=f"val_{fid}")
    c1, c2, c3 = st.columns([1, 1, 2])
    note = c3.text_input("Note (optional)", key=f"note_{fid}", label_visibility="collapsed",
                         placeholder="Note (optional)")
    if conflict_group:
        if c1.button("Keep this one", key=f"keep_{fid}"):
            try:
                factsdb.keep_one(FACTS, SOURCES, fid, conflict_group,
                                 note or "kept in review queue", FACT_LOG)
            except ValueError as e:
                st.session_state["fact_error"] = f"{fid}: {e}"
            st.rerun()
    elif mine == "edit":
        if c1.button("Save value", key=f"save_{fid}"):
            _decide(fid, {"value": new_value, "status": "approved"}, note or "value corrected")
            st.rerun()
    elif c1.button("Approve", key=f"ok_{fid}"):
        _decide(fid, {"status": "approved"}, note)
        st.rerun()
    if c2.button("Reject", key=f"no_{fid}"):
        _decide(fid, {"status": "rejected"}, note)
        st.rerun()


def rejected_panel(doc: dict) -> None:
    summary = review.rejected_summary(doc)
    for g in summary:
        st.write(f"{g['count']} × {g['why']}")
    rows = [{"why": g["why"], "field": e.get("field"), "value": e.get("value"),
             "detail": e.get("problem")} for g in summary for e in g["examples"]]
    st.dataframe(pd.DataFrame(rows), height=220, **WIDE)


KW_LOG = ROOT / "data" / "reviews" / "rule_changes.jsonl"
KW_RUNS = ROOT / "data" / "keywords"


def keyword_panel(prog: dict) -> None:
    """Step 4: continuous keyword research. Suggestions from public sources; Stefan approves."""
    slug = prog["slug"]
    kws = (load_yaml("config/keywords.yaml").get("pages") or {}).get(slug) or []
    st.write("**Keyword brief:** " + (", ".join(kws) if kws else "empty"))
    st.caption("Runs again any time (scheduled in Phase 10). Conversion per keyword comes "
               "from tracking (Phases 7–8). Search volume needs a data source.")
    if st.button("Find keyword suggestions", key="kw_run"):
        st.session_state[f"kw_{slug}"] = kwdb.suggest_keywords(
            slug, prog["name"], SOURCES, KW_RUNS, existing=kws)
    rows = st.session_state.get(f"kw_{slug}")
    if rows is None:
        return
    if not rows:
        st.info("No new suggestions.")
        return
    df = pd.DataFrame(rows)[["keyword", "kind", "new", "conversion", "source_id"]]
    picked = st.dataframe(df, on_select="rerun", selection_mode="multi-row",
                          key=f"kw_table_{slug}", **WIDE)
    reason = st.text_input("Why these keywords?", key=f"kw_reason_{slug}")
    if st.button("Approve selected", key=f"kw_ok_{slug}"):
        chosen = [rows[i]["keyword"] for i in picked.selection.rows]
        try:
            kwdb.approve_keywords(ROOT / "config" / "keywords.yaml", KW_LOG, slug, chosen,
                                  reason)
            st.success(f"Added {len(chosen)} keywords to the brief.")
            st.session_state.pop(f"kw_{slug}", None)
        except ValueError as e:
            st.error(str(e))


def preview_panel(prog: dict) -> None:
    slug = prog["slug"]
    ours = PAGES / slug / "default.html"
    own_sources = [s for s in data.list_sources(SOURCES)
                   if s["programme"] == slug and s["status"] == "ok"]
    tab_ours, tab_before = st.tabs(["Our page", "Before: today's iu.de page"])
    with tab_ours:
        if ours.exists():
            show_annotated(ours.read_text(encoding="utf-8"), "", slug, f"page:{slug}", None)
        else:
            st.info("Our page is not built yet (step 5, Phases 4–5). Until then, the "
                    "'before' tab shows the same checks on today's iu.de page.")
    with tab_before:
        if not own_sources:
            st.info("No saved iu.de page yet. Run step 2 (research).")
            return
        labels = {s["id"]: f"{s['role']} {s['model'] or ''}".strip() for s in own_sources}
        sid = st.selectbox("Which page", list(labels), format_func=labels.get)
        src = data.load_source(SOURCES, sid)
        show_annotated(src["html"], src["meta"].get("url", ""), slug, sid,
                       src["meta"].get("hash"))


def show_annotated(html: str, url: str, slug: str, target_id: str, source_hash) -> None:
    results = all_checks(html, slug)
    st.caption("Checks are shown on the page: red = fail, yellow = warning, wavy underline = "
               "hard to read. Hover a mark for the rule; click a check in the dark bar to "
               "jump to it.")
    components.html(annotate(html, url, results, load_rules()), height=800, scrolling=True)
    with st.expander("Check details and review"):
        st.dataframe(pd.DataFrame([{
            "check": r.name, "result": "pass" if r.passed else "FAIL", "score": r.score,
            "issues": "; ".join(r.issues), "warnings": "; ".join(r.warnings)}
            for r in results]), **WIDE)
        review_form("page_check", target_id, target_id, source_hash)


# ---------- screen 3: rules & knowledge ----------

CHECKS = [
    ("du", "gate", "No formal 'Sie' in the middle of a sentence", "Word lists → formal_address"),
    ("one_primary_cta", "gate", "Exactly one main button (data-cta='primary')", "Word lists"),
    ("no_pressure", "gate", "No pressure or unbacked promises; some phrases only warn",
     "Word lists → pressure / banned / warning phrases"),
    ("glossary", "gate", "No forbidden glossary terms", "Glossary"),
    ("readability", "score", "Flesch-Amstad; target in the raw text rules", "Word lists"),
    ("seo", "score", "Title, German meta description, one H1, lang=de, indexable", "SEO rules"),
    ("keywords", "score", "Brief keywords in title/H1, meta and body", "Keywords"),
]


def rules_screen() -> None:
    st.header("Rules & knowledge")
    st.caption("Every change needs a reason and is logged (who, what, when, why). "
               "Word-list changes take an example sentence that becomes a test.")
    tabs = st.tabs(["Checks", "Style guide", "Glossary", "Word lists", "Keywords",
                    "Page blueprint", "SEO rules", "Design system", "Facts DB", "Patterns",
                    "Change log"])
    with tabs[0]:
        st.write("**Gate** = must pass, or the page fails. **Score** = 0–100.")
        st.dataframe(pd.DataFrame(CHECKS, columns=["check", "type", "what it checks",
                                                   "rules in"]), **WIDE)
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


def text_editor(key: str, markdown: bool = False) -> None:
    path = ROOT / rulesdb.EDITABLE[key]
    current = path.read_text(encoding="utf-8")
    if markdown:
        with st.expander("Preview", expanded=True):
            st.markdown(current)
    with st.form(f"edit_{key}"):
        new = st.text_area(rulesdb.EDITABLE[key], current, height=350)
        reason = st.text_input("Why this change?")
        if st.form_submit_button("Save"):
            try:
                rulesdb.save_rule_file(ROOT, key, new, reason, RULE_LOG)
                st.success("Saved and logged.")
            except ValueError as e:
                st.error(str(e))


def glossary_editor() -> None:
    g = load_glossary()
    st.write("**Forbidden terms** fail a page. **Preferred terms** are the words we use.")
    with st.form("glossary"):
        forb = st.data_editor(pd.DataFrame(g["forbidden"] or [], columns=["term", "use_instead"]),
                              num_rows="dynamic", width="stretch", key="forb")
        pref = st.data_editor(pd.DataFrame(g["preferred"] or [], columns=["term", "explanation"]),
                              num_rows="dynamic", width="stretch", key="pref")
        reason = st.text_input("Why this change?")
        if st.form_submit_button("Save glossary"):
            def clean(df):
                return [{k: v for k, v in r.items() if v}
                        for r in df.fillna("").to_dict("records") if r.get("term")]
            text = ("# Glossary (edited in the workbench).\n"
                    + yaml.safe_dump({"preferred": clean(pref), "forbidden": clean(forb)},
                                     allow_unicode=True, sort_keys=False))
            try:
                rulesdb.save_rule_file(ROOT, "glossary", text, reason, RULE_LOG)
                st.success("Saved and logged.")
            except ValueError as e:
                st.error(str(e))


def word_lists_editor() -> None:
    rules = load_rules()
    name = st.selectbox("List", rulesdb.WORD_LISTS)
    st.write(", ".join(f"`{w}`" for w in rules.get(name) or []))
    with st.form("wordlist"):
        c1, c2 = st.columns(2)
        action = c1.radio("Change", ["add", "remove"], horizontal=True)
        word = c2.text_input("Phrase")
        example = st.text_input("Example sentence from a real page",
                                help="Checked against the new rule now, then kept as a test.")
        expect = st.radio("On that sentence the check should…", rulesdb.EXAMPLE_EXPECT,
                          horizontal=True)
        reason = st.text_input("Why this change?")
        if st.form_submit_button("Save"):
            try:
                rulesdb.update_word_list(ROOT, RULE_LOG, EXAMPLES, name, action, word,
                                         example, expect, reason)
                st.success("Saved and logged; the example is now a test.")
            except ValueError as e:
                st.error(str(e))
    with st.expander("Thresholds, abbreviations and raw file"):
        text_editor("text_rules")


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
    st.caption("Developer things: tests and a full data refresh.")
    for kind, label, args in (("pytest", "Run tests", [PY, "-m", "pytest", "-q", "--color=no"]),
                              ("fetch", "Re-fetch all pages", [PY, "-m", "pipeline.run", "fetch"])):
        run = data.last_run(RUNS, kind)
        st.write(f"**{label}:** " + (f"{'ok' if run['ok'] else 'failed'} · {run['at']}"
                                     if run else "never run here"))
        if st.button(label, key=f"btn_{kind}"):
            run_live(kind, args)
    st.subheader("Review decisions")
    rows = data.load_decisions(REVIEWS)
    if rows:
        st.dataframe(pd.DataFrame(rows), **WIDE)
    else:
        st.info("None yet.")


SCREENS = {"Pages": pages_screen, "Page workspace": workspace_screen,
           "Rules & knowledge": rules_screen, "System": system_screen}

if "page" in st.query_params:          # a page link was clicked
    st.session_state["page"] = st.query_params["page"]
    st.session_state["screen"] = "Page workspace"
    del st.query_params["page"]
if "goto" in st.session_state:
    st.session_state["screen"] = st.session_state.pop("goto")
st.sidebar.title("IU Workbench")
screen = st.sidebar.radio("Screen", list(SCREENS), key="screen")
SCREENS[screen]()
