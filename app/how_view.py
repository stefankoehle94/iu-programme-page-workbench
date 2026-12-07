"""The How it works screen's parts (the user 2026-12-06, v2): the case block (removable), input
needed, the agent table, the evals per create step, the build loop step by step, the checks and
why you can trust it. Everything is read from code and files: LOOP_STEPS / LOOP_WHY
(pipeline/build/fix_loop.py), AGENT_* and STEP_EVALS (app/loop_view.py), config/build.yaml,
config/settings.yaml, config/models.yaml, docs/case_slides.md and docs/loop_proof.yaml.

  case_slides(path)        [(title, markdown, graphic key or None)] from the doc, or None if it
                           is missing or unreadable; slides are split at "## "
  slide_text(markdown)     the slide as shown: labels and file paths in parentheses removed,
                           {interests} {stages} {top_facts} filled in from config
  GRAPHICS                 the pictures a slide names with "graphic: <key>": small Graphviz loops, names from code
  case_block_enabled(s)    config/settings.yaml how_it_works.case_block (default: shown)
  agent_rows(models)       one dict per agent: job, why, model, evals, failure
  step_eval_rows()         [(step label, [(name, what, path, when)])] for every create step
  loop_step_rows()         [(key, label, why)] for every loop step
  tier_rows(cfg)           [(tier, [{"name", "label"}])] in priority order
  check_rows(cfg)          ([(tier, [{"name", "what", "why"}])], hidden count) for the list
  tiers_md / rules_md / rounds_line   the loop explained (markdown)
  trust_rows / trust_items the "why you can trust it" lines with the module behind each
"""
from __future__ import annotations

import re
from pathlib import Path

from app.page_checks import NAMES
from pipeline.build import fix_loop
from pipeline.util import load_yaml

ROOT = Path(__file__).resolve().parents[1]
CASE_DOC = ROOT / "docs" / "case_slides.md"
PROOF = ROOT / "docs" / "loop_proof.yaml"
MISSING = "The case slides (docs/case_slides.md) could not be read, so they are not shown."
NR = "not recorded"

# plain words first, the technical term in brackets (the user 2026-12-07)
TIER_NAMES = {"hard_gate": "Must-pass rules (hard gates)", "facts": "Facts", "style_guide": "Style guide",
              "seo": "Being found in Google (SEO)"}

