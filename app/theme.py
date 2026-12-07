"""Workbench v3 look (approved 2026-12-02): the same visual language as our pages.

Colours and fonts come from ONE place: the :root custom properties in templates/page.css
(owned by "IU · Design system"). Change a token there and the pages and the Workbench both
follow. Nothing below the token block hard-codes a colour.
"""
from __future__ import annotations

import re
from html import escape
from pathlib import Path
from urllib.parse import quote

PAGE_CSS = Path(__file__).resolve().parent.parent / "templates" / "page.css"

# Used only when page.css is missing or lacks a token. success/error are not in page.css yet;
# values from docs/design_system.md §1.2 (iu.de's --app-color-green-success / red-error).
FALLBACK = {"text": "#1d1d1f", "muted": "#59595e", "bg": "#ffffff", "gray-50": "#f3f3f5",
            "gray-200": "#d9d9dd", "accent": "#00f9ff", "accent-light": "#d2fafb",
            "font": '"Source Sans Pro", ui-sans-serif, system-ui, sans-serif',
            "success": "#1c9b1a", "success-light": "#edf8ed",
            "error": "#ff4757", "error-light": "#fff0f2"}


def load_tokens(path: Path | None = None) -> dict:
    """Custom properties from the first :root { … } block of page.css, plus fallbacks for
    any token it lacks. '_source' says where they came from."""
    p = Path(path or PAGE_CSS)
    try:
        css = p.read_text(encoding="utf-8")
    except OSError:
        return {**FALLBACK, "_source": f"fallback (no {p.name})"}
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    m = re.search(r":root\s*\{(.*?)\}", css, flags=re.S)
    found = dict(re.findall(r"--([\w-]+)\s*:\s*([^;]+);", m.group(1))) if m else {}
    found = {k: v.strip() for k, v in found.items()}
    return {**FALLBACK, **found, "_source": str(p.name)}


def workbench_css(t: dict) -> str:
    """One <style> for the whole Workbench: a token block, then rules that only use var()."""
    names = ("text", "muted", "bg", "gray-50", "gray-200", "accent", "accent-light", "font",
             "success", "success-light", "error", "error-light")
    root = ";".join(f"--wb-{n}:{t.get(n, FALLBACK[n])}" for n in names)
    return f"<style>:root{{{root}}}/*wb-tokens-end*/{RULES}</style>"  # html-safe: CSS tokens from our own page.css and fixed rules


