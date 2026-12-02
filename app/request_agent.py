"""Request chat (Part 1 step 6, approved by the user via Control 2026-12-02; Sonnet per
config/models.yaml `request_agent`). It asks new or improve, finds the page by URL or search
(never a pre-listed set), the page type, the parent or a new programme, the goal, audience and
market; it infers what it can from what the user writes, proposes the defaults of
config/page_types.yaml, and saves only after the user confirms the summary.

The model only fills request fields. It never supplies facts: unknown fields are dropped, and
every value must be in config/page_types.yaml `inputs`.

  missing(state, page_types)                -> fields still to ask, in order
  apply_updates(state, updates, pt, rows)   -> (new state, notes for values refused)
  search_pages(rows, query)                 -> pages matching a URL or words; empty query = none
  summary(state, pt, rows)                  -> the plain confirmation text
  ready_to_save(state, pt, confirmed)       -> True only with everything + the user's yes
  Chat(pt, rows, runner, model).say(text)   -> next question / summary
"""
from __future__ import annotations

import copy

ASK_NEW = ["page_type", "label", "parent", "goal", "audience_intent", "market"]
ASK_IMPROVE = ["page", "goal"]
LISTED = ["page_type", "audience_intent", "market", "language", "journey_stage",
          "entry_channel", "length", "personalisation", "images"]   # values from `inputs`
FREE = ["goal"]       # improve: the change in the user's words; new: an `inputs.goal` value
LABEL = {"page_type": "Page type", "goal": "Goal", "audience_intent": "Audience",
         "market": "Market", "language": "Language", "journey_stage": "Journey stage",
         "entry_channel": "Entry channel", "length": "Length",
         "personalisation": "Personalisation", "images": "Images"}

SCHEMA = {"type": "object", "properties": {
    "updates": {"type": "object"}, "question": {"type": "string"}},
    "required": ["updates", "question"]}

SYSTEM = (
    "You help the user ask for a new web page or an improvement to an existing one. Read the "
    "user's message and return only request fields in `updates`: mode (new|improve), "
    "page_query (words or URL of an existing page), page_type, label (the new page's name, "
    "e.g. 'Teilzeit'), parent (an existing page id), "
    "new_programme {name, degree}, goal, audience_intent, market, language, journey_stage, "
    "entry_channel, length, personalisation, images. Use only the allowed values given. "
    "For mode improve, goal is the change the user asks for, in the user's own words (free "
    "text, not one of the allowed goal values). "
    "Never add facts about the programme (prices, durations, recognition): the pipeline finds "
    "those in sources. Leave out anything the user didn't say or clearly imply. In `question`, "
    "ask for the one most important thing still missing, in the user's language, briefly.")


def missing(state: dict, pt: dict) -> list[str]:
    mode = state.get("mode")
    if mode not in ("new", "improve"):
        return ["mode"]
    order = ASK_IMPROVE if mode == "improve" else ASK_NEW
    return [f for f in order if not state.get(f)]


def search_pages(rows: list[dict], query: str) -> list[dict]:
    q = (query or "").strip().lower()
    if not q:
        return []
    if q.startswith("http"):
        norm = q.rstrip("/")
        return [r for r in rows if str(r.get("url") or "").lower().rstrip("/") == norm]
    words = q.split()
    return [r for r in rows if all(w in f"{r['label']} {r['programme_name']} {r['page_type']}".lower()
                                   for w in words)]


def apply_updates(state: dict, updates: dict, pt: dict, rows: list[dict]) -> tuple[dict, list[str]]:
    st, notes = copy.deepcopy(state), []
    allowed = pt.get("inputs") or {}
    ids = {r["page_id"] for r in rows}
    if not isinstance(updates, dict):
        return st, ["I couldn't read that; could you say it again?"]
    if updates.get("mode") in ("new", "improve"):
        st["mode"] = updates["mode"]
    for f in LISTED:
        if f in updates and updates[f] not in (None, ""):
            v = updates[f]
            if v in (allowed.get(f) or []):
                st[f] = v
            else:
                notes.append(f"“{v}” isn't a {LABEL[f].lower()} I can use. "
                             f"Choose one of: {', '.join(map(str, allowed.get(f) or []))}.")
    if updates.get("goal"):
        g = updates["goal"]
        if st.get("mode") == "new" and g not in (allowed.get("goal") or []):
            notes.append(f"“{g}” isn't a goal I can use. Choose one of: "
                         f"{', '.join(allowed.get('goal') or [])}.")
        else:
            st["goal"] = str(g)
    if updates.get("label"):
        lab = " ".join(str(updates["label"]).split())[:80]
        if segment(lab):
            st["label"] = lab
        else:
            notes.append("That name has no letters I can use for the page address. Another name?")
    if updates.get("parent"):
        if updates["parent"] in ids:
            st["parent"] = updates["parent"]
        else:
            notes.append("I can't find that parent page. Which existing page should the new "
                         "one sit under, or is it a new programme?")
    np = updates.get("new_programme")
    if isinstance(np, dict) and np:
        if np.get("name") and np.get("degree"):
            st["parent"] = {"new_programme": {"name": str(np["name"]), "degree": str(np["degree"])}}
        else:
            notes.append("For a new programme I need its name and its degree (e.g. B.Sc.).")
    if updates.get("page"):
        if updates["page"] in ids:
            st["page"] = updates["page"]
    elif updates.get("page_query"):
        hits = search_pages(rows, str(updates["page_query"]))
        if len(hits) == 1:
            st["page"] = hits[0]["page_id"]
        elif hits:
            notes.append("I found several pages: " + "; ".join(
                f"{h['programme_name']} · {h['label']}" for h in hits[:6]) + ". Which one?")
        else:
            notes.append("I found no page for that. Paste its iu.de address or name it differently.")
    return st, notes


