"""The How it works screen's parts (the user 2026-12-06, v2): the case block (removable), input
needed, the agent table, the evals per create step, the build loop step by step, the checks and
why you can trust it. Everything is read from code and files: LOOP_STEPS / LOOP_WHY
(pipeline/build/fix_loop.py), AGENT_* and STEP_EVALS (app/loop_view.py), config/build.yaml,
config/settings.yaml, config/models.yaml, docs/case_answer.md and docs/loop_proof.yaml.

  case_answer(path)        (title, [(heading, markdown)]) from the doc, or None if it is missing
                           or unreadable; sections are split at "## "
  case_block_enabled(s)    config/settings.yaml how_it_works.case_block (default: shown)
  agent_rows(models)       one dict per agent: job, why, model, evals, failure
  step_eval_rows()         [(step label, [(what, path)])] for every create step
  loop_step_rows()         [(key, label, why)] for every loop step
  tier_rows(cfg)           [(tier, [{"name", "label"}])] in priority order
  check_rows(cfg)          ([(tier, [{"name", "what", "why"}])], hidden count) for the list
  tiers_md / rules_md / rounds_line   the loop explained (markdown)
  trust_rows / trust_items the "why you can trust it" lines with the module behind each
"""
from __future__ import annotations

from pathlib import Path

from app.page_checks import NAMES
from pipeline.build import fix_loop
from pipeline.util import load_yaml

ROOT = Path(__file__).resolve().parents[1]
CASE_DOC = ROOT / "docs" / "case_answer.md"
PROOF = ROOT / "docs" / "loop_proof.yaml"
MISSING = "The case answer (docs/case_answer.md) could not be read, so it is not shown."
NR = "not recorded"

TIER_NAMES = {"hard_gate": "Hard gates", "facts": "Facts", "style_guide": "Style guide",
              "seo": "SEO"}


INPUT_TITLE = "Input needed"
AGENTS_TITLE = "Agents running"
# what the user gives, and the code each one points to (a test fails if a pointer is removed)
INPUT_NEEDED = [
    {"title": "Define the page",
     "text": "In the Workbench chat: say which page you want, new or improved.",
     "points_to": ("app.request_agent", "Chat")},
    {"title": "Answer the missing-facts card",
     "text": "When top facts are still missing after research, the run stops before Write "
             "with one card that asks for each; empty answers stay gaps.",
     "points_to": ("pipeline.step_gates", "missing_fact_fields")},
    {"title": "Answer a stop card",
     "text": "One question when the loop is stuck, for example upload the page that shows a "
             "fact, or accept a gap.",
     "points_to": ("pipeline.build.stop_card", "stop_card")},
    {"title": "Mark it live",
     "text": "Publish this version. Local only: no CMS is connected.",
     "points_to": ("app.refresh_view", "publish_version")},
]


def case_block_enabled(settings: dict | None) -> bool:
    """config/settings.yaml how_it_works.case_block; shown unless it is switched off."""
    cfg = (settings or {}).get("how_it_works")
    return bool(cfg.get("case_block", True)) if isinstance(cfg, dict) else True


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


def agent_md(row: dict) -> str:
    """One agent as markdown: name and model, job, why, evals with their module, failure."""
    evals = "; ".join(f"{_md(t)} ({_md(p)})" for t, p in row["evals"]) or NR
    return (f"**{_md(row['agent'])}** ({_md(row['model'])}): {_md(row['job'])}\n"
            f"  - Why it exists: {_md(row['why'])}\n"
            f"  - Checked by: {evals}\n"
            f"  - When it fails: {_md(row['failure'])}")


def step_eval_rows() -> list[tuple[str, list[tuple[str, str]]]]:
    """[(step label, [(what it checks, module or file)])] in the create order."""
    from app import loop_view
    from pipeline.create import STEP_LABEL, STEP_ORDER
    return [(STEP_LABEL[s], [(what, path) for _short, what, path in loop_view.STEP_EVALS.get(s, [])])
            for s in STEP_ORDER]


def case_answer(path: Path | None = None):
    """(title, [(heading, body)]) from the markdown doc; None when it cannot be read."""
    try:
        text = Path(path or CASE_DOC).read_text("utf-8")
    except (OSError, ValueError):
        return None
    lines, title, sections, cur = [], None, [], None
    in_comment = False
    for line in text.splitlines():
        if in_comment or line.lstrip().startswith("<!--"):
            in_comment = "-->" not in line
            continue
        if line.startswith("## "):
            cur = (line[3:].strip(), [])
            sections.append(cur)
        elif line.startswith("# ") and title is None:
            title = line[2:].strip()
        elif cur is not None:
            cur[1].append(line)
    out = [(h, "\n".join(b).strip()) for h, b in sections]
    out = [(h, b) for h, b in out if h and b]
    return (title or "The case and our answer", out) if out else None


def tier_name(tier: str) -> str:
    return TIER_NAMES.get(tier) or tier.replace("_", " ").capitalize()


def check_name(name: str) -> str:
    return NAMES.get(name) or name.replace("_", " ").capitalize()


def loop_step_rows() -> list[tuple[str, str, str]]:
    return [(k, label, fix_loop.LOOP_WHY.get(k) or NR) for k, label in fix_loop.LOOP_STEPS.items()]


def tier_rows(cfg: dict) -> list[tuple[str, list[dict]]]:
    loop = (cfg or {}).get("loop") or {}
    tiers = list(loop.get("tiers") or [])
    default = loop.get("default_tier") or "style_guide"
    checks = loop.get("checks") or {}
    return [(t, [{"name": n, "label": check_name(n)} for n, d in checks.items()
                 if ((d or {}).get("tier") or default) == t]) for t in tiers]


