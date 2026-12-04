"""Overview-page basics, read by rule (the user approved design and plan 2026-12-04).

From the STRUCTURE of a programme's own iu.de pages (headings, the text under them, links,
image alt texts) and config/basics_rules.yaml, for any programme:
  career_roles      {role, description}   one per role card under a career heading
  locations         [place, ...]          + virtual_campus: bool (the list after a colon)
  contact_channels  [{kind, label}, ...]  call-back, phone, WhatsApp, e-mail, Studienberatung
  brochure_contents [item, ...]           the list under the brochure box heading
  trial_month       "…1 Monat…"           a line on a study-model page (a plain string fact)
  rating            {score, scale, label} an overall score; never one testimonial's stars
  award             {name, year}          an image alt with an award word; exception path
Every proposal carries its quote: the page text it was read from (parts joined by " | "; an
award: the image alt). The gates in pipeline/facts.py check them like every other fact.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from bs4 import BeautifulSoup, Comment, NavigableString, Tag

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "config" / "basics_rules.yaml"
EXCEPTION = "proof_badge_from_iu"
HEADINGS = ("h1", "h2", "h3", "h4")
_PAGE_ROLES = ("hub", "model", "variant")


@lru_cache(maxsize=1)
def load_basics_rules() -> dict:
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


def _rx(words: list[str]) -> re.Pattern:
    return re.compile("|".join(f"(?:{w})" for w in words), re.IGNORECASE)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _soup(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    return soup


def _inside(el, tag: Tag) -> bool:
    """el is a descendant of tag (by identity: bs4 == compares content)."""
    return any(p is tag for p in el.parents)


def _strings_after(start: Tag, stop: tuple, within: Tag | None, icons: set) -> list[str]:
    """Visible strings after `start` (not inside it), up to the next tag in `stop`, and inside
    `within` if given. Icon names are dropped."""
    out = []
    for el in start.next_elements:
        if within is not None and el is not within and not _inside(el, within):
            break
        if isinstance(el, Tag):
            if el.name in stop and not _inside(el, start):
                break
            continue
        if isinstance(el, Comment) or not isinstance(el, NavigableString) or _inside(el, start):
            continue
        t = _clean(str(el))
        if t and t.lower() not in icons:
            out.append(t)
    return out


def _words_of(el: Tag, icons: set) -> str:
    return " ".join(t for t in (_clean(x) for x in el.strings if not isinstance(x, Comment))
                    if t and t.lower() not in icons)


def _card(h: Tag, icons: set = frozenset()) -> Tag | None:
    """The smallest element around a heading that holds more than the heading itself (icon
    names such as an accordion's "add"/"subtract" do not count)."""
    own = _words_of(h, icons)
    for anc in h.parents:
        if _words_of(anc, icons) != own:
            return anc
    return None


def _model(meta: dict) -> str | None:
    from pipeline.facts import canonical_model
    return canonical_model(meta.get("model")) or None


def _raw(field, value, quote, d: Path, model=None, **extra) -> dict:
    return {"field": field, "value": value, "quote": quote, "source_id": d.name, "model": model,
            "proposed_by": "rule:basics", **extra}


# ---------------- one reader per field ----------------

def career_roles(soup, d, meta, r, icons) -> list[dict]:
    heads, out = _rx(r["career_headings"]), []
    for h2 in soup.find_all("h2"):
        if not heads.search(h2.get_text(" ")):
            continue
        for el in h2.find_all_next(["h2", "h3"]):
            if el.name == "h2":
                break
            role = _clean(el.get_text(" "))
            # inside the role's own card: the last card never runs into the footer
            desc = " ".join(_strings_after(el, ("h2", "h3"), _card(el, icons), icons))
            if role and len(desc) >= r["role_min_description_chars"]:
                out.append(_raw("career_roles", {"role": role, "description": desc},
                                f"{role} | {desc}", d))
    return out


def locations(soup, d, meta, r, icons) -> list[dict]:
    from pipeline.facts import _models_named
    heads, virtual = _rx(r["location_headings"]), _rx(r["virtual_campus_words"])
    place = re.compile(r["place_name"])
    out = []
    for h in soup.find_all(["h2", "h3"]):
        if not heads.search(h.get_text(" ")):
            continue
        # one line per page element: a list item never runs into the next element's text
        block = "\n".join(_strings_after(h, ("h2", "h3"), None, icons))
        for m in re.finditer(r":", block):
            places = []
            for item in re.split(r",\s*|\s+(?:oder|und)\s+|\n", block[m.end():].lstrip()):
                item = item.strip().rstrip(".")
                if not place.match(item):
                    break
                places.append(item)
            if len(places) < r["min_places"]:
                continue
            end = m.end()
            for p in places:                      # where the last place ends in the block
                end = block.find(p, end) + len(p)
            starts = [e.end() for e in re.finditer(r"[.!?]\s", block[:m.start()])]
            start = starts[-1] if starts else 0
            stop = re.search(r"[.!?](\s|$)", block[end:])
            quote = _clean(block[start:end + stop.start() + 1 if stop else len(block)])
            named = _models_named(block[start:m.start()])
            model = max(named, key=len) if named else _model(meta)
            out.append(_raw("locations", places, quote, d, model,
                            virtual_campus=bool(virtual.search(quote))))   # only what it quotes
    return out


def channel_fits(kind: str, label: str, r: dict | None = None) -> bool:
    """The label shows what the channel is: its kind's words, or for e-mail an address and for
    phone a number. Used by the extractor and by the fact gate."""
    spec = ((r or load_basics_rules())["contact_kinds"]).get(kind) or {}
    if spec.get("text") and re.search(spec["text"], label, re.I):
        return True
    return (kind == "email" and "@" in label) or \
        (kind == "phone" and len(re.sub(r"\D", "", label)) >= 6)


def contact_channels(soup, d, meta, r, icons) -> list[dict]:
    kinds = {k: (re.compile(v["href"], re.I) if v.get("href") else None,
                 re.compile(v["text"], re.I) if v.get("text") else None)
             for k, v in r["contact_kinds"].items()}
    seen, value = set(), []
    for el in soup.find_all(["a", "button"]):
        label = " ".join(t for t in (_clean(s) for s in el.stripped_strings)
                         if t.lower() not in icons)
        href = el.get("href") or ""
        for kind, (h_rx, t_rx) in kinds.items():
            if kind in seen or not label:
                continue
            if ((h_rx and h_rx.search(href)) or (t_rx and t_rx.search(label))) \
                    and channel_fits(kind, label, r):
                seen.add(kind)
                value.append({"kind": kind, "label": label})
                break
    if len(value) < 2:
        return []
    return [_raw("contact_channels", value, " | ".join(c["label"] for c in value), d)]


def brochure_contents(soup, d, meta, r, icons) -> list[dict]:
    heads, out = _rx(r["brochure_headings"]), []
    for h in soup.find_all(HEADINGS):
        if not heads.search(h.get_text(" ")):
            continue
        items = _strings_after(h, HEADINGS, _card(h, icons), icons)
        if items and not out:
            out.append(_raw("brochure_contents", items, " | ".join(items), d))
    return out


def trial_month(text: str, d, meta, r) -> list[dict]:
    if meta.get("role") not in ("model", "variant"):
        return []
    rx = re.compile(r["trial_month_line"], re.IGNORECASE)
    lines = [_clean(x) for x in text.splitlines()]
    return [_raw("trial_month", ln, ln, d, _model(meta))
            for ln in dict.fromkeys(lines) if ln and len(ln) <= 160 and rx.search(ln)][:1]


def _testimonial(el, r) -> bool:
    """Inside one person's review: a quote tag, or a card (article) with a testimonial marker."""
    tags = set(r.get("testimonial_tags") or [])
    marks = [m.lower() for m in r.get("testimonial_markers") or []]
    for p in el.parents:
        if p.name in tags:
            return True
        if p.get("role") == "article" or p.get("data-element-type") == "card":
            return any(k in p.get_text(" ").lower() for k in marks)
    return False


def rating(soup, d, meta, r, icons) -> list[dict]:
    rx, need = re.compile(r["rating_pattern"], re.I), _rx(r["rating_needs_words"])
    out, seen = [], set()
    for s in soup.find_all(string=rx):
        if isinstance(s, Comment) or _testimonial(s, r):
            continue                       # one person's review is not the programme's score
        m = rx.search(_clean(str(s)))
        if not m or not need.search(m.group(0)):
            continue
        label = _clean(m.group(0))
        if label in seen:
            continue
        seen.add(label)
        out.append(_raw("rating", {"score": m.group("score"), "scale": m.group("scale"),
                                   "label": label}, label, d, exception=EXCEPTION))
    return out


def awards(soup, d, meta, r, icons) -> list[dict]:
    yes, no, out, seen = _rx(r["award_words"]), _rx(r["not_award_words"]), [], set()
    for img in soup.find_all("img"):
        alt = _clean(img.get("alt"))
        if not alt or alt in seen or not yes.search(alt) or no.search(alt):
            continue
        seen.add(alt)
        year = re.search(r"\b(19|20)\d{2}\b", alt)
        out.append(_raw("award", {"name": alt, "year": year.group(0) if year else None}, alt, d,
                        exception=EXCEPTION))
    return out


# ---------------- all pages of one programme ----------------

def _pages(programme: str, sources_dir: Path, source_ids=None):
    base = Path(sources_dir)
    for d in sorted(base.iterdir()) if base.exists() else []:
        mp = d / "meta.json"
        if source_ids is not None and d.name not in source_ids:
            continue
        if not mp.exists() or not (d / "snapshot.html").exists():
            continue
        meta = json.loads(mp.read_text(encoding="utf-8"))
        if meta.get("programme") != programme or meta.get("role") not in _PAGE_ROLES:
            continue
        if urlsplit(meta.get("url") or "").netloc.lower() != "www.iu.de":
            continue                       # IU's own offer: only IU's own pages
        yield d, meta


def basics_raws(programme: str, sources_dir: Path, cfg: dict | None = None,
                source_ids=None) -> list[dict]:
    """Proposals for the basics fields from the programme's saved iu.de pages (only the
    snapshots in source_ids, if given: the sources selected for this run)."""
    r = cfg or load_basics_rules()
    icons = {w.lower() for w in r.get("icon_words") or []}
    out: list[dict] = []
    for d, meta in _pages(programme, sources_dir, source_ids):
        soup = _soup((d / "snapshot.html").read_text(encoding="utf-8"))
        text = (d / "text.txt").read_text(encoding="utf-8") if (d / "text.txt").exists() else ""
        for reader in (career_roles, locations, contact_channels, brochure_contents, rating,
                       awards):
            out += reader(soup, d, meta, r, icons)
        out += trial_month(text.split("=== FAQ")[0], d, meta, r)
    return out
