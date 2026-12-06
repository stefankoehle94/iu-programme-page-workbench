"""Improve with the agent: a small chat on the page view (the user 2026-12-04: "when I click
improve this page there should be a small chat opening where I describe to the agent what's
wrong and the agent takes this in and improves it based on the feedback").

  FeedbackChat(root, slug, name, runner, model, sections, fields)
      .say(text) -> reply      the model reads the feedback; code checks every item
      .ready() -> bool         a plan exists (and its scope question is answered)
      .set_scope("page"|"every")
  plan_text(items, sections, fields, scope) -> str     one line per thing the agent will do
  apply(root, slug, items, scope, *, role) -> {wishes, facts, proposals, refused}

What happens to an item (code decides, never the model alone):
  wording / structure / missing_content  -> a wish for this page's writer and reviser
      (app/briefs.add_instruction, which refuses a number, price or date), then Rebuild
  fact  -> never a wish: a fact request (feedback.jsonl) that Create page researches before
      Write; still missing, the missing-facts card asks the user (pipeline/create.py)
  every_page (a rule word, or the model's hint) -> "Only this page, or every page?";
      every page = a rule proposal in data/rule_proposals.jsonl for review, never applied

The chat is always English; the page stays German. Each line is saved in
data/pages/<slug>/feedback.jsonl.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from pipeline.util import read_yaml

KINDS = ("wording", "structure", "missing_content", "fact")
KIND_LABEL = {"wording": "Wording", "structure": "Structure", "missing_content": "Missing content",
              "fact": "Fact"}
MAX_LEN = 300
# a rule for every page, said in the user's words (English or German)
RULE_WORDS = re.compile(r"(?<!\w)(always|never|every page|all pages|each page|on every|"
                        r"immer|nie|niemals|jede seite|allen seiten|alle seiten)(?!\w)", re.I)
SCOPE_QUESTION = "Only this page, or every page?"
_MONEY = re.compile(r"€|%|\beuro\b|\bprozent\b|\bpercent\b", re.I)

SYSTEM = (
    "You help the user improve ONE study programme page in a short conversation. Always reply "
    "in English, whatever language the user writes in; the page itself stays German. Turn the "
    "user's feedback into items. Each item: 'kind' = 'wording' (how something is said), "
    "'structure' (order or layout of sections), 'missing_content' (a topic the page should "
    "cover) or 'fact' (the user wants a specific fact on the page: a price, a date, a number, a "
    "name, a claim about the world); 'text' = the instruction in plain English, close to the "
    "user's own words, at most 300 characters; 'section' = one of the section keys you are "
    "given, or '' when none fits; 'field' = for a fact, one of the fact field keys you are "
    "given, or ''; 'every_page' = true only when the user states a general rule ('always…', "
    "'never…', a style point for all pages). Never write a fact's value into 'text' for any "
    "kind other than 'fact', and never add facts of your own: no prices, dates, numbers or "
    "names the user didn't say. If it is unclear which section or what should change, set "
    "'clear' to false and put ONE short question into 'question'; never ask more than that.")

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["clear", "question", "items"],
    "properties": {
        "clear": {"type": "boolean"}, "question": {"type": "string"},
        "items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["kind", "text", "section", "field", "every_page"],
            "properties": {"kind": {"enum": list(KINDS)}, "text": {"type": "string"},
                           "section": {"type": "string"}, "field": {"type": "string"},
                           "every_page": {"type": "boolean"}}}}}}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_id() -> str:
    return "fb_" + uuid.uuid4().hex[:8]


def log_path(root: Path, slug: str) -> Path:
    return Path(root) / "data" / "pages" / slug / "feedback.jsonl"


def log_line(root: Path, slug: str, who: str, text: str, **extra) -> dict:
    """Append one line to the page's feedback log. who = user | agent."""
    row = {"id": _new_id(), "at": _now(), "who": who, "text": text, **extra}
    path = log_path(root, slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def _clean(text) -> str:
    return " ".join(str(text or "").split())[:MAX_LEN]


def check_items(raw, said: str, sections: list[dict], fields: dict) -> list[dict]:
    """The model's items after code's own checks: known kind, section and field only; a value
    that reads like a fact (digit, €, %) makes the item a fact request; a rule word in what
    the user said marks it every_page."""
    keys = {s["key"] for s in sections}
    rule = bool(RULE_WORDS.search(said or ""))
    out = []
    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict) or it.get("kind") not in KINDS:
            continue
        text = _clean(it.get("text"))
        if not text:
            continue
        kind = it["kind"]
        if kind != "fact" and _MONEY.search(text):
            kind = "fact"                     # a price or share is never a wish (code decides)
        # any other number ("two paragraphs") goes to add_instruction, which refuses it and
        # says why: the user sees it in the summary, nothing is dropped silently
        out.append({"kind": kind, "text": text,
                    "section": it.get("section") if it.get("section") in keys else "",
                    "field": it.get("field") if it.get("field") in fields else "",
                    "every_page": kind != "fact" and (bool(it.get("every_page")) or rule)})
    return out


