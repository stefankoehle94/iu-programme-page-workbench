"""The How it works screen's new parts (the user 2026-12-06): the case answer box, the build loop
step by step, and why you can trust it. Everything is read from code and files: LOOP_STEPS /
LOOP_WHY (pipeline/build/fix_loop.py), config/build.yaml `loop`, config/settings.yaml,
config/models.yaml, docs/case_answer.md and docs/loop_proof.yaml. Nothing is hand-listed here.

  case_answer(path)        (title, [(heading, markdown)]) from the doc, or None if it is missing
                           or unreadable; sections are split at "## "
  loop_step_rows()         [(key, label, why)] for every loop step
  tier_rows(cfg)           [(tier, [{"name", "label"}])] in priority order
  tiers_md / rules_md / rounds_line   the loop explained (markdown)
  trust_items(cfg, models) the "why you can trust it" lines; proof_line(path) the E1 numbers
"""
from __future__ import annotations

import importlib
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


YOU_TITLE = "You do 3 things"
AGENTS_TITLE = "Agents do the rest"
# what the user does, and the code each one points to (a test fails if a pointer is removed)
THREE_THINGS = [
    {"title": "Define the page",
     "text": "In the Workbench chat: say which page you want, new or improved.",
     "points_to": ("app.request_agent", "Chat")},
    {"title": "Answer exceptions",
     "text": "One question on a stop card when the loop is stuck, for example upload the page "
             "that shows a fact, or accept a gap.",
     "points_to": ("pipeline.build.stop_card", "stop_card")},
    {"title": "Mark it live",
     "text": "Publish this version. Local only: no CMS is connected.",
     "points_to": ("app.refresh_view", "publish_version")},
]


def missing_targets(items) -> list[tuple[str, str]]:
    """The (module, name) pointers that no longer exist in code."""
    out = []
    for t in items:
        mod, name = t["points_to"]
        try:
            ok = hasattr(importlib.import_module(mod), name)
        except ImportError:
            ok = False
        if not ok:
            out.append((mod, name))
    return out


def agent_rows(models: dict) -> list[tuple[str, str, str]]:
    """[(agent, one-line job, model name)] for every agent the pipeline really calls."""
    from app import loop_view
    return [(a, loop_view.AGENT_JOB.get(a) or NR,
             loop_view.model_name(models[a]) if (models or {}).get(a) else NR)
            for a in loop_view.AGENT_NODE]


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


def trust_items(cfg: dict, models: dict) -> list[str]:
    hard = next((cs for t, cs in tier_rows(cfg) if t == fix_loop.HARD), [])
    agents = (models or {}).get("agents") or {}
    writer, judge = agents.get("writer") or NR, agents.get("judge") or NR
    same = writer == judge and writer != NR
    items = [
        "Hard gates (any one fails: the page can't be released): "
        + ", ".join(c["label"] for c in hard) + ".",
        "Every sentence cites fact ids, and every fact has a verbatim quote from a saved source.",
        "Each check is tested with a planted error before it counts (project rule, see tests/).",
        "A fix that breaks a higher-priority check is undone, never kept.",
        f"The judge is not the writer: writer {writer}, judge {judge}"
        + (" (the same model: not independent)." if same else "."),
        "Agent decisions are logged with their reason in the programme's decision log.",
        proof_line(),
    ]
    return [_md(t) for t in items]