def check_rows(cfg: dict) -> tuple[list[tuple[str, list[dict]]], int]:
    """The checks a reader sees, grouped by the tier the loop ranks them in (a catalogue row
    takes the highest tier among its code checks): ([(tier, [{name, what, why}])], hidden).
    hidden = rows shown only when they fail (a pipeline error, not a page problem)."""
    loop = (cfg or {}).get("loop") or {}
    tiers = list(loop.get("tiers") or [])
    groups: dict[str, list[dict]] = {t: [] for t in tiers}
    hidden = 0
    for key, row in ((cfg or {}).get("checks") or {}).items():
        if not isinstance(row, dict):
            continue
        if row.get("hidden_unless_fail"):
            hidden += 1
            continue
        members = row.get("members") or [key]
        best = min(fix_loop.rank(m, cfg) for m in members)
        t = tiers[best] if best < len(tiers) else "other"
        groups.setdefault(t, []).append({"name": str(row.get("label") or check_name(key)),
                                         "what": str(row.get("ui_line") or NR),
                                         "why": str(row.get("why") or NR)})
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
        "- **Keep or undo.** After a patch the checks run again. If it broke only checks of "
        "lower priority than the best one it fixed, the patch is kept and the clash is logged. "
        f"It is undone if it broke any {hard} check, a check of equal or higher priority, or a "
        "check while fixing none; the next try is told which check it broke.\n"
        "- **Other approach.** Each time the same failures come back, the reviser gets one more "
        "try with the whole page open and may leave out a lower-priority check that keeps "
        "clashing. Only if the same failures come back after that does the loop stop and ask.")


def step_line(label: str, why: str) -> str:
    """One step: the label in bold, a full stop only when the label has no punctuation yet."""
    label = _md(label)
    return f"**{label if label[-1:] in ('.', '?', '!') else label + '.'}** {_md(why)}"


def rounds_line(settings: dict) -> str:
    n = (settings or {}).get("max_rounds")
    return (f"At most {n} rounds. The cap is there so a page that cannot be fixed stops and "
            "asks the user instead of burning model calls." if n is not None
            else f"Maximum rounds: {NR}.")


def proof_line(path: Path | None = None) -> str:
    try:
        p = load_yaml(Path(path or PROOF))
        old, new = p["old"], p["new"]
        run = p.get("run")
        kind = ("real model calls" if run == "live" else f"run: {run}" if run
                else "kind of run not recorded")
        return (f"Latest test of the loop ({p['date']}, {p['cases']} planted-failure cases, "
                f"{kind}). Old loop: {old['calls']} calls, ${old['cost_usd']:.2f}, "
                f"{old['fixed']} of {old['of']} fixed in {old['rounds']} rounds. New loop: "
                f"{new['calls']} calls, ${new['cost_usd']:.2f}, {new['fixed']} of {new['of']} "
                f"fixed in {new['rounds']} rounds.")
    except (OSError, ValueError, KeyError, TypeError):
        return f"Latest test of the loop: {NR}."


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
        ("Hard gates (any one fails: the page can't be released): "
         + ", ".join(c["label"] for c in hard) + ".", ["config/build.yaml"]),
        ("Every sentence cites fact ids, and every fact has a verbatim quote from a saved "
         "source; a fact that says more than its quote is flagged.",
         ["pipeline/fact_decide.py", "pipeline/build/gates.py"]),
        (f"Check evals: each of the {n_checks} checks in the catalogue is proven by a planted-bad "
         "page that must fail it and a known-good page that must pass it. A check without both "
         "does not count.", ["pipeline/build/evals.py", "tests/evals/check_cases.py"]),
        ("Regression guard: " + fix_loop.LOOP_WHY["guard"], ["pipeline/build/fix_loop.py"]),
        (f"The judge is not the writer: writer {writer}, judge {judge}"
         + (" (the same model: not independent)." if same else "."), ["config/models.yaml"]),
        (f"Fresh check: {loop_view.AGENT_JOB['fresh_check']} Model {fresh}.",
         ["pipeline/build/agents.py"]),
        ("Prompt and rule gate (E1, E2): "
         + (f"a changed writer, reviser or judge prompt, or changed rule config, must pass the "
            f"judge evals (at least {pct(rate)}) and the loop's planted-failure cases before a "
            "real build; a failing change is rejected and the last good set stays in use."
            if gate_on else "switched off in config/settings.yaml (evals.gate_on_change)."),
         ["pipeline/build/prompt_gate.py", "config/settings.yaml"]),
        (f"Extractor evals: precision at least {pct(prec)} and recall at least {pct(rec)} on "
         "labelled facts; a changed extractor prompt without a passing run is blocked.",
         ["pipeline/extractor_evals.py", "config/extractor_evals.yaml"]),
        ("Source evals: a new source host is used only after it passes a fixed list; forum "
         "hosts are never approved, whatever the evals say.",
         ["pipeline/source_evals.py", "config/source_evals.yaml"]),
        (f"Chat evals: the request chat must pass labelled cases at a rate of at least "
         f"{pct(chat)} before a chat-prompt change counts.",
         ["app/chat_evals.py", "config/settings.yaml"]),
        ("Golden files: a full build's output is pinned; it changes only through a logged, "
         "reasoned update.", ["tests/test_golden.py", "tests/golden/GOLDEN_UPDATE.md"]),
        ("Agent decisions are logged with their reason in the programme's decision log.",
         ["pipeline/decisions.py"]),
        (proof_line(), ["docs/loop_proof.yaml"]),
    ]


def trust_items(cfg: dict, models: dict, settings: dict | None = None) -> list[str]:
    return [_md(f"{text} ({', '.join(mods)})") for text, mods in trust_rows(cfg, models, settings)]
