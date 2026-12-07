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

from bs4 import BeautifulSoup

from pipeline.personal_age import find_personal_ages
from pipeline.source_evals import sources_config   # + eval-approved hosts
from pipeline.util import load_yaml, read_yaml

ROOT = Path(__file__).resolve().parent.parent
TOPICS_PATH = ROOT / "config" / "question_topics.yaml"
LIVE = ("auto_accepted", "approved")
Q_TAGS = ("h1", "h2", "h3", "h4", "h5", "summary", "button", "dt", "strong", "a", "li")
Q_MIN, Q_MAX = 10, 200


@lru_cache(maxsize=1)
def _load(path: str) -> dict:
    return load_yaml(path)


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
    """False when a forum question names another university, school or provider (after IU's
    own names are taken out): "IU oder AKAD Hochschule?" is about another provider too. Short
    names in capitals ("HFH", "SRH") count as providers unless listed in known_acronyms."""
    cfg = cfg or load_topics()
    rest = question
    for w in sorted(cfg.get("own_institution_words") or [], key=len, reverse=True):
        rest = re.sub(rf"\b{w}\b(\s+internationale\s+hochschule)?", " ", rest, flags=re.I)
    if _any(cfg.get("institution_words") or [], rest):
        return False
    known = {a.upper() for a in cfg.get("known_acronyms") or []}
    return not [c for c in re.findall(r"\b[A-ZÄÖÜ]{2,7}\b", rest) if c.upper() not in known]


def about_programme(question: str, programme_name: str | None, cfg: dict) -> bool:
    """A forum question counts for a programme if it names it, or if it is a general study
    question (study_words) on a known topic."""
    name = re.sub(r"\s*\([^)]*\)\s*$", "", programme_name or "")
    if name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", question, re.I):
        return True
    if not _any(cfg.get("study_words") or [], question):
        return False
    if any(_names(question, other) for other in _programme_names() if other != programme_name):
        return False                     # names another programme: not general, not ours
    if topic_for(question, cfg) not in set(cfg.get("general_topics") or []):
        return False
    return not any(re.search(m, question) for m in cfg.get("specific_markers") or [])


@lru_cache(maxsize=4)
def _programme_names_cached(root: str, version: tuple) -> tuple:
    from pipeline import registry
    return tuple(p.get("name") for p in registry.programme_list(root) if p.get("name"))


def _programme_names() -> list[str]:
    """Cached per version of the programmes files: a programme added in the chat is seen by
    the next call, no restart (registry.files_version)."""
    from pipeline import registry
    return list(_programme_names_cached(str(ROOT), registry.files_version(ROOT)))


def _names(question: str, programme_name: str | None) -> bool:
    name = re.sub(r"\s*\([^)]*\)\s*$", "", programme_name or "")
    return bool(name) and bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", question, re.I))


def question_id(text: str) -> str:
    """Same formula as Build pages (pipeline.build.faq.question_id): a chat-added question and
    the researched copy get the same id."""
    return "q_" + hashlib.sha256(" ".join((text or "").split()).lower().encode()).hexdigest()[:12]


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
            if relevant(q, programme_name, cfg) and about_programme(q, programme_name, cfg):
                out.append({"question": q, "kind": "forum", "url": meta.get("url"),
                            "retrieved_at": meta.get("fetched_at"),
                            "names_programme": _names(q, programme_name)})
    return out