# Plain names for the checks, only for the How it works screen (config/build.yaml is a gated file, so
# its labels stay as they are). Keys: the rows of build.yaml `checks` and the code checks of
# build.yaml `loop.checks`; tests/test_how_it_works_v2.py fails on a visible check without one.
PLAIN_CHECK_NAMES = {
    "claims_backed": "Every claim is backed by a fact", "claims_cited": "Every claim names its facts",
    "no_unsupported": "Nothing unsupported", "facts_allowed": "Only verified facts",
    "models_offered": "Only study models the programme offers",
    "numbers_in_facts": "Numbers come from facts",
    "external_framing": "Outside facts are never said as an IU promise",
    "price_label": "Prices labelled as regular", "top_facts": "Key facts on the page (top facts)",
    "no_proof_on_page": "No source text on the page", "no_risk_stats": "No automation-risk numbers",
    "mock_honest": "The test form says it is a test",
    "tone_hard": "Tone: Du and no pressure (hard rules)", "tone_voice": "Tone and voice",
    "readability": "Easy to read", "partly_backed": "Sentences only partly backed by a fact",
    "fresh_check": "Final read-through by a new AI reviewer (fresh check)",
    "weak_sections": "Weak sections", "score": "Overall style score",
    "keywords_on_page": "Keywords on the page", "keyword_fit": "Keywords fit the page",
    "keyword_minimum": "Enough keywords on the page",
    "keyword_placement": "Keywords in the right places",
    "title_meta_h1": "Page title, search-result text (meta description) and main heading (H1)",
    "no_keyword_stuffing": "No keyword stuffing", "coverage": "Coverage",
    "internal_links": "Links to the right IU pages", "heading_order": "Headings in order",
    "title_meta_length": "Title and search-result text fit (meta description)",
    "structured_data": "Hidden data for search engines (structured data)",
    "image_alt": "Pictures have a text description (alt text)",
    "hard_fact_first": "Hard fact first", "fact_density": "A fact in every paragraph",
    "vague_filler": "No vague filler", "no_visitor_age": "No visitor's age", "tradeoff_numbers": "Trade-offs in numbers",
    "one_primary_cta": "One clear next step (call-to-action button)",
    "headings": "Headings ask the visitor's question", "page_design": "IU page look (page design)",
    "fact_once": "Each fact said once", "hook_framing": "Opening line only names the topic (hook)",
    "hook_matches_interest": "Each personalised opening line fits its interest",
    "faq_answer_first": "FAQ answers start with the answer",
    "layer_cards": "A card for every study model", "faq": "FAQ answers the questions people ask",
    "lighthouse": "Fast and accessible (Lighthouse)",
}
# the same for the one-line "what it checks" of rows whose build.yaml line has a technical term
PLAIN_CHECK_WHAT = {
    "readability": "The page's sentences are easy to read.",
    "internal_links": "Every study model page and the IU pages the facts come from are linked, with link text "
                      "that says where it goes.",
    "title_meta_h1": "The page title and the main heading (H1) carry the main keyword; the title, a German "
                     "search-result text (meta description), one main heading, the page language set to German "
                     "(lang=de) and no instruction that hides the page from Google (noindex) are there.",
    "structured_data": "The page's hidden data for search engines (structured data, JSON-LD: study programme, "
                       "breadcrumb, FAQ) says only what the page shows, each value a fact.",
    "image_alt": "Every picture has IU's text description (alt text), or is marked decorative with an empty one.",
    "heading_order": "One main heading (H1), then H2 → H3 without skipping a level.",
    "title_meta_length": "The title and the search-result text (meta description) are short enough to show in full.",
    "one_primary_cta": "One next step: the same \u201eStudienplatz sichern\u201c button (call to action), at most 3 times.",
    "lighthouse": "Fast, accessible, findable (a lab estimate by Google's Lighthouse tool).",
}


INPUT_TITLE = "What the user has to do (input needed)"
AGENTS_TITLE = "The AI helpers (agents)"
# what the user gives, and the code each one points to (a test fails if a pointer is removed)
INPUT_NEEDED = [
    {"title": "Define the page",
     "text": "In the Workbench chat: say which page you want, new or improved.",
     "points_to": ("app.request_agent", "Chat")},
    {"title": "Answer the missing-facts card",
     "text": "When key facts (top facts) are still missing after research, the system still writes "
             "and checks the page (the missing facts show as gaps, never guessed) and lists one card "
             "that asks for each missing IU fact; empty answers stay gaps (left empty). Pasting "
             "the link of a page that states the fact and approving it also settles the gap, with "
             "no new run; the page states nothing new from it. Every issue on the page is then "
             "resolved or accepted with your reason (fact errors can't be accepted); when none is open "
             "the page is released without a rebuild.",
     "points_to": ("pipeline.step_gates", "missing_fact_fields")},
    {"title": "Answer a stop card",
     "text": "One question when the write-and-check cycle (loop) is stuck, for example paste the "
             "link of the page that shows a fact and approve it, or accept a gap.",
     "points_to": ("pipeline.build.stop_card", "stop_card")},
    {"title": "Mark it live",
     "text": "Publish this version. On this computer only: no content system (CMS) is connected.",
     "points_to": ("app.refresh_view", "publish_version")},
]


def case_block_enabled(settings: dict | None) -> bool:
    """config/settings.yaml how_it_works.case_block; shown unless it is switched off."""
    cfg = (settings or {}).get("how_it_works")
    shown = cfg.get("case_block", True) if isinstance(cfg, dict) else True
    return shown is not False          # only a real false hides it; anything else is the default