def plan_text(items: list[dict], sections: list[dict], fields: dict, scope: str | None) -> str:
    """What the agent will do, one line each."""
    heads = {s["key"]: s.get("heading") or s["key"] for s in sections}
    lines = []
    for it in items:
        where = f" ({heads[it['section']]})" if it["section"] else ""
        if it["kind"] == "fact" and it["field"]:
            lines.append(f"- Fact{where}: {fields[it['field']]}. The agents look for it on the "
                         "allowed sources before writing. If no source states it, you get a "
                         "card to answer it. No value goes on the page without a fact.")
        elif it["kind"] == "fact":
            lines.append(f"- Fact{where}: “{it['text']}”. Not saved: facts come only from "
                         "sources. Say which fact it is (e.g. the price) and the agents look "
                         "for it.")
        elif it["every_page"] and scope == "every":
            target = "page blueprint" if it["kind"] in ("structure", "missing_content") else "style guide"
            lines.append(f"- Rule for every page: “{it['text']}”. Saved as a proposal for the "
                         f"{target}, for review. Not applied until it is approved.")
        else:
            lines.append(f"- {KIND_LABEL[it['kind']]}{where}: tell the writer “{it['text']}”. "
                         "The page is rebuilt and every check runs again.")
    return "Here's what I'll do:\n" + "\n".join(lines)


class FeedbackChat:
    def __init__(self, root: Path, slug: str, name: str, runner, model: str,
                 sections: list[dict], fields: dict):
        self.root, self.slug, self.name = Path(root), slug, name
        self.runner, self.model = runner, model
        self.sections, self.fields = list(sections), dict(fields)
        self.history: list[tuple[str, str]] = []
        self.items: list[dict] = []
        self.asked = False                  # asked back once already: never again
        self.scope: str | None = None       # "page" | "every", for every_page items
        self.start = 0                      # history index where the current request began

    def _say(self, reply: str, **extra) -> str:
        self.history.append(("agent", reply))
        log_line(self.root, self.slug, "agent", reply, **extra)
        return reply

    def _prompt(self) -> str:
        secs = "; ".join(f"{s['key']} ({s.get('heading') or 'no heading'})" for s in self.sections)
        flds = "; ".join(f"{k} ({v})" for k, v in self.fields.items())
        talk = "\n".join(f"{'User' if w == 'user' else 'You'}: {t}" for w, t in self.history)
        return (f"Page: overview page of {self.name}\nSection keys: {secs}\nFact fields: {flds}\n"
                f"Asked back already: {'yes, do not ask again' if self.asked else 'no'}\n"
                f"Conversation:\n{talk}")

    def say(self, text: str) -> str:
        text = _clean(text)
        self.history.append(("user", text))
        log_line(self.root, self.slug, "user", text)
        try:
            out = self.runner(system=SYSTEM, user=self._prompt(), schema=SCHEMA, model=self.model)
        except Exception:                       # the model being down never changes anything
            self.items = []
            return self._say("I couldn't reach the model just now. Nothing was saved; please "
                             "try again.")
        out = out if isinstance(out, dict) else {}
        # only this request's lines: a rule word from an applied request never carries over
        said = " ".join(t for w, t in self.history[self.start:] if w == "user")
        items = check_items(out.get("items"), said, self.sections, self.fields)
        if not out.get("clear", True) and not self.asked:
            self.asked, self.items = True, []
            return self._say(_clean(out.get("question")) or "Which section, and what should change?")
        if not items:
            self.items = []
            return self._say("I couldn't turn that into a change. Say which part of the page "
                             "and what should be different.")
        self.items, self.scope = items, None
        reply = plan_text(items, self.sections, self.fields, None)
        if self.needs_scope():
            reply += "\n\nThis sounds like a rule. " + SCOPE_QUESTION
        return self._say(reply, plan=items)

    def needs_scope(self) -> bool:
        return any(i["every_page"] for i in self.items) and self.scope is None

    def set_scope(self, scope: str) -> str:
        if scope not in ("page", "every"):
            raise ValueError("scope is 'page' or 'every'")
        self.history.append(("user", "Only this page" if scope == "page" else "Every page"))
        log_line(self.root, self.slug, "user", self.history[-1][1], scope=scope)
        self.scope = scope
        return self._say(plan_text(self.items, self.sections, self.fields, scope),
                         plan=self.items, scope=scope)

    def done(self, line: str) -> None:
        """After "Improve the page": the next message starts a new request."""
        self.history.append(("agent", line))
        self.items, self.asked, self.scope = [], False, None
        self.start = len(self.history)

    def ready(self) -> bool:
        return bool(self.items) and not self.needs_scope() and any(
            i["kind"] != "fact" or i["field"] for i in self.items)