RULES = """
html,body,.stApp,[data-testid=stAppViewContainer],[data-testid=stHeader]{
  background:var(--wb-bg);color:var(--wb-text);font-family:var(--wb-font)}
.stApp h1,.stApp h2,.stApp h3,.stApp p,.stApp li,.stApp label{font-family:var(--wb-font)}
.stApp h1{font-weight:700}
[data-testid=stSidebar]{background:var(--wb-gray-50)}
.wb-brand{font:700 16px/1 var(--wb-font);margin:4px 0 20px}
.wb-brand span{background:var(--wb-accent);padding:1px 6px;border-radius:4px;margin-right:4px}
.wb-nav a{display:block;padding:10px 12px;margin:2px 0;border-radius:8px;color:var(--wb-text);
  text-decoration:none;font:16px/1.3 var(--wb-font)}
.wb-nav a:hover{background:var(--wb-bg)}
.wb-nav a.wb-nav-on{background:var(--wb-bg);font-weight:700;box-shadow:inset 4px 0 0 var(--wb-text)}
.wb-eyebrow{font:600 12px/1 ui-monospace,monospace;letter-spacing:.1em;text-transform:uppercase;
  color:var(--wb-muted);margin:0 0 8px}
[data-testid=stBaseButton-primary]{background:var(--wb-accent);color:var(--wb-text);
  border:2px solid var(--wb-text);border-radius:9999px;min-height:48px;padding:0 24px}
[data-testid=stBaseButton-primary]:hover{background:var(--wb-accent-light);color:var(--wb-text);
  border-color:var(--wb-text)}
[data-testid=stBaseButton-primary] p,[data-testid=stBaseButton-secondary] p,
[data-testid=stBaseButton-secondaryFormSubmit] p{font-weight:700;text-transform:uppercase;
  letter-spacing:.02em;font-size:14px}
[data-testid=stBaseButton-secondary],[data-testid=stBaseButton-secondaryFormSubmit]{
  background:var(--wb-bg);color:var(--wb-text);border:2px solid var(--wb-text);border-radius:9999px}
.st-key-wb-case{border-radius:12px;padding:20px 24px;border:2px solid var(--wb-accent);background:var(--wb-accent-light);margin-bottom:24px}
[class*=st-key-wb-card],[class*=st-key-wb-exc],[class*=st-key-wb-why]{border-radius:8px;padding:16px;border:1px solid var(--wb-gray-200);background:var(--wb-bg)}
.wb-strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:8px;margin:16px 0 8px}
.wb-chip{display:block;border:2px solid transparent;border-radius:12px;padding:12px;
  background:var(--wb-gray-50);color:var(--wb-text);text-decoration:none;font:14px/1.35 var(--wb-font)}
.wb-chip b{display:block;font-size:14px;font-weight:700}
.wb-chip span{display:block;color:var(--wb-muted)}
.wb-chip.wb-done{background:var(--wb-success-light)}
.wb-chip.wb-exc{background:var(--wb-error-light);border-color:var(--wb-error)}
.wb-chip.wb-nb{color:var(--wb-muted);border:2px dashed var(--wb-gray-200);background:var(--wb-bg)}
.wb-chip.wb-open{border-color:var(--wb-text)}
.st-key-wb-case-nav [data-testid=stCaptionContainer],.st-key-wb-case-nav [data-testid=stCaptionContainer] p{margin:0;padding:0;line-height:1}
.wb-chip:hover{border-color:var(--wb-text)}
.st-key-wb-pipeline,.st-key-wb-loop{overflow:auto;max-height:85vh;border:1px solid var(--wb-gray-200);border-radius:12px;padding:8px}
.st-key-wb-pipeline [data-testid="stGraphVizChart"] svg,.st-key-wb-loop [data-testid="stGraphVizChart"] svg{width:100%!important;height:auto!important;max-width:100%!important}
.wb-pages{border-collapse:collapse;width:100%;font:16px/1.4 var(--wb-font);color:var(--wb-text)}
.wb-pages th,.wb-pages td{padding:8px 10px;border-bottom:1px solid var(--wb-gray-200);text-align:left}
.wb-pages th{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--wb-muted)}
.wb-pages a{font-weight:700;color:var(--wb-text)}
.wb-step{cursor:help;text-decoration:underline dotted;white-space:nowrap}
.wb-notrun{color:var(--wb-muted)}
.wb-checked{color:var(--wb-muted);font-size:14px}
.wb-pattern{border:2px dashed var(--wb-muted);border-radius:14px;padding:12px 16px;margin:0 0 10px;
  font:14px/1.45 var(--wb-font);color:var(--wb-text)}
.wb-feed{list-style:none;padding:0;margin:0;font:14px/1.7 var(--wb-font);color:var(--wb-text)}
.wb-feed span{color:var(--wb-muted);margin-right:8px}
[class*=st-key-wb-ask]{border:1px solid var(--wb-gray-200);border-radius:8px;padding:16px;
  background:var(--wb-bg)}
.wb-pchips{display:flex;gap:8px;flex-wrap:wrap;margin:4px 0 12px}
.wb-pchip{border:2px solid var(--wb-gray-200);border-radius:9999px;padding:4px 12px;
  font:14px/1.4 var(--wb-font);color:var(--wb-text);text-decoration:none}
.wb-pchip:hover,.wb-pchip-on{border-color:var(--wb-text)}.wb-pchip-on{font-weight:700}
.wb-small{margin:0;font:14px/1.4 var(--wb-font);color:var(--wb-text)}
[class*=st-key-wb-exc-ov]{padding:10px 14px}
.wb-tree{display:flex;flex-direction:column;gap:2px;font:14px/1.35 var(--wb-font)}
.wb-tprog,.wb-tnode{display:block;padding:4px 8px;border-radius:6px;color:var(--wb-text);
  text-decoration:none;overflow-wrap:anywhere}
.wb-tprog span,.wb-tnode span{display:block}
.wb-tprog{font-weight:700;margin-top:6px}
.wb-tnode-on{background:var(--wb-gray-50);font-weight:700;box-shadow:inset 4px 0 0 var(--wb-text)}
.wb-tprog:hover,.wb-tnode:hover{background:var(--wb-gray-50)}
.wb-tprog span:last-child,.wb-tnode span:last-child{font-size:12px;font-weight:400;white-space:nowrap}
.wb-tadd{display:block;padding:3px 8px;font-size:14px;color:var(--wb-muted);text-decoration:none}
.wb-check{margin:0;font:14px/1.45 var(--wb-font);color:var(--wb-text)}
.wb-check dt{font-weight:700;margin-top:6px}.wb-check dd{margin:0}
.wb-row-why{font:14px/1.45 var(--wb-font);color:var(--wb-muted)}
/* design-system audit 2026-12-02 (docs/design_system.md 1.4-1.6) */
.stApp h1{font-size:30px;line-height:1.2;text-transform:uppercase;letter-spacing:-0.6px}
.stApp h2{font-size:24px;line-height:1.25;font-weight:700}
.stApp h3{font-size:16px;line-height:1.3;font-weight:700}
[data-testid=stBaseButton-primary] p,[data-testid=stBaseButton-secondary] p,
[data-testid=stBaseButton-secondaryFormSubmit] p,[data-testid=stBaseLinkButton-secondary] p{
  white-space:normal;overflow:visible;text-overflow:clip;line-height:1.2}
[data-testid=stBaseButton-secondary],[data-testid=stBaseButton-secondaryFormSubmit],
[data-testid=stBaseLinkButton-secondary]{min-height:40px;padding:4px 16px;height:auto}
[data-testid=stBaseLinkButton-secondary]{background:var(--wb-bg);color:var(--wb-text);
  border:2px solid var(--wb-text);border-radius:9999px;text-decoration:none}
[data-testid=stBaseLinkButton-secondary] p{font-weight:700;text-transform:uppercase;font-size:14px}
[data-testid=stBaseButton-secondary]:disabled{border-style:dashed;color:var(--wb-muted)}
a:focus-visible,button:focus-visible,[role=tab]:focus-visible,summary:focus-visible,
input:focus-visible,textarea:focus-visible{outline:2px solid var(--wb-text);outline-offset:2px}
.wb-group-sum{font:14px/1.4 var(--wb-font);color:var(--wb-muted)}
.wb-checksum{display:flex;gap:16px;flex-wrap:wrap;font:16px/1.4 var(--wb-font);margin:4px 0 12px}
.wb-checksum b{font-weight:700}
.wb-faq-plan,.wb-faq-plan li,.wb-faq-plan summary{white-space:normal;overflow-wrap:anywhere;max-width:100%}
.wb-checks-all{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px 24px;margin:4px 0 16px}
.wb-checks-all h4{font:700 14px/1.4 var(--wb-font);margin:0 0 4px}
.wb-checks-all ul{list-style:none;margin:0;padding:0}
.wb-checks-all li{font:14px/1.5 var(--wb-font);margin:2px 0}
/* Phase B (docs/workbench_design_system.md R5): status as a word, 4 kinds, IU tokens only */
.wb-check-line{font:16px/1.5 var(--wb-font);color:var(--wb-text);margin:8px 0 4px}
.wb-reason{color:var(--wb-text);margin-left:8px}
.wb-more{margin:4px 0 16px;font:14px/1.45 var(--wb-font);color:var(--wb-muted)}
.wb-more summary{cursor:pointer;text-decoration:underline;color:var(--wb-text)}
.wb-tag{display:inline-block;padding:2px 8px;border-radius:4px;font:700 12px/1.4 var(--wb-font);
  text-transform:uppercase;letter-spacing:.04em;white-space:nowrap;border:1px solid transparent}
.wb-tag-needs{color:var(--wb-error);background:var(--wb-error-light)}
.wb-tag-done{color:var(--wb-success);background:var(--wb-success-light)}
.wb-tag-progress{color:var(--wb-text);background:var(--wb-accent-light)}
.wb-tag-neutral{color:var(--wb-muted);background:var(--wb-gray-50);border-color:var(--wb-gray-200)}
/* personalisation journey map (task E1, mockup approved 2026-12-06) */
.wb-jmap{border-collapse:separate;border-spacing:6px;width:100%;font:14px/1.4 var(--wb-font);color:var(--wb-text)}
.wb-jmap th{font:700 14px/1.4 var(--wb-font);text-align:left;padding:4px 6px}
.wb-jmap th.wb-jstage{background:var(--wb-accent-light);border-radius:6px;text-align:center}
.wb-jmap th small{display:block;font-weight:400;color:var(--wb-muted)}
.wb-jentry{font-size:12px;width:230px;vertical-align:top;padding:6px;background:var(--wb-gray-50);border-radius:6px}
.wb-jmap code,.wb-jbox code{background:var(--wb-gray-50);padding:1px 4px;border-radius:3px}
a.wb-jcell{display:block;padding:8px;border:1px solid var(--wb-gray-200);border-radius:6px;
  text-decoration:none;color:var(--wb-text);font-size:12px;min-height:44px}
a.wb-jcell:hover{border-color:var(--wb-text)}
a.wb-jcell.wb-jon,a.wb-jarm.wb-jon{border:2px solid var(--wb-text);background:var(--wb-accent-light)}
a.wb-jcell.wb-jtried{outline:2px dashed var(--wb-text);outline-offset:2px}
.st-key-wb-pzgrid button,.st-key-wb-pzarms button{font-size:12px;min-height:44px;text-align:left;border:1px solid var(--wb-gray-200);border-radius:6px}
[class*="st-key-pzcsel-"] button,[class*="st-key-pzasel-"] button{border:2px solid var(--wb-text);background:var(--wb-accent-light);color:var(--wb-text)}
.wb-jstage{background:var(--wb-accent-light);border-radius:6px;text-align:center;font:700 14px/1.4 var(--wb-font)}
.wb-jstage small{display:block;font-weight:400;color:var(--wb-muted)}
.wb-jskip{font-size:12px;color:var(--wb-muted);border:1px dashed var(--wb-gray-200);border-radius:6px;padding:8px}
.wb-jok{color:var(--wb-success);font-weight:700}.wb-jbad{color:var(--wb-error);font-weight:700}
.wb-jnr{color:var(--wb-muted)}
td.wb-jskip{font-size:12px;color:var(--wb-muted);border:1px dashed var(--wb-gray-200);border-radius:6px;padding:8px}
.wb-jbox{border:1px solid var(--wb-gray-200);border-radius:8px;padding:12px 14px;font:14px/1.45 var(--wb-font)}
.wb-jbox ul{margin:4px 0;padding-left:18px}
.wb-jarms a.wb-jarm{display:inline-block;margin:2px 4px 2px 0;padding:3px 8px;border:1px solid var(--wb-gray-200);
  border-radius:12px;font-size:12px;text-decoration:none;color:var(--wb-text)}
"""


