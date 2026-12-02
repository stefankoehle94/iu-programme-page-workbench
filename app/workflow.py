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
# Every sentence must be true of the code (Control check 2026-12-02); numbers come from
# config/settings.yaml, step names from config/workflow.yaml.
FLOW = [
    {"who": "user", "steps": ("define",), "title": "Find or define a page",
     "text": "Pick an existing programme page, or add a new one (name, degree, IU page). "
             "{hand_saved}Then click <b>Create page</b>.",
     "agents": ()},
    {"who": "agents", "steps": ("research", "facts", "seo"), "title": "Research, facts, keywords",
     "text": "Save IU's pages and independent official sources (e.g. BERUFENET, KMK). IU pages "
             "prove only IU's own offer; an outside claim without an official source is a gap. "
             "Keywords by search intent and volume, incl. variants and long-tail.",
     "agents": ("extractor",)},
    {"who": "agents", "steps": ("write",), "title": "Write and check",
     "text": "The writer builds the page in IU's design from accepted facts and the keyword "
             "map, incl. FAQ. Coded checks and the judge test it; the reviser fixes what failed, "
             "with the SEO rules for keywords. Up to {max_rounds} rounds.",
     "agents": ("writer", "judge", "reviser")},
    {"who": "user", "steps": (), "title": "Publish",
     "text": "All hard checks pass and the score is {target_score}+: the page is <b>ready to "
             "publish</b> and waits for the user's OK. <b>Why this page</b> explains the result. "
             "Publish is local: it marks the version live in the Workbench; nothing goes to "
             "iu.de or a CMS.",
     "agents": ()},
]
LOOP_STEPS = ("variants", "interact", "tracking")
EXCEPTION_LANE = ("<b>Exceptions go to the user</b> · any step can stop here: a top fact is "
                  "missing · a conflict the rules can't settle · a check still fails after "
                  "{max_rounds} rounds · a step failed or isn't built. Everything else is decided "
                  "by the pipeline and <b>logged with its reason</b>; the user can overrule any "
                  "decision.")
# What each loop step does once built (true of the code on main, 2026-12-02)
LOOP_TEXT = {"variants": "variants per entry point",
             "interact": "personalisation for what the visitor tells us",
             "tracking": "tracking and A/B tests on simulated visitors; a fixed statistical rule "
                         "picks the winner (or keeps the current page) and proposes the next "
                         "page flow, re-checked by the gates; the winner is to promote itself "
                         "to live (decided, not built yet)"}
HAND_SAVED = "Some official pages must be saved by hand first. "


def _loop_lane(steps: dict) -> str:
    """Built loop steps say what they do; unbuilt ones are named 'not built yet'."""
    from html import escape
    name = lambda k: f"{steps[k]['id']} {steps[k]['short']}"
    built = [k for k in LOOP_STEPS if steps[k].get("built")]
    todo = [k for k in LOOP_STEPS if not steps[k].get("built")]
    parts = [f"<b>{escape(name(k))}</b>: {LOOP_TEXT[k]}" for k in built]
    if todo:
        parts.append(f"<b>{escape(' · '.join(name(k) for k in todo))} (not built yet)</b>: "
                     + " and ".join(LOOP_TEXT[k] for k in todo))
    return "<b>↻ Learning loop (after publish)</b> · " + " · ".join(parts) + "."


def how_it_works_html(models: dict, settings: dict | None = None,
                      sources: dict | None = None) -> str:
    """The 'How it works' diagram as plain HTML boxes, readable without zooming. Box titles
    carry the strip's step names; agent boxes name their models from config/models.yaml."""
    from html import escape
    if settings is None:
        settings = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
    if sources is None:
        sources = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    nums = {"target_score": settings.get("target_score", 80),
            "max_rounds": settings.get("max_rounds", 3),
            "hand_saved": HAND_SAVED if (sources or {}).get("hand_saved_pages") else ""}
    steps = {s["key"]: s for s in load_steps()}
    boxes = []
    for i, box in enumerate(FLOW, 1):
        names = " · ".join(f"{steps[k]['id']} {steps[k]['short']}" for k in box["steps"])
        used = [f"{a} {escape(str(models[a]))}" for a in box["agents"] if models.get(a)]
        user = box["who"] == "user"
        boxes.append(
            f"<div class='wb-box{' wb-user' if user else ''}'>"
            f"<span class='wb-who'>{'The user' if user else 'Agents'}</span>"
            + (f"<div class='wb-steps'>{escape(names)}</div>" if names else "")
            + f"<h3>{i} · {escape(box['title'])}</h3><p>{box['text'].format(**nums)}</p>"
            + (f"<div class='wb-models'>{' · '.join(used)}</div>" if used else "") + "</div>")
    return ("<div class='wb-flow'>" + "".join(boxes) + "</div>"
            f"<div class='wb-lane wb-exc-lane'>{EXCEPTION_LANE.format(**nums)}</div>"
            f"<div class='wb-lane wb-loop'>{_loop_lane(steps)}</div>"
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


def track_line(slug: str, experiments_cfg: dict, experiments_dir: Path) -> str:
    """Step 8 chip line: A/B tests planned for this page in config/experiments.yaml and how many
    have a result (data/experiments/<id>/result.json). Today all runs use simulated visitors."""
    import json
    mine = [e["id"] for e in (experiments_cfg or {}).get("experiments") or []
            if e.get("slug") == slug and e.get("id")]
    if not mine:
        return "No A/B test planned"
    ran, simulated = 0, True
    for exp_id in mine:
        p = Path(experiments_dir) / exp_id / "result.json"
        try:
            res = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        ran += 1
        simulated = simulated and res.get("simulated") is True
    if not ran:
        return "No A/B test run yet"
    return f"{ran} of {len(mine)} A/B tests run" + (" (simulated)" if simulated else "")


# ---------- Pages screen at scale (approved 2026-12-02) ----------
PAGE_STATUSES = {"all": "All pages", "waits": "Waits for you", "ready": "Ready to publish (local)",
                 "ok": "Nothing to do", "not_built": "Page not built yet"}
_ORDER = ["waits", "ready", "ok", "not_built"]


def page_status(open_exc: list[dict], page_built: bool) -> str:
    """waits = an exception other than 'ready to publish' is open; ready = only publishing
    waits; not_built = no page yet and nothing open; ok = nothing to do."""
    kinds = {e.get("exception_kind") for e in open_exc}
    if kinds - {"ready_to_publish"}:
        return "waits"
    if kinds:
        return "ready"
    return "ok" if page_built else "not_built"


def filter_pages(rows: list[dict], query: str, status: str) -> list[dict]:
    """Search by name or slug (case-insensitive), filter by status ('all' or unknown = all),
    'waits for you' first, then ready, ok, not built; by name inside a group."""
    q = (query or "").strip().lower()
    out = [r for r in rows if (not q or q in r["page"].lower() or q in r["slug"].lower())
           and (status not in _ORDER or r["status"] == status)]
    return sorted(out, key=lambda r: (_ORDER.index(r["status"]) if r["status"] in _ORDER
                                      else len(_ORDER), r["page"].lower()))


def research_line(slug: str, sources: list[dict]) -> str:
    """Step 2 chip: this programme's own pages plus the shared ones it also uses (IU-wide
    pages, independent official pages for all programmes or for this one)."""
    own = sum(1 for s in sources if s.get("programme") == slug)
    shared = sum(1 for s in sources if not s.get("programme") and (
        s.get("role") == "iu_wide" or (s.get("role") == "independent"
                                       and s.get("for_programme") in (None, slug))))
    return f"{own} own pages + {shared} shared" if shared else f"{own} own pages"