def apply(root: Path, slug: str, items: list[dict], scope: str | None, *, role: str) -> dict:
    """Save what the user confirmed. Returns what went where; nothing is applied silently."""
    import yaml
    from app import briefs
    from pipeline.decisions import append_decision
    root = Path(root)
    roles = briefs.load_roles(root / "config" / "briefs.yaml")
    fact_fields = read_yaml(root / "config" / "fact_fields.yaml") or {}
    out: dict = {"wishes": [], "facts": [], "proposals": [], "refused": []}
    for it in items:
        fid = _new_id()
        if it["kind"] == "fact":
            if not it.get("field"):
                out["refused"].append({"text": it["text"], "why": "a fact without a known field"})
                continue
            log_line(root, slug, "agent", it["text"], kind="fact_request", field=it["field"],
                     feedback_id=fid)
            append_decision(root / "data" / "decisions", slug, step="facts",
                            subject=f"field:{it['field']}", action="request_fact",
                            reason=it["text"], who="user", evidence={"feedback_id": fid})
            out["facts"].append({"field": it["field"], "text": it["text"], "feedback_id": fid})
        elif it.get("every_page") and scope == "every":
            target = "page_blueprint" if it["kind"] in ("structure", "missing_content") else "style_guide"
            row = {"id": fid, "at": _now(), "text": it["text"], "target": target,
                   "kind": it["kind"], "from_page": slug, "status": "proposed",
                   "proposed_by": "user"}
            path = root / "data" / "rule_proposals.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            append_decision(root / "data" / "decisions", slug, step="define",
                            subject=f"rule:{target}", action="propose_rule", reason=it["text"],
                            who="user", evidence={"proposal_id": fid, "target": target})
            out["proposals"].append(row)
        else:
            try:
                briefs.add_instruction(root, slug, it["text"], it.get("section") or "", role,
                                       roles, fact_fields, request_id=f"{slug}__overview",
                                       feedback_id=fid)
            except ValueError as err:
                out["refused"].append({"text": it["text"], "why": str(err)})
                continue
            out["wishes"].append({"text": it["text"], "section": it.get("section") or "",
                                  "feedback_id": fid})
    log_line(root, slug, "agent", summary(out), kind="applied",
             ids=[x.get("feedback_id") or x.get("id") for k in ("wishes", "facts", "proposals")
                  for x in out[k]])
    return out


def summary(out: dict) -> str:
    parts = []
    if out["wishes"]:
        parts.append(f"{len(out['wishes'])} wish(es) saved for the writer")
    if out["facts"]:
        parts.append("facts to research: " + ", ".join(f["field"] for f in out["facts"]))
    if out["proposals"]:
        parts.append(f"{len(out['proposals'])} rule proposal(s) saved for review")
    if out["refused"]:
        parts.append("not saved: " + "; ".join(f"“{r['text']}” ({r['why']})" for r in out["refused"]))
    return ("Saved: " + "; ".join(parts) + ".") if parts else "Nothing to save."
