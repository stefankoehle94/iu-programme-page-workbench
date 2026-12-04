"""Glossary of standard terms (Control 2026-12-04): the tone judge kept asking to explain terms
no fact explains (ECTS, Medianentgelt, Qualifikationsrahmen), and an explanation the reviser
made up was rejected as unsupported.

config/terms.yaml lists each term with a short plain definition and the verbatim quote that
backs it, from a page on a host config/sources.yaml already approves (tier 1 or 2). Hosts are
never added here: a term whose source isn't approved, or that has no source, is a gap.

- usable_terms: entries the build may use; the rest are gaps with the reason.
- term_facts: each usable term as a citable fact ("term:<id>", status "glossary"), so a sentence
  that explains it cites it and passes the same fact gates as any sentence.
- rewrite_explain_fixes: a judge fix that asks to explain a term becomes "use the glossary
  definition" when there is one, else "use a plainer word or drop it" (never "explain it").
- verify_terms / `python -m pipeline.build.terms verify`: is each quote still in its source?
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[2]
TERMS_PATH = ROOT / "config" / "terms.yaml"
STATUS = "glossary"
PREFIX = "term:"
EXPLAIN = re.compile(r"\berklär|\berläuter|\bsag\w*\b[^.]{0,30}\bwas\b[^.]{0,60}"
                     r"\b(ist|sind|bedeute\w*|festleg\w*|heißt|meint)\b", re.I)


def load_terms(path: Path | None = None) -> list[dict]:
    data = yaml.safe_load(Path(path or TERMS_PATH).read_text(encoding="utf-8")) or {}
    return list(data.get("terms") or [])


def load_researched(root: Path | None = None) -> list[dict]:
    """Entries term research added during builds (data/glossary/researched.yaml)."""
    p = Path(root or ROOT) / "data" / "glossary" / "researched.yaml"
    return load_terms(p) if p.exists() else []


def load_all(root: Path | None = None) -> list[dict]:
    """config/terms.yaml (hand-checked) plus the researched entries; a researched entry never
    replaces a hand-checked one with the same id."""
    p = Path(root or ROOT) / "config" / "terms.yaml"
    own = load_terms(p) if p.exists() else []
    ids = {e.get("id") for e in own}
    return own + [e for e in load_researched(root) if e.get("id") not in ids]


def explain_requests(tone: list[dict], usable: list[dict]) -> list[str]:
    """Evidence of plain-words / jargon fixes that ask to explain a term with no glossary
    entry: what term research looks for (2026-12-04)."""
    out = []
    for f in tone or []:
        if f.get("rule") not in ("plain_words", "jargon") or not EXPLAIN.search(str(f.get("fix") or "")):
            continue
        ev = str(f.get("evidence") or "").strip("„“\"' ")
        if ev and find_term(ev, usable) is None and ev not in out:
            out.append(ev)
    return out


def usable_terms(entries: list[dict], sources_cfg: dict) -> tuple[list[dict], list[dict]]:
    from pipeline.fetch import tier_for
    usable, gaps = [], []
    for e in entries or []:
        url, quote, definition = e.get("url"), e.get("quote"), e.get("definition")
        if not url or not quote or not definition:
            gaps.append({"id": e.get("id"), "term": e.get("term"),
                         "why": "no approved source defines it" + (f": {e['needs']}" if e.get("needs") else "")})
            continue
        tier = tier_for(url, sources_cfg)
        if tier not in (1, 2):
            gaps.append({"id": e.get("id"), "term": e.get("term"),
                         "why": f"{urlsplit(url).hostname} is not an approved host "
                                "(config/sources.yaml); hosts are added only by the user"})
            continue
        usable.append(dict(e))
    return usable, gaps


def fact_id(term: dict) -> str:
    return PREFIX + term["id"]


def term_facts(usable: list[dict]) -> tuple[dict, dict]:
    """(facts_by_id additions, source_urls additions) for the usable terms."""
    facts, urls = {}, {}
    for t in usable:
        fid = fact_id(t)
        facts[fid] = {"id": fid, "field": "term", "value": t["definition"], "quote": t["quote"],
                      # an outside-world definition (KMK, Bundesagentur) is framed like any
                      # external fact: "laut <publisher>" (config external_framing: term)
                      "status": STATUS, "authority": t.get("authority") or "term",
                      "source_id": fid,
                      "source": {"publisher": t.get("publisher")}}
        urls[fid] = t["url"]
    return facts, urls


def for_agents(usable: list[dict]) -> list[dict]:
    return [{"id": fact_id(t), "term": t["term"], "aliases": list(t.get("aliases") or []),
             "definition": t["definition"]} for t in usable]


def find_term(text: str, usable: list[dict]) -> dict | None:
    low = str(text or "").lower()
    for t in usable:
        for name in [t["term"], *(t.get("aliases") or [])]:
            if re.search(rf"(?<!\w){re.escape(name.lower())}(?!\w)", low):
                return t
    return None


def rewrite_explain_fixes(tone: list[dict], usable: list[dict]) -> tuple[list[dict], list[dict]]:
    """Judge fixes that ask for an explanation: glossary definition, else a plainer word."""
    out, log = [], []
    for f in tone or []:
        fix = str(f.get("fix") or "")
        # only a plain-words / jargon fix asks for an explanation of a term; a style fix that
        # mentions "erklären" keeps its own rewrite (code review 2026-12-04)
        if f.get("rule") not in ("plain_words", "jargon") or not EXPLAIN.search(fix):
            out.append(f)
            continue
        ev = str(f.get("evidence") or "").strip("„“\"' ")
        t = find_term(ev, usable)
        if t is not None:
            new = (f"Erklär „{ev}“ einmal mit der Glossar-Definition ({fact_id(t)} zitieren): "
                   f"„{t['definition']}“")
        else:
            new = (f"Ersetze „{ev}“ durch ein einfacheres Wort oder lass es weg (das Glossar "
                   "hat dafür keine belegte Definition).")
        out.append({**f, "fix": new})
        log.append({"id": f.get("id"), "evidence": ev, "was": fix, "now": new,
                    "term": fact_id(t) if t else None})
    return out, log


def _squash(text: str) -> str:
    return " ".join(str(text or "").replace("­", "").split())


def verify_terms(entries: list[dict], fetch_text) -> list[dict]:
    """fetch_text(url) -> the source's visible text. Each entry: ok when its quote is in it."""
    res = []
    for e in entries:
        if not e.get("url") or not e.get("quote"):
            res.append({"id": e.get("id"), "ok": False, "why": "no source"})
            continue
        try:
            text = fetch_text(e["url"])
        except Exception as ex:                      # report, never guess
            res.append({"id": e["id"], "ok": False, "why": f"could not read the source: {ex}"})
            continue
        ok = _squash(e["quote"]) in _squash(text)
        res.append({"id": e["id"], "ok": ok,
                    "why": "quote found" if ok else "quote not in the source text"})
    return res