def agent_failure(agent: str) -> tuple[str, str]:
    """(what happens when it fails, the file that does it), the pauses read from the code."""
    from app import loop_view
    from pipeline import extract
    from pipeline.build import agents
    src, text = loop_view.AGENT_FAILS.get(agent) or ("", "")
    return (text.format(retry_pause=agents.RETRY_PAUSE_S, extract_pause=extract.PAUSE_S)
            or NR, src)


def agent_rows(models: dict) -> list[dict]:
    """One row for every agent the pipeline really calls: job, why it exists, its model, the
    evals that check its outcome (what, path) and what happens when it fails."""
    from app import loop_view as lv
    rows = []
    for a in lv.AGENT_NODE:
        mid = (models or {}).get(lv.EFFECTIVE.get(a, a))
        failure, failure_in = agent_failure(a)
        rows.append({"agent": a, "job": lv.AGENT_JOB.get(a) or NR, "why": lv.AGENT_WHY.get(a) or NR,
                     "model": lv.model_name(mid) if mid else NR,
                     "evals": list(lv.AGENT_EVALS.get(a) or []),
                     "failure": failure, "failure_in": failure_in})
    return rows


AGENT_COLUMNS = ("AI helper (agent)", "AI model", "What it does", "Why it exists",
                 "Checked by (tests)", "When it fails")


def lv_plain(agent: str) -> str:
    """The agent's job in plain words, its own name in brackets."""
    from app import loop_view
    return loop_view.AGENT_PLAIN.get(agent) or agent.replace("_", " ")


def agent_table(rows: list[dict]) -> list[dict]:
    """The agent rows as plain text for a table: evals with their module, the failure with the
    file that handles it."""
    out = []
    for r in rows:
        cells = (lv_plain(r["agent"]), r["model"], r["job"], r["why"],
                 "; ".join(f"{t} ({p})" for t, p in r["evals"]) or NR,
                 f"{r['failure']} ({r['failure_in']})" if r["failure_in"] else r["failure"])
        out.append(dict(zip(AGENT_COLUMNS, cells)))
    return out


def step_eval_rows() -> list[tuple[str, list[tuple[str, str, str, str]]]]:
    """[(step label, [(name, what it checks, module or file, when it runs)])], create order."""
    from app import loop_view
    from pipeline.create import STEP_LABEL, STEP_ORDER
    return [(STEP_LABEL[s], list(loop_view.STEP_EVALS.get(s, []))) for s in STEP_ORDER]


def case_slides(path: Path | None = None):
    """[(title, body, graphic)] from the markdown doc, one per "## " section; None when it cannot
    be read or has no slide. A line "graphic: <key>" is taken out of the body."""
    try:
        text = Path(path or CASE_DOC).read_text("utf-8")
    except (OSError, ValueError):
        return None
    cur, slides, in_comment = None, [], False
    for line in text.splitlines():
        if in_comment or line.lstrip().startswith("<!--"):
            in_comment = "-->" not in line
        elif line.startswith("## "):
            cur = {"title": line[3:].strip(), "lines": [], "graphic": None}
            slides.append(cur)
        elif cur is not None and line.startswith("graphic:"):
            cur["graphic"] = line.split(":", 1)[1].strip()
        elif cur is not None:
            cur["lines"].append(line)
    out = [(c["title"], "\n".join(c["lines"]).strip(), c["graphic"]) for c in slides]
    out = [x for x in out if x[0] and x[1]]
    return out or None


_LABEL = re.compile(r"\s*\**\[(?:built|being built|planned|given)\]\**")
_SOURCE = re.compile(r"\s*\([^()]*(?:\b(?:docs|config|pipeline|app|tests|transcripts)/|LEARNINGS\.md)[^()]*\)")


# plain words for the config keys a slide lists (a key without a label fails a test)
INTEREST_LABELS = {"default": "default", "no_abitur": "no Abitur", "working_professional": "working professional",
                   "career_changer": "career changer", "first_degree": "first degree", "cost": "cost"}
TOP_FACT_LABELS = {"admission_abitur": "admission", "price": "price", "duration": "duration",
                   "state_recognition": "recognition", "degree": "degree"}