GENERAL_SYSTEM = """Du schreibst Fragen aus einem Forum für Studieninteressierte allgemein um.
Regeln:
- Entferne alles Persönliche des Fragenden: Alter ("mit 47", "mit Mitte 40", "als 52-Jährige"),
  Familie, Namen, Herkunft, den eigenen Job, die eigene Lebensgeschichte ("als Schweizer",
  "in meinem Job"). Behalte nur die allgemeine Frage; nenne nie das Alter einer Person.
- Füge nichts hinzu: keine neue Zahl, keine Behauptung, keine neue Sache. Nutze die Wörter der
  Frage selbst und nur einfache Fragewörter (kann, ist, gibt es, wie, was, wann, welche ...).
- Jede Frage ist genau EINE Frage und endet mit "?". Enthält das Original zwei Fragen, gib zwei
  Fragen zurück.
- Enthält das Original eine Behauptung, mache daraus nur eine Frage, nie eine Aussage.
Antworte nur im verlangten Format."""
GENERAL_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["general"],
                  "properties": {"general": {"type": "array", "minItems": 1, "maxItems": 3,
                                             "items": {"type": "string"}}}}
_WORD = re.compile(r"[A-Za-zÄÖÜäöüß]+|\d+(?:[.,]\d+)?")


def _words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text or "")]


def check_general(original: str, forms: list[str], cfg: dict | None = None
                  ) -> tuple[list[str], list[str]]:
    """(kept, problems). A general form is kept only if it is one question ("?" once, at the
    end), names no person's age (pipeline/personal_age.py), adds no number, and every word is a word of the original (the same word, or the same
    first 5 letters) or an allowed question word; words under 5 letters must match exactly."""
    cfg = cfg or load_topics()
    allowed = {w.lower() for w in cfg.get("general_allowed_words") or []}
    orig = [w for w in _words(original) if not w[0].isdigit()]
    numbers = {w for w in _words(original) if w[0].isdigit()}
    kept, problems = [], []
    for f in forms or []:
        f = _clean(f)
        if not f.endswith("?"):
            problems.append(f"{f!r}: not a question (a general form must stay a question)")
            continue
        if f.count("?") > 1:
            problems.append(f"{f!r}: more than one question in one form (split it)")
            continue
        new_numbers = [w for w in _words(f) if w[0].isdigit() and w not in numbers]
        if new_numbers:
            problems.append(f"{f!r}: adds a number not in the original: {new_numbers}")
            continue
        ages = find_personal_ages(f)
        if ages:
            problems.append(f"{f!r}: still has a personal age: {ages[0]!r}")
            continue
        # same word, or the same first 5 letters (Soziale/Sozialer); short words must match
        foreign = [w for w in _words(f) if not w[0].isdigit() and w not in allowed
                   and not any(w == o or (len(w) >= 5 and len(o) >= 5 and w[:5] == o[:5])
                               for o in orig)]
        if foreign:
            problems.append(f"{f!r}: uses a word not in the original: {foreign}")
            continue
        kept.append(f)
    return kept, problems


def generalise(question: str, runner, model: str, cfg: dict | None = None
               ) -> tuple[list[str], list[str]]:
    """The writer model's general forms of a forum question, checked by rule."""
    answer = runner(system=GENERAL_SYSTEM, user=f"Frage:\n{question}", schema=GENERAL_SCHEMA,
                    model=model) or {}
    forms = [f for f in answer.get("general") or [] if isinstance(f, str)]
    if not forms:
        return [], ["writer model returned no question"]
    kept, problems = check_general(question, forms, cfg)
    return list(dict.fromkeys(kept)), problems


def _live(facts_doc: dict, sources_dir: Path | None = None,
          sources_cfg: dict | None = None) -> dict[str, list[str]]:
    """Live fact ids per field; a fact from a forum is never an answer (question-only host)."""
    from pipeline.facts import from_question_only_source
    out: dict[str, list[str]] = {}
    for f in facts_doc.get("facts", []):
        if f.get("status") in LIVE and not from_question_only_source(f, sources_dir,
                                                                     sources_cfg or {}):
            out.setdefault(f["field"], []).append(f["id"])
    return out


