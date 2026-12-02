"""The page journey: steps, progress per page, adding a new page."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from pipeline.fetch import tier_for, verify_snapshot

ROOT = Path(__file__).resolve().parent.parent
STEPS_PATH = ROOT / "config" / "workflow.yaml"
SLUG = re.compile(r"^[a-z0-9-]+$")


def load_steps(path: Path | None = None) -> list[dict]:
    data = yaml.safe_load(Path(path or STEPS_PATH).read_text(encoding="utf-8"))
    return sorted(data["steps"], key=lambda s: s["id"])


def _research_status(slug: str, sources_dir: Path) -> str:
    sources_dir = Path(sources_dir)
    if not sources_dir.is_dir():
        return "todo"
    own = []
    for d in sources_dir.iterdir():
        meta = d / "meta.json"
        if not d.is_dir() or not meta.exists():
            continue
        try:
            if yaml.safe_load(meta.read_text(encoding="utf-8")).get("programme") == slug:
                own.append(d)
        except yaml.YAMLError:
            continue
    if not own:
        return "todo"
    return "failed" if any(verify_snapshot(d) for d in own) else "done"


def page_progress(programme: dict, steps: list[dict], sources_dir: Path, facts_dir: Path,
                  pages_dir: Path) -> dict:
    """Status of every step for one page: done, todo, failed or not_built."""
    slug, built = programme.get("slug", ""), {s["key"]: s["built"] for s in steps}
    fallback = lambda key: "todo" if built.get(key) else "not_built"
    status = {}
    for s in steps:
        key = s["key"]
        if key == "define":
            status[key] = "done" if slug and programme.get("name") else "todo"
        elif key == "research":
            status[key] = _research_status(slug, sources_dir)
        elif key == "facts":
            status[key] = "done" if (Path(facts_dir) / f"{slug}.json").exists() else fallback(key)
        elif key == "write":
            status[key] = ("done" if (Path(pages_dir) / slug / "default.html").exists()
                           else fallback(key))
        else:
            status[key] = fallback(key)
    return {"slug": slug, "name": programme.get("name", ""), "steps": status}


def add_programme(config_path: Path, slug: str, name: str, degree: str, hub_url: str,
                  sources_cfg: dict) -> dict:
    """Append a new page to programmes.yaml as text, so comments survive."""
    config_path = Path(config_path)
    text = config_path.read_text(encoding="utf-8")
    existing = {p["slug"] for p in (yaml.safe_load(text) or {}).get("programmes", [])}
    if not SLUG.fullmatch(slug or ""):
        raise ValueError("slug: only a-z, 0-9 and '-'")
    if slug in existing:
        raise ValueError(f"slug '{slug}' already exists")
    if not (name or "").strip():
        raise ValueError("name is empty")
    if hub_url:
        if not hub_url.startswith("https://"):
            raise ValueError("hub URL must start with https://")
        if tier_for(hub_url, sources_cfg) == "blocked":
            raise ValueError("hub URL host is not allowed in config/sources.yaml")
    rec = {"slug": slug, "name": name.strip(), "degree": degree or "", "hub_url": hub_url or ""}
    block = "".join(f"\n    {k}: {yaml.safe_dump(v, allow_unicode=True).strip().removesuffix('...').strip()}"
                    for k, v in rec.items() if k != "slug")
    entry = f"  - slug: {slug}{block}\n"
    new_text = text.rstrip("\n") + "\n" + entry
    before, after = yaml.safe_load(text) or {}, yaml.safe_load(new_text) or {}
    expected = before.get("programmes", []) + [{**rec, "slug": slug}]
    if after.get("programmes") != expected or {k: v for k, v in after.items()
                                               if k != "programmes"} != {
            k: v for k, v in before.items() if k != "programmes"}:
        raise ValueError("programmes.yaml layout is unexpected; add the page in the file")
    config_path.write_text(new_text, encoding="utf-8")
    return rec


# ---------- overview diagram (Stefan, 2026-12-02) ----------
# Per step: (kind, label, agent key or None). kind: agent = model call, code = coded check
# or script, human = Stefan decides, tool = outside data source.
PIPELINE_NODES = {
    "define":   [("human", "Stefan picks a page\nor adds a new one", None)],
    "research": [("code", "Snapshot iu.de pages\n(robots.txt, allowed domains)", None),
                 ("code", "Source tiers + hashes", None)],
    "facts":    [("agent", "Extractor agent\nproposes facts + quotes", "extractor"),
                 ("code", "Fact gates: quote on page,\nscope, numbers, tiers", None),
                 ("agent", "Conflict explainer", "conflict_explainer"),
                 ("human", "Stefan reviews high-risk facts,\nconflicts, same-meaning groups", None)],
    "seo":      [("code", "Keyword ideas from sources", None),
                 ("tool", "Search volume tool\n(not connected yet)", None),
                 ("human", "Stefan approves keywords", None)],
    "write":    [("agent", "Writer agent\npage from facts only", "writer"),
                 ("code", "Text checks: Du, 1 CTA,\nno pressure, readability, SEO", None),
                 ("agent", "Judge agent\nevery claim vs facts", "judge"),
                 ("agent", "Reviser agent\nfixes what failed", "reviser"),
                 ("human", "Stefan approves the page", None)],
    "variants": [("agent", "Writer: variant per entry point", "writer"),
                 ("code", "Same checks + judge", None),
                 ("human", "Stefan approves variants", None)],
    "interact": [("code", "Intent rules (?intent=)", None),
                 ("agent", "Intent classifier (optional)", "intent")],
    "tracking": [("code", "Own tracker +\nsimulated visitors", None),
                 ("code", "A/B result + learnings", None),
                 ("human", "Stefan approves the winner", None)],
}
_STYLE = {"agent": 'shape=box, style="rounded,filled", fillcolor="#dbe8ff"',
          "code": 'shape=box, style="filled", fillcolor="#eeeeee"',
          "human": 'shape=box, style="rounded,filled,bold", fillcolor="#ffd8a8"',
          "tool": 'shape=cylinder, style="filled", fillcolor="#e6f4ea"'}


def _q(text: str) -> str:
    return '"' + text.replace('"', "'").replace("\n", "\\n") + '"'


def pipeline_dot(steps: list[dict], models: dict) -> str:
    """Graphviz text of the whole pipeline: steps left to right, agents with their model,
    coded checks, and every point where Stefan decides. Unbuilt steps are dashed."""
    lines = ["digraph pipeline {", "  rankdir=TB; compound=true; nodesep=0.3; ranksep=0.35;",
             '  node [fontname="Helvetica", fontsize=11]; edge [color="#555555"];']
    last_of_prev, prev_key = None, None
    first_of = {}
    for s in steps:
        nodes = PIPELINE_NODES.get(s["key"], [])
        if not nodes:
            continue
        style = "solid" if s.get("built") else "dashed"
        status = "" if s.get("built") else " (not built yet)"
        lines.append(f"  subgraph cluster_{s['key']} {{")
        lines.append(f"    label={_q(f'{s['id']}. {s['name']}{status}')}; style={style}; "
                     f'color="#888888"; fontname="Helvetica-Bold";')
        ids = []
        for i, (kind, label, agent) in enumerate(nodes):
            nid = f"{s['key']}_{i}"
            if agent:
                label = f"{label}\n[{models.get(agent, '?')}]"
            node_style = _STYLE[kind]
            if not s.get("built"):          # keep the fill colour, add the dashed border
                node_style = node_style.replace('style="', 'style="dashed,', 1)
            lines.append(f"    {nid} [label={_q(label)}, {node_style}];")
            ids.append(nid)
        lines.append(f"    {{rank=same; {'; '.join(ids)};}}")   # one row per step
        lines.append("  }")
        for a, b in zip(ids, ids[1:]):
            lines.append(f"  {a} -> {b};")
        if last_of_prev:                    # step to step, left-aligned rows
            lines.append(f"  {last_of_prev} -> {ids[0]} [penwidth=2, "
                         f"ltail=cluster_{prev_key}, lhead=cluster_{s['key']}];")
        first_of[s["key"]] = ids[0]
        last_of_prev, prev_key = ids[0], s["key"]
    # loops: reviser back to text checks; learnings back to writing
    if "write" in first_of:
        lines.append('  write_3 -> write_1 [label="until checks pass", style=dotted, '
                     "constraint=false];")
    if "tracking" in first_of and "write" in first_of:
        lines.append('  tracking_2 -> write_0 [label="learning loop", style=dotted, '
                     'color="#c92a2a", constraint=false];')
    lines += ["  subgraph cluster_legend {", '    label="legend"; style=solid; color="#cccccc";',
              f"    lg_agent [label=\"Agent [model]\", {_STYLE['agent']}];",
              f"    lg_code [label=\"Code / coded check\", {_STYLE['code']}];",
              f"    lg_human [label=\"Stefan decides\", {_STYLE['human']}];",
              f"    lg_tool [label=\"Outside data\", {_STYLE['tool']}];",
              "    lg_agent -> lg_code -> lg_human -> lg_tool [style=invis];", "  }", "}"]
    return "\n".join(lines)