def _fetch_text(url: str) -> str:
    """A saved snapshot for this URL (data/sources/*/meta.json) first, else a live fetch that
    respects robots.txt. Reads only; writes nothing."""
    import json
    import requests
    from pipeline.fetch import extract_text, pdf_to_html, robots_allows
    for meta in [*(ROOT / "data" / "sources").glob("*/meta.json"),
                 *(ROOT / "data" / "glossary" / "sources").glob("*/meta.json")]:
        if json.loads(meta.read_text(encoding="utf-8")).get("url") == url:
            t = meta.parent / "text.txt"
            if t.exists():
                return t.read_text(encoding="utf-8")
    p = urlsplit(url)
    robots = requests.get(f"{p.scheme}://{p.netloc}/robots.txt", timeout=20)
    if robots.status_code == 200 and not robots_allows(robots.text, url):
        raise RuntimeError("robots.txt disallows")
    r = requests.get(url, timeout=30, headers={"User-Agent": "IU-programme-page-pipeline"})
    r.raise_for_status()
    html = pdf_to_html(r.content) if url.lower().endswith(".pdf") else r.text
    return extract_text(html)


def main(argv: list[str]) -> int:
    if argv[:1] != ["verify"]:
        print("usage: python -m pipeline.build.terms verify")
        return 2
    sources = yaml.safe_load((ROOT / "config/sources.yaml").read_text(encoding="utf-8"))
    usable, gaps = usable_terms(load_all(), sources)
    bad = 0
    for r in verify_terms(usable, _fetch_text):
        bad += not r["ok"]
        print(f"{'ok ' if r['ok'] else 'BAD'} {r['id']}: {r['why']}")
    for g in gaps:
        print(f"gap {g['id']}: {g['why']}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