def slide_fill() -> dict[str, str]:
    """{interests} {stages} {top_facts} of a slide, read from config in the config's order."""
    spec = load_yaml(ROOT / "config" / "personalisation.yaml")
    top = (load_yaml(ROOT / "config" / "settings.yaml") or {}).get("top_facts") or []
    words = lambda keys, labels: ", ".join(labels.get(k, k) for k in keys)    # noqa: E731
    rounds = (load_yaml(ROOT / "config" / "settings.yaml") or {}).get("max_rounds")
    return {"interests": words(spec["interests"], INTEREST_LABELS), "stages": ", ".join(spec["stages"]),
            "top_facts": words(top, TOP_FACT_LABELS), "max_rounds": str(rounds)}


def slide_text(body: str) -> str:
    """What the slide shows: the labels and the file paths in parentheses stay in the doc only."""
    text = re.sub(r"[ \t]+\n", "\n", _SOURCE.sub("", _LABEL.sub("", body)))
    for key, value in slide_fill().items():
        text = text.replace("{" + key + "}", value)
    return text


# The slide pictures (the user 2026-12-07: "show the loops, evals and multi-agent system", "easy to
# read", "not as wide as the screen"): small Graphviz loops in the Workbench colours
# (app/theme.py FALLBACK / templates/page.css). Names come from code and config, so a picture
# follows the system: the agents from app.loop_view.AGENT_NODE, the stages and entry channels
# from config/personalisation.yaml, max rounds from config/settings.yaml.
_PERSON = 'style="rounded,filled", fillcolor="#00f9ff", color="#1d1d1f", penwidth=1.5'
_AGENT = 'style="rounded,filled", fillcolor="#ffffff", color="#59595e"'
_PLANNED = 'style="rounded,dashed", fillcolor="#ffffff", color="#59595e", fontcolor="#59595e"'
_NOTE = 'shape=note, style="filled", fillcolor="#f3f3f5", color="#d9d9dd", fontsize=11'


def _dot(rankdir: str, body: list[str]) -> str:
    return "\n".join(["digraph g {", f"  rankdir={rankdir}; nodesep=0.35; ranksep=0.45; bgcolor=transparent;",
                      '  node [shape=box, fontname="Helvetica", fontsize=12, margin="0.12,0.06", '
                      'color="#59595e"];',
                      '  edge [fontname="Helvetica", fontsize=10, color="#59595e", fontcolor="#59595e"];',
                      *body, "}"])


def _n(key: str, label: str, style: str) -> str:
    return f'  "{key}" [label="{label}", {style}];'


def _agent(name: str) -> str:
    """An agent's name as the loop's code calls it, in brackets after the plain job."""
    from app.loop_view import AGENT_NODE
    assert name in AGENT_NODE, name          # a renamed agent fails the drift test, never silently
    return name.replace("_", " ")


def big_loop_dot() -> str:
    """Two rows that close into a loop: what is built on top, the planned return path below."""
    return _dot("TB", [
        _n("ask", "Request\\n(person, in the chat)", _PERSON),
        _n("build", "Research, write, check\\n(AI helpers)", _AGENT),
        _n("ok", "Approve exceptions\\nand go live (person)", _PERSON),
        _n("live", "Live page", _AGENT),
        _n("data", "Data from visitors", _PLANNED),
        _n("improve", "Improve and test", _PLANNED),
        '  { rank=same; ask; build; ok; live; }',
        '  { rank=same; improve; data; }',
        '  ask -> build -> ok -> live [penwidth=1.5];',
        '  live -> data [style=dashed];',
        '  improve -> data [style=dashed, dir=back];',
        '  build -> improve [style=dashed, dir=back];'])


