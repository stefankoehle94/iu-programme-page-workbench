"""Checks shown on the page: marks on each hit, a check bar, hard paragraphs underlined."""
from __future__ import annotations

import re
from bs4 import BeautifulSoup, Comment, NavigableString

from app.data import NO_MARK_PARENTS, preview_html
from pipeline.checks.text import explain, paragraph_readability, status

STYLE = """
#wb-checkbar{position:sticky;top:0;z-index:99999;background:#111;color:#eee;
 font:13px/1.4 system-ui,sans-serif;padding:6px 10px;display:flex;flex-wrap:wrap;gap:6px}
#wb-checkbar span{padding:2px 8px;border-radius:10px;cursor:pointer;background:#333}
#wb-checkbar .ok{background:#1f5f2e}#wb-checkbar .bad{background:#8b1e1e}
#wb-checkbar .warn{background:#7a5a00}
#wb-checkbar .nr{background:#555;color:#ddd;font-style:italic}
mark.wb-fail{background:#ff6b6b;color:#000;outline:2px solid #b00000}
mark.wb-warn{background:#ffd43b;color:#000}
p.wb-hard{text-decoration:underline wavy #d9480f}
"""
SCRIPT = """
document.querySelectorAll('#wb-checkbar span[data-check]').forEach(function(s){
  s.addEventListener('click', function(){
    var m = document.querySelector('mark[data-check="' + s.dataset.check + '"]');
    if (m) { m.scrollIntoView({block: 'center'}); }
  });
});
"""


def _status(r) -> tuple[str, str]:
    if status(r) == "not_run":
        return "not run", "nr"
    if not r.passed:
        label = f"FAIL ({r.score})" if r.score is not None else "FAIL"
        return label, "bad"
    label = f"pass ({r.score})" if r.score is not None else "pass"
    return label, "warn" if r.warnings else "ok"


def _hover(r, rules: dict) -> str:
    """Plain words for the check bar: what, how, threshold, this page's numbers, missing."""
    try:
        e = explain(r, rules)
    except KeyError:
        return "; ".join(r.issues + r.warnings)
    parts = [f"{e['label']}: {e['what']}", f"How: {e['how']}", f"Threshold: {e['threshold']}",
             f"This page: {e['numbers']}"]
    if e["missing"]:
        parts.append(f"Not run, missing: {e['missing']}")
    elif r.issues:
        parts.append("Problems: " + "; ".join(r.issues[:5]))
    return "\n".join(parts)


def _label(r, rules: dict) -> str:
    try:
        return explain(r, rules)["label"]
    except KeyError:
        return r.name


def _note_for(r, hit: str) -> str:
    notes = [n for n in r.issues + r.warnings if hit.lower() in n.lower()]
    return f"{r.name}: " + (notes[0] if notes else (r.issues + r.warnings + [""])[0])


def annotate(html: str, url: str, results, rules: dict) -> str:
    """Cleaned page with every check shown on it."""
    soup = BeautifulSoup(preview_html(html, url, []), "html.parser")
    body = soup.body or soup

    # 1. marks on hits (text nodes only)
    targets = {}
    for r in results:
        if not r.hits or (r.passed and not r.warnings):
            continue
        cls = "wb-fail" if not r.passed else "wb-warn"
        for h in r.hits:
            targets.setdefault(h, (cls, r.name, _note_for(r, h)))
    if targets:
        pattern = re.compile("|".join(map(re.escape, sorted(targets, key=len, reverse=True))))
        for node in list(body.find_all(string=True)):
            if isinstance(node, Comment) or not isinstance(node, NavigableString):
                continue
            if any(p.name in NO_MARK_PARENTS for p in node.parents):
                continue
            text = str(node)
            if not pattern.search(text):
                continue
            pieces, last = [], 0
            for m in pattern.finditer(text):
                cls, name, note = targets[m.group(0)]
                pieces.append(NavigableString(text[last:m.start()]))
                mark = soup.new_tag("mark", attrs={"class": cls, "data-check": name,
                                                   "title": note})
                mark.string = m.group(0)
                pieces.append(mark)
                last = m.end()
            pieces.append(NavigableString(text[last:]))
            for piece in reversed(pieces):
                node.insert_after(piece)
            node.extract()

    # 2. hard paragraphs
    target = rules["readability"]["target_min"]
    for p in body.find_all("p"):
        rows = paragraph_readability(str(p), rules)
        if rows and rows[0]["score"] is not None and rows[0]["score"] < target:
            p["class"] = (p.get("class") or []) + ["wb-hard"]
            p["title"] = f"readability {rows[0]['score']} (target {target})"

    # 3. check bar, style and our own script
    bar = soup.new_tag("div", id="wb-checkbar")
    for r in results:
        label, css = _status(r)
        span = soup.new_tag("span", attrs={"class": css, "data-check": r.name,
                                           "title": _hover(r, rules)})
        span.string = f"{_label(r, rules)}: {label}"
        bar.append(span)
    body.insert(0, bar)
    style = soup.new_tag("style")
    style.string = STYLE
    (soup.head or body).append(style)
    script = soup.new_tag("script", id="wb-script")
    script.string = SCRIPT
    body.append(script)
    return str(soup)