def build_questions(slug: str, sources_dir: Path, facts_doc: dict, research=None,
                    programme_name: str | None = None, now: str | None = None,
                    cfg: dict | None = None, extra: list[dict] | None = None,
                    generalise_runner=None, model: str | None = None,
                    sources_cfg: dict | None = None) -> dict:
    """The questions file for one programme (see the module docstring). extra: questions the
    user added (kind "user"), kept and filled in like every other question."""
    cfg = cfg or load_topics()
    raw = iu_questions(slug, sources_dir) + forum_questions(slug, sources_dir, programme_name, cfg)
    raw += [{"question": e["question"], "kind": e.get("kind", "user"), "url": e.get("url"),
             "retrieved_at": e.get("retrieved_at")} for e in extra or []]
    skip = cfg.get("skip_patterns") or []
    merged: dict[str, dict] = {}
    for r in raw:
        if r["kind"] != "user" and _any(skip, r["question"]):   # page prompts, not student questions
            continue
        k = _key(r["question"])
        q = merged.setdefault(k, {"question": r["question"], "sources": [], "is_general": True})
        if r["kind"] != "forum" or r.get("names_programme"):
            q["is_general"] = False         # IU's own, the user's, or a forum question naming it
        src = {"kind": r["kind"], "url": r["url"], "retrieved_at": r["retrieved_at"]}
        if src not in q["sources"]:
            q["sources"].append(src)
    if sources_cfg is None:
        sources_cfg = sources_config()
    live = _live(facts_doc, sources_dir, sources_cfg)
    for q in merged.values():
        q["topic"] = topic_for(q["question"], cfg)
        q["fields"] = fields_for(q["question"], q["topic"], cfg)
        # general form (the user's FAQ fix): forum questions through the writer model and the
        # word check; IU's own and the user's questions are their own general form
        forum = any(src["kind"] == "forum" for src in q["sources"]) and \
            not any(src["kind"] != "forum" for src in q["sources"])
        if forum and generalise_runner is not None and not model:
            forms, q["general_problems"] = [], ["not generalised: no writer model in "
                                                "config/models.yaml agents.writer"]
        elif forum and generalise_runner is not None:
            try:
                forms, problems = generalise(q["question"], generalise_runner, model, cfg)
            except Exception as e:  # noqa: BLE001 - a model failure must show, never hide
                forms, problems = [], [f"writer model failed: {e}"]
            q["general_problems"] = problems
        elif forum:
            forms, q["general_problems"] = [], ["not generalised (no writer model in this run)"]
        else:
            forms = [q["question"]]
        q["general"] = [{"question": g, "topic": topic_for(g, cfg),
                         "fields": fields_for(g, topic_for(g, cfg), cfg)} for g in forms]
    missing = sorted({f for q in merged.values()
                      for f in q["fields"] + [x for g in q["general"] for x in g["fields"]]
                      if f not in live})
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
        for g in q["general"]:
            g["fact_ids"] = list(dict.fromkeys(i for f in g["fields"]
                                               for i in live.get(f, []) + found.get(f, [])))
            g["status"] = "answerable" if g["fact_ids"] else "gap"
        questions.append({"id": question_id(q["question"]),
                          "question": q["question"], "topic": q["topic"],
                          "sources": q["sources"], "seen": len(q["sources"]),
                          "scope": "general" if q["is_general"] else "programme",
                          "fields": q["fields"], "fact_ids": ids,
                          "status": "answerable" if ids else "gap", "gap_reason": reason,
                          "general": q["general"],
                          **({"general_problems": q["general_problems"]}
                             if q.get("general_problems") else {})})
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


