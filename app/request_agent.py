"""Request chat (reset checklist item 16; the user 2026-12-02: "why is it not a proper chat",
then "simplify it"). The model leads a real conversation with the full history and keeps a
draft of the request; code is only the safety net.

Scope: a NEW programme (its overview page) or IMPROVE an existing programme's overview page.
  new     = name + degree + the iu.de page if one exists; without one, a short brief the agent
            asks for in the chat, only the top facts that are still missing (the user
            2026-12-03: "I don't have the time to fill everything out")
  improve = programme + what should change, and/or a question for its FAQ (the user's own
            words; it goes into the questions file, the next Rebuild researches it)
Goal, market and language are defaulted silently by the pipeline.

  Chat(progs, hosts, runner, model).say(text) -> the reply (model text; one plain line from code
      only when it blocks something; the confirmation once the draft is complete)
  validate(draft, progs, hosts) -> (clean draft, blocking notes)
  ready(draft) -> complete?
  confirmation(draft, language) -> the one confirmation line, in the conversation's language
  slug_for(name) -> the new programme's slug
The model never supplies facts: numbers, prices and dates are dropped from the change, unknown
fields are dropped, a source link must be on an allowed domain.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml

_ROOT = Path(__file__).resolve().parent.parent


def _settings_top_facts() -> list[str]:
    try:
        cfg = yaml.safe_load((_ROOT / "config" / "settings.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return []
    return [f for f in cfg.get("top_facts") or [] if isinstance(f, str)]

SCHEMA = {"type": "object", "properties": {
    "reply": {"type": "string"},
    "language": {"type": "string", "enum": ["de", "en"]},
    "draft": {"type": "object", "properties": {
        "kind": {"type": "string", "enum": ["new", "improve"]},
        "programme": {"type": "string"}, "name": {"type": "string"},
        "degree": {"type": "string"}, "source_url": {"type": "string"},
        "change": {"type": "string"}, "question": {"type": "string"},
        "brief": {"type": "object", "additionalProperties": {"type": "string"}}}}},
    "required": ["reply", "language", "draft"]}

SYSTEM = (
    "You help the user of a page workbench in a short, friendly conversation. Always reply in "
    "English, whatever language the user writes in. There are two kinds of request: (1) a NEW "
    "programme: the pipeline builds its overview page; you need only its name and its degree "
    "(e.g. B.A., B.Sc., M.A., M.Sc., MBA). Never ask for a link or for facts: the agents look "
    "for the programme's page on www.iu.de and for every fact themselves, and ask the user "
    "later only for what they can't find. If the user gives a www.iu.de address anyway, put "
    "it into 'source_url'; if the user states facts anyway, put the user's own words into "
    "'brief' (field key -> text) and never write a value the user didn't say. (2) IMPROVE the "
    "overview page of an existing programme: you need which programme and what should change. "
    "Infer what you can: 'a new page about X' means a new programme X unless X is in the list "
    "of existing programmes, then it is an improvement. When the user asks a question people "
    "may have about a programme, or wants a question added to its FAQ, that is an improvement "
    "too: put the question, in the user's own words, into 'question'. Ask for what is still "
    "missing in one short message and never ask about anything else (no page types, no "
    "markets, no goals). Never repeat a question you already asked in this conversation. "
    "Never add facts: no prices, dates, durations or numbers of your own. Keep 'draft' up to "
    "date with what you know so far. When the draft is complete, say so in one short line; "
    "the app shows the confirmation.")

DEGREE = re.compile(r"^(B|M)\.?\s?(A|Sc|Eng|Ed|BA|Mus|Ed\.)\.?$|^MBA$|^LL\.?\s?[BM]\.?$", re.I)
_FACTLIKE = re.compile(r"\d|€|%|\beuro\b", re.I)
_UML = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "ae", "Ö": "oe", "Ü": "ue"})


def slug_for(name: str) -> str:
    t = unicodedata.normalize("NFKD", str(name or "").translate(_UML))
    t = t.encode("ascii", "ignore").decode().lower()
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", t)).strip("-")


def _host(url: str) -> str:
    m = re.match(r"https?://([^/?#]+)", url or "", re.I)
    return m.group(1).lower() if m else ""


def _find(progs: list[dict], value: str) -> dict | None:
    v = str(value or "").strip().lower()
    return next((p for p in progs if v in (p["slug"].lower(), str(p.get("name", "")).lower())
                 or slug_for(v) == p["slug"]), None)


_MARKUP = re.compile(r"[<>`]|\[[^\]]*\]\(")


def _norm(t: str) -> str:
    return " ".join(str(t or "").lower().split())


def _words(t: str) -> str:
    """Letters and digits only, lower case: the model's "?" or capitals keep it the user's
    question (review 2026-12-03)."""
    return " " + " ".join(re.sub(r"[^\w]+", " ", str(t or "").lower()).split()) + " "


def validate(draft, progs: list[dict], hosts: list[str],
             brief_fields: list[str] | None = None, said: str | None = None) -> tuple[dict, list[str]]:
    """Only the request fields, each checked. Returns the clean draft and the lines to show
    because something was refused (empty = nothing blocks)."""
    d, notes = {}, []
    if not isinstance(draft, dict) or draft.get("kind") not in ("new", "improve"):
        return d, notes
    d["kind"] = draft["kind"]
    if d["kind"] == "improve":
        if draft.get("programme"):
            p = _find(progs, draft["programme"])
            if p:
                d["programme"], d["programme_name"] = p["slug"], p.get("name") or p["slug"]
            else:
                notes.append(f"I don't know a programme called “{draft['programme']}”. Which "
                             "existing programme do you mean, or is it a new one?")
        change = " ".join(str(draft.get("change") or "").split())
        if change:
            if _FACTLIKE.search(change) or len(change) > 300:
                notes.append("A change can't carry numbers, prices or dates: those come only "
                             "from the sources. Say the wish without them.")
            else:
                d["change"] = change
        q = " ".join(str(draft.get("question") or "").split())
        if q:
            # the user's own question (never a model's rewording), plain text
            if len(q) > 200 or _MARKUP.search(q):
                notes.append("A FAQ question is one plain question without markup. How would "
                             "people ask it?")
            elif said is not None and _words(q) not in _words(said):
                notes.append("I can only add the question in your own words. Please write it "
                             "as people would ask it.")
            else:
                d["question"] = q
        return d, notes
    name = " ".join(str(draft.get("name") or "").split())
    if name:
        if _find(progs, name):
            notes.append(f"“{name}” already exists. Do you want to improve its page instead?")
        elif _FACTLIKE.search(name) or not slug_for(name):
            notes.append("That name can't be used for a programme. What is it called?")
        else:
            d["name"] = name
    degree = str(draft.get("degree") or "").strip()
    if degree:
        if DEGREE.match(degree):
            d["degree"] = degree
        else:
            notes.append(f"“{degree}” isn't a degree I know. Which degree is it (e.g. B.Sc.)?")
    url = str(draft.get("source_url") or "").strip()
    if url:
        if not url.lower().startswith("http"):
            url = "https://" + url.lstrip("/")
        if _host(url) in hosts:
            d["source_url"] = url
        else:
            notes.append(f"I can only use pages on {', '.join(hosts)} as the source. Is there "
                         "one there?")
    kept = {k: v for k, (v, _) in brief_status(draft.get("brief"), brief_fields, said).items() if v}
    if kept:
        d["brief"] = kept
    return d, notes


def brief_status(raw, brief_fields: list[str] | None, said: str | None) -> dict:
    """{field: (kept text or None, why not)} for the facts the user stated. A brief holds only
    the user's own words (the model can't invent a fact), IU fields only, no markup. Never a
    reason to block the request: each fact gets its own line (the user 2026-12-04)."""
    out = {}
    if not isinstance(raw, dict):
        return out
    allowed, heard = set(brief_fields or []), _norm(said)
    for k, v in raw.items():
        v = " ".join(str(v).split()) if isinstance(v, str) else ""
        if not v:
            continue
        if k not in allowed:
            out[k] = (None, "an outside-world claim: the agents research it on official sources")
        elif len(v) > 300 or _MARKUP.search(v):
            out[k] = (None, "it needs to be plain words (no markup, at most 300 characters)")
        elif said is None or _norm(v) not in heard:
            out[k] = (None, "not in your own words: please write it as you want it on the page")
        else:
            out[k] = (v, "")
    return out


def fact_lines(status: dict, labels: dict | None = None) -> list[str]:
    """One line per fact: saved with the brief, or not saved and why."""
    labels = labels or {}
    return [f"✓ {labels.get(k, k)}: “{v}” (saved with the brief)" if v else
            f"✗ {labels.get(k, k)}: not saved, {why}" for k, (v, why) in status.items()]


def ready(d: dict) -> bool:
    if d.get("kind") == "improve":
        return bool(d.get("programme") and (d.get("change") or d.get("question")))
    # name + degree are enough: the agents look for the page and the facts (the user 2026-12-04)
    return d.get("kind") == "new" and bool(d.get("name") and d.get("degree"))


def confirmation(d: dict, language: str = "en", top_facts: list[str] | None = None) -> str:
    """The one confirmation line, always in English (the user 2026-12-04)."""
    if d.get("kind") == "improve":
        name = d.get("programme_name", d["programme"])
        if not d.get("change"):
            return (f"I'll add the question “{d['question']}” to the FAQ list for {name}. The "
                    "next Rebuild researches it; it goes on the page once a fact answers it.")
        line = f"I'll save for {name}: “{d['change']}” and build the overview page again."
        if d.get("question"):
            line += f" The question “{d['question']}” also goes into the FAQ list."
        return line
    src = d.get("source_url")
    short = re.sub(r"^https?://(www\.)?", "", src or "")
    shown = "; ".join(f"{k}: {v}" for k, v in (d.get("brief") or {}).items())
    return (f"I'll create: {d['name']} ({d['degree']}) · overview page · "
            + " · ".join(x for x in (f"source: {short}" if src else "",
                                     f"brief: {shown}" if shown else "") if x)
            + (" · " if src or shown else "")
            + "the agents look for the rest and ask you only for what they can't find.")


def brief_from_draft(d: dict, slug: str, provided_by: str, provided_at: str) -> dict:
    """The chat's brief in the saved brief shape (app/briefs.validate_brief checks it)."""
    return {"programme": slug, "name": d["name"], "degree": d["degree"],
            "provided_by": provided_by, "provided_at": provided_at,
            "fields": {k: [{"model": None, "text": v}] for k, v in (d.get("brief") or {}).items()},
            "images": {"mode": "none"}}


