"""IU Programme Page Workbench, v1 (Handover §4, §10 "Workbench v1").

Run: .venv/bin/streamlit run app/main.py
Plain on purpose: it shows the pipeline's files and lets Stefan review them.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
import streamlit.components.v1 as components  # noqa: E402

from app import data  # noqa: E402
from pipeline.checks.text import load_rules, run_text_checks  # noqa: E402

SOURCES = ROOT / "data" / "sources"
REVIEWS = ROOT / "data" / "reviews" / "decisions.jsonl"
RUNS = ROOT / "data" / "runs"
FACTS = ROOT / "data" / "facts"
PY = sys.executable

st.set_page_config(page_title="IU Workbench", layout="wide")


# ---------- helpers ----------

def run_live(kind: str, args: list[str]) -> None:
    """Run a command, stream its output, save the result. One run per kind at a time."""
    if not data.acquire_lock(RUNS, kind):
        st.warning(f"A {kind} run is already going. Wait for it to finish.")
        return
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
    (st.success if code == 0 else st.error)(f"{kind}: exit code {code}")


def show_run(kind: str, label: str) -> None:
    run = data.last_run(RUNS, kind)
    if run is None:
        st.write(f"**{label}:** never run from the workbench")
        return
    st.write(f"**{label}:** {'✅ ok' if run['ok'] else '❌ failed'} · {run['at']}")
    with st.expander("Last output"):
        st.code(run["output_tail"])


def check_table(results) -> pd.DataFrame:
    return pd.DataFrame([{
        "check": r.name, "type": r.kind, "result": "pass" if r.passed else "FAIL",
        "score": r.score, "issues": "; ".join(r.issues), "warnings": "; ".join(r.warnings),
    } for r in results])


def review_form(target_type: str, target_id: str, key: str,
                source_hash: str | None = None) -> None:
    """Approve/reject with a classified comment (Handover §3.5)."""
    with st.form(f"review_{key}"):
        c1, c2 = st.columns(2)
        decision = c1.radio("Decision", data.DECISIONS, horizontal=True)
        cls = c2.selectbox("This is about a…", data.CLASSES,
                           help="fact · rule (word list, threshold) · check (a check was "
                                "wrong) · page_specific")
        comment = st.text_area("Comment (required for reject)")
        if st.form_submit_button("Save decision"):
            try:
                data.add_decision(REVIEWS, target_type, target_id, decision, cls, comment,
                                  source_hash=source_hash)
                st.success("Saved.")
            except ValueError as e:
                st.error(str(e))
    past = data.load_decisions(REVIEWS, target_id)
    if past:
        st.caption("Earlier decisions")
        st.dataframe(pd.DataFrame(past)[["at", "decision", "classification", "comment"]],
                     hide_index=True, use_container_width=True)


# ---------- screens ----------

def overview() -> None:
    st.header("Overview")
    rows = data.phase_status(ROOT / "transcripts" / "README.md")
    st.subheader("Sessions")
    for r in rows:   # show "file.md" instead of the raw markdown link
        r["file"] = r["file"].split("](")[0].lstrip("[")
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    sources = data.list_sources(SOURCES)
    broken = [s for s in sources if s["status"] != "ok"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Snapshots", len(sources))
    c2.metric("Broken snapshots", len(broken))
    c3.metric("Review decisions", len(data.load_decisions(REVIEWS)))

    st.subheader("Runs")
    show_run("pytest", "Tests")
    if st.button("Run tests"):
        run_live("pytest", [PY, "-m", "pytest", "-q", "--color=no"])
    show_run("fetch", "Fetch")
    sure = st.checkbox("I know this re-downloads all pages and overwrites the snapshots")
    if st.button("Run fetch", disabled=not sure):
        run_live("fetch", [PY, "-m", "pipeline.run", "fetch"])


def sources_screen() -> None:
    st.header("Sources")
    rows = data.list_sources(SOURCES)
    if not rows:
        st.info("No snapshots yet. Run fetch on the Overview.")
        return
    df = pd.DataFrame(rows)
    df["label"] = [" · ".join(str(x) for x in (r["programme"] or "IU-wide", r["role"],
                                               r["model"] or r["question"] or "") if x)
                   + f"  ({r['url']})" for r in rows]
    df = df.sort_values(by="programme", key=lambda c: c.isna(), kind="stable")
    roles = st.multiselect("Role", sorted(df["role"].unique()), default=None)
    view = df[df["role"].isin(roles)] if roles else df
    st.dataframe(view[["programme", "role", "model", "question", "tier", "fetched_at",
                       "hash_short", "status", "url"]],
                 hide_index=True, use_container_width=True)

    sid = st.selectbox("Open a source", view["id"],
                       format_func=lambda i: df.set_index("id").loc[i, "label"])
    src = data.load_source(SOURCES, sid)
    results = run_text_checks(src["html"], load_rules())
    hits = list(dict.fromkeys(h for r in results for h in r.hits))
    st.caption(f"{src['meta'].get('url')} · fetched {src['meta'].get('fetched_at')} · "
               f"tier {src['meta'].get('tier')}")
    tab_prev, tab_checks, tab_text, tab_meta, tab_review = st.tabs(
        ["Full page preview", "Checks", "Text", "Meta", "Review"])
    with tab_prev:
        mark = st.toggle("Highlight check hits", value=True)
        st.caption("Snapshot as saved; scripts removed, images and styles load from the "
                   "original site. Highlighted words: " + (", ".join(hits) or "none"))
        components.html(data.preview_html(src["html"], src["meta"].get("url", ""),
                                          hits if mark else []),
                        height=900, scrolling=True)
    with tab_checks:
        st.caption("Today's iu.de pages have no CTA marking and include menus, so CTA and "
                   "readability results here are only rough.")
        st.dataframe(check_table(results), hide_index=True, use_container_width=True)
        for r in results:
            if r.issues or r.warnings:
                with st.expander(f"{r.name}: details and review"):
                    for i in r.issues:
                        st.write("❌ " + i)
                    for w in r.warnings:
                        st.write("⚠️ " + w)
                    review_form("check_hit", f"{sid}:{r.name}", f"{sid}_{r.name}",
                                source_hash=src["meta"].get("hash"))
    with tab_text:
        st.text(src["text"])
    with tab_meta:
        st.json(src["meta"])
        if rows and next(r for r in rows if r["id"] == sid)["problems"]:
            st.error(next(r for r in rows if r["id"] == sid)["problems"])
    with tab_review:
        review_form("source", sid, sid, source_hash=src["meta"].get("hash"))


@st.cache_data(show_spinner="Running checks…")
def _checks_for(source_id: str, source_hash: str) -> dict:
    """Cached per snapshot version: re-runs only when the snapshot hash changes."""
    html = data.load_source(SOURCES, source_id)["html"]
    return {r.name: ("pass" if r.passed else "FAIL")
            + (f" ({r.score})" if r.score is not None else "")
            for r in run_text_checks(html, load_rules())}


def checks_screen() -> None:
    st.header("Checks on all snapshots")
    st.caption("Text checks without facts (Du, one CTA, no pressure, readability, SEO). "
               "Rules: config/text_rules.yaml.")
    table = [{"url": row["url"], **_checks_for(row["id"], row["hash_short"])}
             for row in data.list_sources(SOURCES) if row["status"] == "ok"]
    st.dataframe(pd.DataFrame(table), hide_index=True, use_container_width=True)


def reviews_screen() -> None:
    st.header("Review decisions")
    rows = data.load_decisions(REVIEWS)
    if not rows:
        st.info("No decisions yet. Open a source and use the Review tab.")
        return
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)


def gaps_screen() -> None:
    st.header("Gaps")
    rows = data.gaps(FACTS)
    if not rows:
        st.info("No gaps listed yet. Missing facts appear here from Phase 2 (facts).")
        return
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)


def docs_screen() -> None:
    st.header("Docs")
    files = ([ROOT / "HANDOVER_ClaudeCode.md", ROOT / "LEARNINGS.md"]
             + sorted((ROOT / "docs").glob("*.md"))
             + sorted((ROOT / "transcripts").glob("*.md"), reverse=True))
    pick = st.selectbox("Document", files, format_func=lambda p: str(p.relative_to(ROOT)))
    st.markdown(pick.read_text(encoding="utf-8"))


SCREENS = {"Overview": overview, "Sources & preview": sources_screen,
           "Checks": checks_screen, "Review decisions": reviews_screen,
           "Gaps": gaps_screen, "Docs": docs_screen}

st.sidebar.title("IU Workbench")
choice = st.sidebar.radio("Screen", list(SCREENS))
SCREENS[choice]()