def resolve_nav(qp: dict, screens, steps) -> dict:
    """Where a full page load should land, from the URL alone (links start a new session).
    ?screen= picks the screen; a bare ?page= (page link, progress chip) means the workspace;
    ?step= opens that step, no step = closed. No screen (or junk) opens How it works."""
    screen = qp.get("screen") if qp.get("screen") in screens else (
        "workspace" if qp.get("page") and "workspace" in screens else
        "how" if "how" in screens else "pages")
    step = qp.get("step") if qp.get("step") in steps else None
    return {"screen": screen, "page": qp.get("page") or None, "open_step": step,
            "pid": qp.get("pid") or None, "key": None if qp.get("pid") else (qp.get("key") or None),
            "ask": qp.get("ask") if qp.get("ask") in ("new", "improve") else None,
            "programme": qp.get("programme") or None, "parent": qp.get("parent") or None,
            # personalisation journey map: only the shape is checked here; the page decides
            # whether the view / arm is real (app.variants_view.pick_view)
            "view": qp.get("view") if re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", str(qp.get("view"))) else None,
            # E1b: mark / unmark an interest live (applied once, then dropped from the URL)
            "live": qp.get("pz_live") if re.fullmatch(r"[a-z0-9_]+", str(qp.get("pz_live"))) else None,
            "unlive": qp.get("pz_unlive") if re.fullmatch(r"[a-z0-9_]+", str(qp.get("pz_unlive"))) else None,
            "arm": qp.get("arm") if re.fullmatch(r"[a-z0-9_]+=[A-Za-z0-9_-]+", str(qp.get("arm"))) else None}


def nav_html(screens: dict[str, str], current: str, slug: str | None,
             open_step: str | None = None) -> str:
    """Sidebar: brand plus plain links (Stefan's rule: links, not radios, for navigation).
    Each link keeps the chosen page (and the workspace link the open step); the open screen
    is marked once."""
    page = f"&amp;page={quote(slug, safe='')}" if slug else ""

    def href(key):
        step = f"&amp;step={quote(open_step, safe='')}" if key == "workspace" and open_step else ""
        return f"?screen={quote(key)}{page}{step}"

    links = "".join(
        f"<a href='{href(key)}' target='_self'"  # html-safe: href() quotes its parts
        f"{' class=' + chr(39) + 'wb-nav-on' + chr(39) if key == current else ''}>"
        f"{escape(label)}</a>" for key, label in screens.items())
    return f"<div class='wb-brand'><span>IU</span>Workbench</div><nav class='wb-nav'>{links}</nav>"  # html-safe: links are built above; labels escaped


def render_with_nav(draw_nav, screen) -> None:
    """Sidebar links first, so a screen that blocks, stops or crashes never hides them (bug
    2026-12-02); drawn again after the screen with its final state (e.g. a page just picked)."""
    draw_nav()
    try:
        screen()
    finally:
        draw_nav()