def build_loop_dot() -> str:
    """Top row: facts, write, check, final read. Bottom row: the fix loop under the checks, the
    evals note and the person at the end."""
    rounds = int((load_yaml(ROOT / "config" / "settings.yaml") or {}).get("max_rounds", 0))
    return _dot("TB", [
        _n("facts", f"Read facts\\n({_agent('extractor')})", _AGENT),
        _n("write", f"Write the page\\n({_agent('writer')})", _AGENT),
        _n("check", f"Checks + AI reviewer\\n({_agent('judge')})", _AGENT),
        _n("fresh", f"Final read\\n({_agent('fresh_check')})", _AGENT),
        _n("fix", f"Fix what failed\\n({_agent('reviser')})", _AGENT),
        _n("guard", "Safety check\\n(regression guard)", _AGENT),
        _n("ok", "Person approves,\\ngoes live", _PERSON),
        _n("evals", "Evals: every check must\\ncatch a wrong page; new AI\\ninstructions pass test pages", _NOTE),
        '  { rank=same; facts; write; check; fresh; }',
        '  { rank=same; evals; fix; guard; ok; }',
        '  facts -> write -> check;',
        '  check -> fresh [label="all pass"];',
        '  fresh -> ok;',
        '  check -> fix [label="failed", penwidth=2];',
        '  fix -> guard [penwidth=2];',
        f'  check -> guard [dir=back, label="again, max {rounds}", penwidth=2];',
        '  evals -> write [style=dotted, arrowhead=none];'])


# plain words for the personalisation config keys the journey picture shows (a test fails on a
# key without words, so a new channel or event shows up here)
ENTRY_WORDS = {"search": "a Google search", "social": "social media", "none": "a direct visit",
               "ai_assistant": "an AI chat", "email": "an email", "cost_search": "a search about cost",
               "model_ad": "a study-model ad", "brand_search": "a search for IU",
               "known_lead": "a known contact (lead)", "cost_table_opened": "opened the costs",
               "model_link_opened": "opened a study model", "finder_finished": "finished the study finder"}
SECOND_WORDS = {"brochure": "brochure button", "advisor": "advisor button",
                "none": "only Studienplatz sichern"}


def journey_dot() -> str:
    """Entry channels (config stage_rules.start) on the left, the stages in a row, what moves a
    visitor on (stage_rules.moves_up), and the second button each stage shows."""
    spec = load_yaml(ROOT / "config" / "personalisation.yaml") or {}
    rules = (spec.get("signals") or {}).get("stage_rules") or {}
    stages = list((spec.get("stages") or {}).items())
    body = []
    for i, (stage, rule) in enumerate(stages):
        second = str((rule or {}).get("secondary") or "none")
        body.append(_n(f"s:{stage}", f"{stage.capitalize()}\\n{SECOND_WORDS.get(second, second)}", _AGENT))
        came = [ENTRY_WORDS.get(k, k) for k, v in (rules.get("start") or {}).items()
                if v == stage and k != "none"]
        if came:
            body.append(_n(f"in:{stage}", "\\n".join(came), _NOTE))
            body.append(f'  "in:{stage}" -> "s:{stage}" [style=dashed];')
        if i:
            moved = [ENTRY_WORDS.get(k, k) for k, v in (rules.get("moves_up") or {}).items() if v == stage]
            label = " / ".join(moved)
            body.append(f'  "s:{stages[i - 1][0]}" -> "s:{stage}" [penwidth=2'
                        + (f', label="{label}"' if label else "") + "];")
    body.append("  { rank=same; " + " ".join(f'"s:{st}";' for st, _ in stages) + " }")
    return _dot("TB", body)


def data_loop_dot() -> str:
    """Top: the refresh loop (built). Below: the planned learning loop through the live page."""
    return _dot("TB", [
        # "daily check" sits in the box: as a label on the return line, the line struck it through
        _n("change", "Daily check: iu.de or\\nan official source changes", _AGENT),
        _n("rebuild", "Rebuild from new facts,\\ncheck again", _AGENT),
        _n("ok", "Person approves", _PERSON),
        _n("live", "Live page", _AGENT),
        _n("track", "Tracking", _PLANNED),
        _n("ab", "A/B test", _PLANNED),
        _n("win", "Person picks\\nthe winner", _PLANNED),
        '  { rank=same; change; rebuild; ok; live; }',
        '  { rank=same; win; ab; track; }',
        '  change -> rebuild -> ok -> live [penwidth=1.5];',
        # from the boxes' top edges, so the return line arcs above them instead of through them
        '  change:n -> live:n [dir=back, constraint=false];',
        '  live -> track [style=dashed];',
        '  ab -> track [style=dashed, dir=back];',
        '  win -> ab [style=dashed, dir=back];',
        '  ok -> win [style=dashed, dir=back];'])


