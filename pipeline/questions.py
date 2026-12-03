"""FAQ question research (the user, via Control 2026-12-03: "Yes, start it").

The user's words: "research the existing ones and scrape forums to understand what are questions
ppl have also about lifestyle ... this should also be something that's continuously updating".

Questions come from saved snapshots (cache-first, no new fetch here):
  - IU's own pages of the programme and IU-wide pages: FAQPage JSON-LD and question headings;
  - question-only forum pages (role "questions", hosts in config/sources.yaml
    question_only_hosts, robots.txt respected by fetch). Only the question, its URL and date are
    kept; a forum is never a fact source (pipeline.facts.authority_problems rejects it).
Each question gets a topic and the fact fields that answer it (config/question_topics.yaml), and
the live facts of those fields. Fields without a fact go once through research(); a question
still without a fact is a gap with the reason. Nothing is invented.
Output: data/questions/<slug>.json (shape agreed with Build pages, which writes the FAQ).
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
TOPICS_PATH = ROOT / "config" / "question_topics.yaml"
LIVE = ("auto_accepted", "approved")
Q_TAGS = ("h1", "h2", "h3", "h4", "h5", "summary", "button", "dt", "strong", "a", "li")
Q_MIN, Q_MAX = 10, 200


@lru_cache(maxsize=1)
def _load(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def load_topics(path: Path | None = None) -> dict:
    return _load(str(path or TOPICS_PATH))


def _any(words: list[str], text: str) -> bool:
    return any(re.search(w, text, re.IGNORECASE) for w in words or [])


def topic_for(question: str, cfg: dict) -> str:
    """The first topic whose words appear; "other" if none."""
    return next((t["key"] for t in cfg["topics"] if _any(t.get("words"), question)), "other")


def fields_for(question: str, topic: str, cfg: dict) -> list[str]:
    """The fact fields whose words appear in the question; none = the topic's own fields."""
    hit = [k for k, words in (cfg.get("field_words") or {}).items() if _any(words, question)]
    if hit:
        return hit
    return list(next((t.get("fields") or [] for t in cfg["topics"] if t["key"] == topic), []))


def relevant(question: str, programme_name: str | None, cfg: dict | None = None) -> bool:
    """A forum question naming another university or school is about another provider."""
    cfg = cfg or load_topics()
    names_other = _any([rf"\b{w}\b" for w in cfg.get("institution_words") or []], question)
    names_iu = _any([rf"\b{w}\b" for w in cfg.get("own_institution_words") or []], question)
    return names_iu or not names_other


def _clean(text: str) -> str:
    return " ".join((text or "").split()).strip()


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9äöüß]+", " ", text.lower()).strip()


def _questions_in(html: str) -> list[str]:
    """Questions on a page: FAQPage JSON-LD names, then headings/items that end with '?'."""
    from pipeline.fetch import _faq_pairs
    soup = BeautifulSoup(html or "", "html.parser")
    out = []
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(s.string or s.get_text() or "")
        except ValueError:
            continue
        out += [_clean(q) for q, _a in _faq_pairs(data)]
    for s in soup.find_all(["script", "style"]):
        s.decompose()
    for tag in soup.find_all(Q_TAGS):
        t = _clean(tag.get_text(" ", strip=True))
        if t.endswith("?") and Q_MIN <= len(t) <= Q_MAX and not tag.find(Q_TAGS):
            out.append(t)
    seen, uniq = set(), []
    for q in out:
        if q and q.endswith("?") and Q_MIN <= len(q) <= Q_MAX and _key(q) not in seen:
            seen.add(_key(q))
            uniq.append(q)
    return uniq


def _snapshots(sources_dir: Path):
    base = Path(sources_dir)
    for d in sorted(base.iterdir()) if base.exists() else []:
        if (d / "meta.json").exists() and (d / "snapshot.html").exists():
            yield d, json.loads((d / "meta.json").read_text(encoding="utf-8"))