def _page_name(pid, rows) -> str:
    r = next((x for x in rows if x["page_id"] == pid), None)
    return f"{r['programme_name']} · {r['label']}" if r else str(pid)


def summary(state: dict, pt: dict, rows: list[dict]) -> str:
    defaults = pt.get("request_defaults") or {}
    lines = []
    if state.get("mode") == "improve":
        lines.append(f"Improve: {_page_name(state.get('page'), rows)}")
        lines.append(f"Change: {state.get('goal', '—')}")
    else:
        par = state.get("parent")
        where = (f"in a new programme {par['new_programme']['name']} ({par['new_programme']['degree']})"
                 if isinstance(par, dict) else f"under {_page_name(par, rows)}")
        lines.append(f"New {str(state.get('page_type', 'page')).replace('_', ' ')} "
                     f"“{state.get('label', '—')}” {where}")
        lines.append(f"Goal: {state.get('goal', '—')}")
        for f in ["audience_intent", "market", "language"]:
            if state.get(f):
                lines.append(f"{LABEL[f]}: {state[f]}")
            elif f in defaults:
                lines.append(f"{LABEL[f]}: {defaults[f]} (proposed default)")
    lines.append("Facts come only from the sources; this request adds none.")
    return "\n".join(lines)


def ready_to_save(state: dict, pt: dict, confirmed: bool) -> bool:
    return bool(confirmed) and not missing(state, pt)


QUESTIONS = {"mode": "Do you want a new page, or to improve an existing one?",
             "page": "Which page? Paste its iu.de address or name it.",
             "page_type": "What kind of page: programme overview, study model, or a sub-page?",
             "label": "What should the new page be called?",
             "parent": "Under which existing page should it sit, or is it a new programme?",
             "goal": "What should the page achieve, or what should change?",
             "audience_intent": "Who is it mainly for?",
             "market": "For which market (DE, AT, CH, international)?"}


class Chat:
    def __init__(self, pt: dict, rows: list[dict], runner, model: str):
        self.pt, self.rows, self.runner, self.model = pt, rows, runner, model
        self.state: dict = {}
        self.history: list[tuple[str, str]] = []

    def say(self, text: str) -> str:
        user = (f"Allowed values: {self.pt.get('inputs')}\nKnown so far: {self.state}\n"
                f"Still missing: {missing(self.state, self.pt)}\nUser: {text}")
        try:
            out = self.runner(system=SYSTEM, user=user, schema=SCHEMA, model=self.model)
        except Exception:                       # the model being down never saves anything
            reply = "I couldn't reach the model just now. Nothing was saved; please try again."
            self.history.append((text, reply))
            return reply
        had_page = self.state.get("mode") == "improve" and self.state.get("page")
        self.state, notes = apply_updates(self.state, (out or {}).get("updates") or {},
                                          self.pt, self.rows)
        if had_page and not self.state.get("goal") and not notes:
            self.state["goal"] = text.strip()[:300]   # page known: the sentence is the change
        left = missing(self.state, self.pt)
        if notes:
            reply = " ".join(notes)
        elif left:
            reply = (out or {}).get("question") or QUESTIONS.get(left[0], "")
        else:
            reply = "Here is what I understood:\n" + summary(self.state, self.pt, self.rows) + \
                    "\nIs that right?"
        self.history.append((text, reply))
        return reply


def preset(ask: str | None, pid: str | None, programme: str | None, parent: str | None,
           rows: list[dict]) -> dict:
    """The chat's starting state from where the user clicked (tree '+ Add …', page 'Improve').
    Unknown ids preselect nothing."""
    ids = {r["page_id"] for r in rows}
    if ask == "improve":
        return {"mode": "improve", **({"page": pid} if pid in ids else {})}
    if ask != "new":
        return {}
    if parent in ids:
        return {"mode": "new", "parent": parent}
    top = next((r["page_id"] for r in rows if r["programme"] == programme
                and r["page_type"] == "overview"), None)
    return {"mode": "new", **({"parent": top} if top else {})}


_UMLAUT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "ae", "Ö": "oe", "Ü": "ue"})


def segment(label: str) -> str:
    """The page's URL segment from its name: lowercase a-z, 0-9, single hyphens."""
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", str(label or "").translate(_UMLAUT))
    t = t.encode("ascii", "ignore").decode().lower()
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", t)).strip("-")


REQUEST_KEYS = ["goal", "market", "language", "audience_intent", "journey_stage",
                "entry_channel", "length", "personalisation", "images"]


def save_new(state: dict, pt: dict, add_page, root) -> dict:
    """Save a confirmed new page through the Page builder's registry (add_page). A new
    programme isn't saved here: it starts from the programme form, then the registry syncs."""
    if missing(state, pt) or state.get("mode") != "new":
        raise ValueError("the request isn't complete yet")
    if isinstance(state.get("parent"), dict):
        raise ValueError("New programme: add it with the programme form first, then add its pages")
    seg = segment(state["label"])
    if not seg:
        raise ValueError("the page name has no usable letters")
    overrides = {k: state[k] for k in REQUEST_KEYS if state.get(k)}
    model = state["label"] if state["page_type"] == "study_model" else None
    return add_page(state["parent"], state["page_type"], seg, model=model, label=state["label"],
                    reason="added in the request chat", who="user", root=root, **overrides)
