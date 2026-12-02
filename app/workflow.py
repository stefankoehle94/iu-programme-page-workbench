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
                  pages_dir: Path, keywords_dir: Path | None = None) -> dict:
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
        elif key == "seo":
            from app.keywords import page_keywords
            status[key] = ("done" if page_keywords(slug, keywords_dir, decisions=[])
                           else fallback(key))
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


# ---------- How it works (Workbench v3, approved 2026-12-02): the automated flow ----------
# Four big boxes: the user starts, agents decide and log, the user publishes. Exceptions and
# the learning loop as lanes below. Styles live in app/theme.py (IU tokens).
FLOW = [
    ("user", "1 · Create page", "Picks a programme and clicks <b>Create page</b>. "
     "Nothing else is needed to start.", ()),
    ("agents", "2 · Research &amp; facts", "Save IU's pages. Extract facts with quotes; coded "
     "gates accept, trim or reject each one. Pick keywords with search volume.", ("extractor",)),
    ("agents", "3 · Write &amp; check", "The writer builds the page from accepted facts only. "
     "Checks and the judge score it; the reviser fixes it. Up to 3 rounds.",
     ("writer", "judge", "reviser")),
    ("user", "4 · Publish", "Released at score 80+ with every hard check passing. "
     "The user decides when it goes live.", ()),
]
EXCEPTION_LANE = ("<b>Exceptions go to the user</b> · any step can stop here: a top fact is "
                  "missing · a conflict the rules can't settle · a check still fails after 3 "
                  "rounds · a step failed or isn't built. Everything else is decided by the "
                  "pipeline and <b>logged with its reason</b>; the user can overrule any decision.")
LOOP_LANE = ("<b>↻ Learning loop (after publish)</b> · track visitors → A/B test variants → a "
             "fixed statistical rule picks the winner → winners update the writing rules → the "
             "next <b>Create page</b> uses them.")


def how_it_works_html(models: dict) -> str:
    """The 'How it works' diagram as plain HTML boxes, readable without zooming.
    Agent boxes name their models from config/models.yaml."""
    from html import escape
    boxes = []
    for who, title, text, agents in FLOW:
        used = [f"{a} {escape(str(models[a]))}" for a in agents if models.get(a)]
        boxes.append(
            f"<div class='wb-box{' wb-user' if who == 'user' else ''}'>"
            f"<span class='wb-who'>{'The user' if who == 'user' else 'Agents'}</span>"
            f"<h3>{title}</h3><p>{text}</p>"
            + (f"<div class='wb-models'>{' · '.join(used)}</div>" if used else "") + "</div>")
    return ("<div class='wb-flow'>" + "".join(boxes) + "</div>"
            f"<div class='wb-lane wb-exc-lane'>{EXCEPTION_LANE}</div>"
            f"<div class='wb-lane wb-loop'>{LOOP_LANE}</div>"
            "<div class='wb-legend'><span><span class='wb-dot wb-dot-user'>"
            "</span>the user</span><span><span class='wb-dot wb-dot-agent'>"
            "</span>agents: decide and log</span><span><span class='wb-dot wb-dot-exc'></span>exception</span></div>")


_ICON = {"wb-done": "✓", "wb-exc": "!", "wb-run": "…", "wb-nb": "", "wb-todo": "○"}


def open_step_from_param(value: str | None, steps: list[dict]) -> str | None:
    """The ?step= value from a chip link: a known step key, or None (closed)."""
    return value if value in {s["key"] for s in steps} else None


def progress_strip_html(slug: str, steps: list[dict], status: dict, lines: dict,
                        exception_steps: set, open_step: str | None = None) -> str:
    """8 clickable chips: state colour + one line. A chip link opens that step."""
    from html import escape
    from urllib.parse import quote
    chips = []
    for s in steps:
        key = s["key"]
        cls = ("wb-exc" if key in exception_steps else
               {"done": "wb-done", "todo": "wb-todo", "failed": "wb-exc",
                "not_built": "wb-nb"}.get(status.get(key), "wb-todo"))
        line = lines.get(key) or ("Not built yet" if cls == "wb-nb" else "")
        icon = _ICON[cls]
        is_open = key == open_step
        cls += " wb-open" if is_open else ""
        # the link carries the toggle: the open chip closes, any other chip opens
        href = f"?page={quote(slug)}" + ("" if is_open else f"&amp;step={key}")
        chips.append(f"<a href='{href}' class='wb-chip {cls}' "
                     f"target='_self' title='{escape(s['name'])}: {escape(s.get('hint', ''))}'>"
                     f"<b>{icon} {s['id']} {escape(s.get('short', s['name']))}</b>"
                     f"<span>{escape(line)}</span></a>")
    return "<div class='wb-strip'>" + "".join(chips) + "</div>"   # styles: app/theme.py