class Chat:
    def __init__(self, progs: list[dict], hosts: list[str], runner, model: str,
                 brief_fields: list[str] | None = None, top_facts: list[str] | None = None):
        self.progs, self.hosts, self.runner, self.model = progs, hosts, runner, model
        self.brief_fields = list(brief_fields or [])
        self.top_facts = list(top_facts) if top_facts is not None else _settings_top_facts()
        self.history: list[tuple[str, str]] = []          # (who, text), who = user | agent
        self.draft: dict = {}
        self.language = "en"          # always English (the user 2026-12-04)
        self.blocked = False          # something was refused this turn: no confirm button
        self.labels: dict = {}        # field key -> plain label, for the per-fact lines
        self.reported: dict = {}      # fact lines already said: never repeated

    def _prompt(self) -> str:
        known = "; ".join(f"{p.get('name', p['slug'])} ({p.get('degree', '')})" for p in self.progs)
        talk = "\n".join(f"{'User' if w == 'user' else 'You'}: {t}" for w, t in self.history)
        return (f"Existing programmes: {known or 'none'}\nDraft so far: {self.draft}\n"
                + self._fields_line() + f"Conversation:\n{talk}")

    def _fields_line(self) -> str:
        """The 'brief' keys the model must use (E11 eval 2026-12-04: without them it guessed
        'admission' for admission_ohne_abitur and the user's fact was lost). IU fields first;
        outside-world fields only so a claim lands under its own key and goes to research."""
        if not self.brief_fields:
            return ""
        lab = self.labels or {}
        iu = "; ".join(f"{k} ({lab.get(k, k)})" for k in self.brief_fields)
        ext = "; ".join(f"{k} ({v})" for k, v in lab.items() if k not in set(self.brief_fields))
        return (f"Fact field keys for 'brief' (use exactly these keys): {iu}\n"
                + (f"Outside-world fields (never saved, the agents research them; still use the "
                   f"key if the user states one): {ext}\n" if ext else ""))

    def say(self, text: str) -> str:
        self.history.append(("user", text))
        try:
            out = self.runner(system=SYSTEM, user=self._prompt(), schema=SCHEMA, model=self.model)
        except Exception:                        # the model being down never changes anything
            reply = ("I couldn't reach the model just now. Nothing was saved; please try again.")
            self.history.append(("agent", reply))
            return reply
        out = out if isinstance(out, dict) else {}
        merged = {**self.draft, **{k: v for k, v in (out.get("draft") or {}).items() if v}} \
            if isinstance(out.get("draft"), dict) else self.draft
        if merged.get("kind") != self.draft.get("kind") and self.draft:
            merged = {k: v for k, v in (out.get("draft") or {}).items() if v}
        if isinstance(merged.get("brief"), dict) and isinstance(self.draft.get("brief"), dict):
            merged["brief"] = {**self.draft["brief"], **merged["brief"]}     # the brief grows
        said = " ".join(t for w, t in self.history if w == "user")
        self.draft, notes = validate(merged, self.progs, self.hosts, self.brief_fields, said)
        self.blocked = bool(notes)    # a refused part never leaves the rest to confirm alone
        reply = " ".join(notes) if notes else str(out.get("reply") or "").strip()
        status = {k: v for k, v in brief_status((out.get("draft") or {}).get("brief")
                                                if isinstance(out.get("draft"), dict) else None,
                                                self.brief_fields, said).items()
                  if self.reported.get(k) != v}
        if status:                    # one line per fact the user gave: saved, or why not
            self.reported.update(status)
            reply = (reply + "\n\n" if reply else "") + "\n".join(fact_lines(status, self.labels))
        if not notes and ready(self.draft):
            reply = (reply + "\n\n" if reply else "") + confirmation(self.draft, self.language,
                                                                     self.top_facts)
        self.history.append(("agent", reply))
        return reply