GRAPHICS = {"big_loop": big_loop_dot, "build_loop": build_loop_dot, "journey": journey_dot,
            "data_loop": data_loop_dot}
PICTURE_BELOW = {"big_loop"}      # slide 1 reads words first, then picture (the user, 2026-12-07)


def tier_name(tier: str) -> str:
    return TIER_NAMES.get(tier) or tier.replace("_", " ").capitalize()


def check_name(name: str) -> str:
    return PLAIN_CHECK_NAMES.get(name) or NAMES.get(name) or name.replace("_", " ").capitalize()


def loop_step_rows() -> list[tuple[str, str, str]]:
    return [(k, label, fix_loop.LOOP_WHY.get(k) or NR) for k, label in fix_loop.LOOP_STEPS.items()]


def tier_rows(cfg: dict) -> list[tuple[str, list[dict]]]:
    loop = (cfg or {}).get("loop") or {}
    tiers = list(loop.get("tiers") or [])
    default = loop.get("default_tier") or "style_guide"
    checks = loop.get("checks") or {}
    return [(t, [{"name": n, "label": check_name(n)} for n, d in checks.items()
                 if ((d or {}).get("tier") or default) == t]) for t in tiers]


CHECK_WHY = ROOT / "config" / "check_why.yaml"


def check_rows(cfg: dict, why: dict | None = None) -> tuple[list[tuple[str, list[dict]]], int]:
    """The checks a reader sees, grouped by the tier the loop ranks them in (a catalogue row
    takes the highest tier among its code checks): ([(tier, [{name, what, why}])], hidden).
    why comes from config/check_why.yaml (display only, outside the gated build.yaml).
    hidden = rows shown only when they fail (a pipeline error, not a page problem)."""
    loop = (cfg or {}).get("loop") or {}
    tiers = list(loop.get("tiers") or [])
    groups: dict[str, list[dict]] = {t: [] for t in tiers}
    hidden = 0
    why = why if why is not None else (load_yaml(CHECK_WHY) or {})
    from pipeline.lighthouse import not_implemented_rows
    off = {r["key"] for r in not_implemented_rows(cfg)}
    for key, row in ((cfg or {}).get("checks") or {}).items():
        if not isinstance(row, dict):
            continue
        if row.get("hidden_unless_fail"):
            hidden += 1
            continue
        members = row.get("members") or [key]
        best = min(fix_loop.rank(m, cfg) for m in members)
        t = tiers[best] if best < len(tiers) else "other"
        what = PLAIN_CHECK_WHAT.get(key) or str(row.get("ui_line") or NR)
        if key in off:      # Lighthouse switched off (the user 2026-12-07): listed, not running
            what = f"Not implemented (switched off). {what}"
        groups.setdefault(t, []).append({"name": PLAIN_CHECK_NAMES.get(key) or str(row.get("label") or check_name(key)),
                                         "what": what,
                                         "why": str(why.get(key) or NR)})
    return [(t, rows) for t, rows in groups.items() if rows], hidden


def tier_order_text(cfg: dict) -> str:
    return " > ".join(tier_name(t) for t, _ in tier_rows(cfg))


def _md(text: str) -> str:
    """Plain text for st.markdown (no raw html is allowed there): markdown marks are escaped."""
    return "".join("\\" + c if c in "\\`*_{}[]<>#|$" else c for c in str(text))