def iu_questions(slug: str, sources_dir: Path) -> list[dict]:
    """IU's own questions: the programme's own pages and IU-wide pages (never another
    programme's pages). Only question, kind, url, retrieved_at are kept."""
    out = []
    for d, meta in _snapshots(sources_dir):
        own = meta.get("programme") == slug and meta.get("role") in ("hub", "model", "variant")
        if not (own or meta.get("role") == "iu_wide"):
            continue
        for q in _questions_in((d / "snapshot.html").read_text(encoding="utf-8")):
            out.append({"question": q, "kind": "iu_faq", "url": meta.get("url"),
                        "retrieved_at": meta.get("fetched_at")})
    return out


def forum_questions(slug: str, sources_dir: Path, programme_name: str | None,
                    cfg: dict | None = None) -> list[dict]:
    """Question-only forum pages saved for this programme (or for all): titles that are
    questions and do not name another provider."""
    cfg = cfg or load_topics()
    out = []
    for d, meta in _snapshots(sources_dir):
        if meta.get("role") != "questions" or meta.get("for_programme") not in (None, slug):
            continue
        for q in _questions_in((d / "snapshot.html").read_text(encoding="utf-8")):
            if relevant(q, programme_name, cfg):
                out.append({"question": q, "kind": "forum", "url": meta.get("url"),
                            "retrieved_at": meta.get("fetched_at")})
    return out


def _live(facts_doc: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for f in facts_doc.get("facts", []):
        if f.get("status") in LIVE:
            out.setdefault(f["field"], []).append(f["id"])
    return out


def build_questions(slug: str, sources_dir: Path, facts_doc: dict, research=None,
                    programme_name: str | None = None, now: str | None = None,
                    cfg: dict | None = None) -> dict:
    """The questions file for one programme (see the module docstring)."""
    cfg = cfg or load_topics()
    raw = iu_questions(slug, sources_dir) + forum_questions(slug, sources_dir, programme_name, cfg)
    skip = cfg.get("skip_patterns") or []
    merged: dict[str, dict] = {}
    for r in raw:
        if _any(skip, r["question"]):                     # page prompts, not student questions
            continue
        k = _key(r["question"])
        q = merged.setdefault(k, {"question": r["question"], "sources": []})
        src = {"kind": r["kind"], "url": r["url"], "retrieved_at": r["retrieved_at"]}
        if src not in q["sources"]:
            q["sources"].append(src)
    live = _live(facts_doc)
    for q in merged.values():
        q["topic"] = topic_for(q["question"], cfg)
        q["fields"] = fields_for(q["question"], q["topic"], cfg)
    missing = sorted({f for q in merged.values() for f in q["fields"] if f not in live})
    found, why = {}, {}
    if missing and research is not None:
        try:
            res = research(slug, missing)
        except Exception as e:  # noqa: BLE001 - research failure must show, never hide
            res = {f: {"status": "error", "reason": f"research failed: {e}"} for f in missing}
        for f, r in res.items():
            if r.get("status") == "found":
                found[f] = list(r.get("fact_ids") or [])
            else:
                why[f] = f"{r.get('status')}: {r.get('reason') or ''}".strip()
    questions = []
    for k, q in merged.items():
        ids = [i for f in q["fields"] for i in live.get(f, []) + found.get(f, [])]
        ids = list(dict.fromkeys(ids))
        reason = None
        if not ids:
            reason = ("no fact field answers this question" if not q["fields"] else
                      "; ".join(f"{f} {why.get(f, 'not researched')}" for f in q["fields"]))
        questions.append({"id": "q_" + hashlib.sha1(k.encode()).hexdigest()[:10],
                          "question": q["question"], "topic": q["topic"],
                          "sources": q["sources"], "seen": len(q["sources"]),
                          "fields": q["fields"], "fact_ids": ids,
                          "status": "answerable" if ids else "gap", "gap_reason": reason})
    questions.sort(key=lambda q: (q["status"] != "answerable", -q["seen"], q["topic"]))
    topics: dict[str, int] = {}
    for q in questions:
        topics[q["topic"]] = topics.get(q["topic"], 0) + 1
    return {"slug": slug,
            "generated_at": now or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "questions": questions, "topics": topics}


def write_questions(doc: dict, root: Path | None = None) -> Path:
    path = Path(root or ROOT) / "data" / "questions" / f"{doc['slug']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