def _fetch_question_sources(root: Path, sources_cfg: dict, cfg: dict, transport=None,
                            now: datetime | None = None) -> None:
    """Fetch the forum question pages again when missing or older than refresh_days."""
    from pipeline.fetch import DEFAULT_USER_AGENT, fetch_all, source_id
    out_dir = Path(root) / "data" / "sources"
    now = now or datetime.now(timezone.utc)
    due = []
    for src in cfg.get("question_sources") or []:
        for url in src.get("urls") or []:
            meta = out_dir / source_id(url) / "meta.json"
            if meta.exists():
                at = json.loads(meta.read_text(encoding="utf-8")).get("fetched_at") or ""
                try:
                    age = (now - datetime.fromisoformat(at.replace("Z", "+00:00"))).days
                except ValueError:
                    age = 10 ** 6
                if age < int(cfg.get("refresh_days") or 30):
                    continue
            due.append({"url": url, "programme": None, "role": "questions", "rule": src["id"]})
    if due:
        settings = (read_yaml(ROOT / "config" / "settings.yaml")
                    or {}).get("fetch", {})
        kw = {"transport": transport} if transport is not None else {}
        fetch_all([], [], sources_cfg, out_dir, independent=due, pause_seconds=0 if transport
                  else settings.get("pause_seconds", 1.0),
                  user_agent=settings.get("user_agent", DEFAULT_USER_AGENT), **kw)


def research_questions(slug: str, root: Path | None = None, research=None,
                       programme_name: str | None = None, transport=None,
                       now: str | None = None, generalise_runner=None) -> dict:
    """Build pages' hook (agreed 2026-12-03): refresh the forum pages (cache-first), rebuild
    data/questions/<slug>.json, keep the user's own questions (sources kind "user") and fill in
    their topic, fields and facts, keep each question's first_seen, and log added/removed
    questions to data/questions/<slug>.changes.jsonl (by: research)."""
    root = Path(root or ROOT)
    cfg = load_topics()
    sources_cfg = sources_config()
    if programme_name is None:
        from pipeline import registry
        programme_name = (registry.programme(slug, ROOT) or {}).get("name")
    if research is None:
        from pipeline.research import research as research_fn
        research = lambda s, f: research_fn(s, f, root=root)  # noqa: E731
    model = (read_yaml(ROOT / "config" / "models.yaml")
             or {}).get("agents", {}).get("writer")
    if generalise_runner is None:          # the writer model, cached (same question = no call)
        from pipeline.llm import cached_runner, claude_code_runner
        generalise_runner = cached_runner(claude_code_runner)
    stamp = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    _fetch_question_sources(root, sources_cfg, cfg, transport,
                            datetime.fromisoformat(stamp.replace("Z", "+00:00")))
    from pipeline.decisions import safe_slug
    qpath = root / "data" / "questions" / f"{safe_slug(slug)}.json"
    old = json.loads(qpath.read_text(encoding="utf-8")) if qpath.exists() else {"questions": []}
    old_by = {q["id"]: q for q in old.get("questions", [])}
    fpath = root / "data" / "facts" / f"{slug}.json"
    facts_doc = json.loads(fpath.read_text(encoding="utf-8")) if fpath.exists() else {"facts": []}
    user = [q for q in old.get("questions", [])
            if any(src.get("kind") == "user" for src in q.get("sources", []))]
    doc = build_questions(slug, root / "data" / "sources", facts_doc, research=research,
                          programme_name=programme_name, now=stamp, cfg=cfg,
                          extra=[{"question": q["question"], **src} for q in user
                                 for src in q["sources"] if src.get("kind") == "user"],
                          generalise_runner=generalise_runner, model=model,
                          sources_cfg=sources_cfg)
    for q in doc["questions"]:
        q["first_seen"] = (old_by.get(q["id"]) or {}).get("first_seen") or stamp
    new_ids = {q["id"] for q in doc["questions"]}
    changes = [{"at": stamp, "change": "added", "id": q["id"], "question": q["question"],
                "by": "research", "reason": "new in " + ", ".join(sorted({s["kind"] for s in q["sources"]}))}
               for q in doc["questions"] if q["id"] not in old_by]
    changes += [{"at": stamp, "change": "removed", "id": q["id"], "question": q["question"],
                 "by": "research", "reason": "no longer on any source page"}
                for q in old.get("questions", []) if q["id"] not in new_ids]
    write_questions(doc, root)
    if changes:
        log = qpath.with_suffix(".changes.jsonl")
        with log.open("a", encoding="utf-8") as fh:
            for c in changes:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    return doc