def tiers_md(cfg: dict) -> str:
    """The priority order, highest first, with the checks in each tier."""
    return "\n".join(f"{i}. **{_md(tier_name(t))}**: " + ", ".join(_md(c["label"]) for c in cs)
                     for i, (t, cs) in enumerate(tier_rows(cfg), 1))


def rules_md(cfg: dict) -> str:
    hard = _md(tier_name(fix_loop.HARD))
    return (
        "- **Keep or undo.** After a fix (patch) the checks run again. If it broke only checks "
        "that matter less than the most important one it fixed, the fix is kept and the clash is "
        f"written down (logged). It is undone (reverted) if it broke any of the {hard}, a check "
        "of equal or higher priority (one that matters equally or more), or a check while "
        "fixing none; the next try is told which check it broke.\n"
        "- **Different approach.** Each time the same problems come back, the AI fixer (reviser) "
        "gets one more try with the whole page open and may leave out a less important check that "
        "keeps clashing. Only if the same problems come back after that does the cycle stop and "
        "ask.\n"
        "- **Code settles what it can, without inventing.** A frequent question no fact answers "
        "leaves as a gap; an outside fact gets its publisher added (laut …); a flagged opening "
        "line for a visitor interest is dropped, and a flagged default one becomes a plain "
        "question; a fact cited twice and a flagged sentence in a role card are taken out. A "
        "programme name next to „…studium“ is only a style note.")


def step_line(label: str, why: str) -> str:
    """One step: the label in bold, a full stop only when the label has no punctuation yet."""
    label = _md(label)
    return f"**{label if label[-1:] in ('.', '?', '!') else label + '.'}** {_md(why)}"


def rounds_line(settings: dict) -> str:
    n = (settings or {}).get("max_rounds")
    return (f"At most {n} tries (rounds). The limit is there so a page that cannot be fixed stops "
            "and asks the user instead of running up the cost of AI calls." if n is not None
            else f"Maximum tries (rounds): {NR}.")


def proof_line(path: Path | None = None) -> str:
    try:
        p = load_yaml(Path(path or PROOF))
        old, new = p["old"], p["new"]
        run = p.get("run")
        kind = ("real AI calls" if run == "live" else f"run: {run}" if run
                else "kind of run not recorded")
        return (f"Latest test of the write-and-check cycle ({p['date']}, {p['cases']} test pages "
                f"with a deliberate fault (planted-failure cases), {kind}). Old cycle: "
                f"{old['calls']} AI calls, ${old['cost_usd']:.2f}, {old['fixed']} of {old['of']} "
                f"fixed in {old['rounds']} tries (rounds). New cycle: {new['calls']} AI calls, "
                f"${new['cost_usd']:.2f}, {new['fixed']} of {new['of']} fixed in {new['rounds']} "
                "tries (rounds).")
    except (OSError, ValueError, KeyError, TypeError):
        return f"Latest test of the write-and-check cycle: {NR}."


# the settings and configs the trust lines read their numbers from
EXTRACTOR_EVALS = ROOT / "config" / "extractor_evals.yaml"
SETTINGS = ROOT / "config" / "settings.yaml"


