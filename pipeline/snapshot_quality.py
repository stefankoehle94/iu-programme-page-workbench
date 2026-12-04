"""E5 snapshot quality (the user approved "All core evals" 2026-12-04): a saved page counts
only when it is a real content page. Checks and words: config/snapshot_quality.yaml.
fetch_all(..., quality=load_quality()) refetches a bad page once with the browser and, still
bad, does not save it (the earlier snapshot stays) and logs why."""
from __future__ import annotations

import re
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
QUALITY_PATH = ROOT / "config" / "snapshot_quality.yaml"


def load_quality(path: Path | None = None) -> dict:
    return yaml.safe_load(Path(path or QUALITY_PATH).read_text(encoding="utf-8"))


def quality_problems(html: str, q: dict) -> list[dict]:
    """[{check, why}] for every configured check the page fails; [] = the page counts."""
    on = [c["id"] for c in q.get("checks") or []]
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    out = []
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    h1 = soup.find("h1")
    heads = [title, h1.get_text(" ", strip=True) if h1 else ""]
    if "error_page" in on:
        for head in heads:
            if m := re.search(q["error_markers"], head, re.IGNORECASE):
                out.append({"check": "error_page", "why": f"title/heading says {head!r}"})
                break
    consent = re.compile(q["consent_selector"], re.IGNORECASE)
    total = len((soup.body or soup).get_text(" ", strip=True)) or 1

    def is_layer(el) -> bool:
        if el.name in ("html", "body", "main", "article"):
            return False
        words = [el.get("id") or "", *(el.get("class") or [])]
        if not any(consent.search(w) for w in words if w):
            return False
        return len(el.get_text(" ", strip=True)) < 0.5 * total or total < 2 * int(
            q.get("min_text_chars", 0))
    layers = [el for el in soup.find_all(True) if is_layer(el)]
    layer_text = " ".join(el.get_text(" ", strip=True) for el in layers)
    for el in layers:
        if not el.decomposed:
            el.decompose()
    body = soup.body or soup
    text = re.sub(r"\s+", " ", body.get_text(" ", strip=True))
    short = len(text) < int(q.get("min_text_chars", 0))
    if "cookie_wall" in on and short and re.search(q["consent_words"], layer_text, re.IGNORECASE):
        out.append({"check": "cookie_wall",
                    "why": f"only {len(text)} characters outside the consent layer"})
    elif "too_short" in on and short:
        out.append({"check": "too_short", "why": f"{len(text)} characters of text "
                                                 f"(at least {q['min_text_chars']})"})
    if "no_main_content" in on and not any(soup.find(t) for t in q.get("main_content") or []):
        out.append({"check": "no_main_content",
                    "why": "no " + ", ".join(f"<{t}>" for t in q.get("main_content") or [])})
    return out


def describe(problems: list[dict]) -> str:
    return "; ".join(f"{p['check']} ({p['why']})" for p in problems)