def trust_rows(cfg: dict, models: dict, settings: dict | None = None,
               extractor_cfg: dict | None = None) -> list[tuple[str, list[str]]]:
    """[(plain line, [the modules or files behind it])]: the frameworks and evals that make an
    outgoing page right. Numbers come from config, the live proof from docs/loop_proof.yaml."""
    from app import loop_view
    settings = settings if settings is not None else (load_yaml(SETTINGS) or {})
    extractor_cfg = extractor_cfg if extractor_cfg is not None else (load_yaml(EXTRACTOR_EVALS) or {})
    hard = next((cs for t, cs in tier_rows(cfg) if t == fix_loop.HARD), [])
    agents = (models or {}).get("agents") or {}
    writer, judge = agents.get("writer") or NR, agents.get("judge") or NR
    fresh = agents.get("fresh_check") or NR
    same = writer == judge and writer != NR
    evals = (settings or {}).get("evals") or {}
    gate_on = bool(evals.get("gate_on_change"))
    rate = evals.get("judge_min_pass_rate")
    chat = ((settings or {}).get("chat_evals") or {}).get("pass_rate")
    n_checks = len((cfg or {}).get("checks") or {})
    prec, rec = extractor_cfg.get("min_precision"), extractor_cfg.get("min_recall")
    pct = lambda x: f"{round(float(x) * 100)} %" if isinstance(x, (int, float)) else NR   # noqa: E731
    return [
        ("Must-pass rules (hard gates; if any one fails, the page can't be released): "
         + ", ".join(c["label"] for c in hard) + ".", ["config/build.yaml"]),
        ("Every sentence names the facts it rests on (fact ids), and every fact has a "
         "word-for-word quote (verbatim quote) from a saved source; a fact that says more than "
         "its quote is flagged.",
         ["pipeline/fact_decide.py", "pipeline/build/gates.py"]),
        (f"Tests of the checks (check evals): each of the {n_checks} checks in the list is proven "
         "by a deliberately wrong page (planted error) that must fail it and a known-good page "
         "that must pass it. A check without both does not count.",
         ["pipeline/build/evals.py", "tests/evals/check_cases.py"]),
        ("Safety check (regression guard): " + fix_loop.LOOP_WHY["guard"],
         ["pipeline/build/fix_loop.py"]),
        (f"The second AI reviewer (judge) is not the writer: writer {writer}, judge {judge}"
         + (" (the same AI model: not independent)." if same else "."), ["config/models.yaml"]),
        (f"Final read-through (fresh check): {loop_view.AGENT_JOB['fresh_check']} AI model {fresh}.",
         ["pipeline/build/agents.py"]),
        ("Test before a real build (prompt and rule gate): "
         + ("the write-and-check cycle's test pages with a deliberate fault (planted failures, test "
            "E1) run on any change to the instructions to the AI (prompt) of the writer, fixer "
            "(reviser) or reviewer (judge), or to the rule settings (config), and must each be "
            f"fixed within the limit on tries (round cap); the reviewer's tests (judge evals, test "
            f"E2, at least {pct(rate)}) run only when the reviewer's instructions changed. A "
            "failing change is rejected and the last passing set stays in use; with none, the "
            "build runs but is flagged. Tests that cannot run are logged as "
            "not run."
            if gate_on else "switched off in config/settings.yaml (evals.gate_on_change)."),
         ["pipeline/build/prompt_gate.py", "config/settings.yaml"]),
        (f"Fact-reader tests (extractor evals): precision (how many picked facts are right) at least "
         f"{pct(prec)} and recall (how many real facts are found) at least {pct(rec)} on labelled "
         "facts. The automatic test suite fails when the fact reader's instructions "
         "(prompts/extractor.md), the field list or the AI model changed without a passing test "
         "run. prompts/extractor_independent.md is not covered.",
         ["pipeline/extractor_evals.py", "config/extractor_evals.yaml"]),
        ("Source tests (source evals): a new source website (host) is used only after it passes a "
         "fixed list of tests, or when a person lists it in config/sources.yaml; forum websites "
         "are never approved by the tests.",
         ["pipeline/source_evals.py", "config/source_evals.yaml", "config/sources.yaml"]),
        (f"Chat tests (chat evals): the request chat must pass labelled test cases at a rate of at "
         f"least {pct(chat)} before a change to the chat's instructions counts.",
         ["app/chat_evals.py", "config/settings.yaml"]),
        ("Saved reference results (golden files): the result of an offline demo build is pinned; "
         "it changes only through a logged update with a reason.",
         ["tests/test_golden.py", "tests/golden/GOLDEN_UPDATE.md"]),
        ("The AI helpers' decisions are written down (logged) with their reason in the programme's "
         "decision log.", ["pipeline/decisions.py"]),
        (proof_line(), ["docs/loop_proof.yaml"]),
    ]


def trust_items(cfg: dict, models: dict, settings: dict | None = None) -> list[str]:
    return [_md(f"{text} ({', '.join(mods)})") for text, mods in trust_rows(cfg, models, settings)]
