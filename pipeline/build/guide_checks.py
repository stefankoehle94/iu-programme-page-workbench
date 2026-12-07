"""Guideline update A–E checks (the user, 2026-12-04: "Yes, send all"; proposal
docs/reviews/2026-12-04_guideline-update-proposal.md; plan
docs/superpowers/plans/2026-12-04-guideline-update.md). Lists and limits live in config
(build.yaml `guide`, text_rules.yaml `vague_filler` / `tradeoff_words`), so they change without
code. Code-built parts (stand line, finder, form, cue, cards, CTAs) are checked on the rendered
page: a fail there is a pipeline bug. Copy rules (C5, C6, C7, C9) are the writer's.

Control's call 2026-12-04 (two approved rules reconciled): C5 lets the lead sentence repeat ONE
value of its own section's table/block (fact_once allows exactly that); C6 counts a code-built
table/block as the section's hard fact and applies to prose paragraphs of the sections in
config guide.density_sections only.
"""
from __future__ import annotations

import re
from functools import lru_cache

from bs4 import BeautifulSoup

from pipeline.checks.text import CheckResult, not_run

MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
          "Oktober", "November", "Dezember"]
STAND = "Stand der Angaben"


def _ok(name, issues, checked, **input_) -> CheckResult:
    return CheckResult(name, "gate", not issues, None, issues, checked=checked, input=dict(input_))


def _nr(name, why) -> CheckResult:
    return not_run(name, "gate", why, {})


@lru_cache(maxsize=8)
def _soup(html):
    """Parsed once per page (14 checks read the same html); never changed by a check."""
    return BeautifulSoup(html or "", "html.parser")


from pipeline.build.faq import norm as _norm   # one whitespace normaliser (audit 2026-12-05)


def _guide(cfg) -> dict:
    return (cfg or {}).get("guide") or {}


def _sections(page):
    return [s for s in page.get("sections") or [] if isinstance(s, dict)]


# ---------- S3: "Stand der Angaben" ----------

def fact_date(fact: dict) -> str | None:
    """The day a fact's source was last read (YYYY-MM-DD), or None."""
    d = ((fact or {}).get("source") or {}).get("retrieved_at") or (fact or {}).get("retrieved_at")
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(d or ""))
    return m.group(0) if m else None


def stand_text(dates, institution: str) -> str | None:
    days = sorted(d for d in dates if d)
    if not days or not institution:
        return None
    y, m = int(days[-1][:4]), int(days[-1][5:7])
    return f"{STAND}: {MONTHS[m - 1]} {y} · {institution}"


def cited_ids(html: str) -> set:
    return {i for v in re.findall(r'data-fact-ids="([^"]*)"', html or "") for i in v.split()}


def check_stand_line(html: str, facts_by_id: dict, cfg: dict) -> CheckResult:
    name = "stand_line"
    inst = ((cfg or {}).get("institution") or {}).get("name") or ""
    want = stand_text([fact_date(facts_by_id.get(i)) for i in cited_ids(html) if i in (facts_by_id or {})], inst)
    if want is None:
        return _nr(name, "no fact cited on the page carries a check date (source.retrieved_at)")
    lines = [_norm(el.get_text(" ")) for el in _soup(html).find_all(attrs={"data-stand": True})]
    issues = []
    if len(lines) != 1:
        issues.append(f"found {len(lines)} „{STAND}“ lines, need exactly 1")
    elif lines[0] != want:
        issues.append(f"the line says „{lines[0]}“, need „{want}“ (newest check date of the cited facts, "
                      "publisher IU, no person names)")
    return _ok(name, issues, "one Stand line from the newest fact check date, publisher IU")


# ---------- S6: finder facts as text too ----------

def check_finder_text(html: str) -> CheckResult:
    name = "finder_text"
    s = _soup(html)
    finder = s.find(attrs={"data-interactive": True})
    if finder is None:
        return _nr(name, "the page has no finder or calculator")
    inside = {i for el in finder.find_all(attrs={"data-fact-ids": True}) for i in el["data-fact-ids"].split()}
    if not inside:
        return _nr(name, "the finder cites no facts")
    outside = {i for el in s.find_all(attrs={"data-fact-ids": True})
               if el is not finder and not any(p is finder for p in el.parents)
               for i in el["data-fact-ids"].split()}
    missing = sorted(inside - outside)
    return _ok(name, [f"{i}: shown only inside the finder; it must also be page text" for i in missing],
               "every fact the finder uses also shows outside it", finder_facts=len(inside))


# ---------- U1: lead form ----------

def check_lead_form(html: str, cfg: dict) -> CheckResult:
    name = "lead_form"
    s = _soup(html)
    form = s.find("form", attrs={"data-lead": True})
    if form is None:
        return _nr(name, "the page has no lead form")
    most = int(_guide(cfg).get("lead_max_required", 4))
    req = [i for i in form.find_all(["input", "select", "textarea"]) if i.has_attr("required")]
    issues = []
    if len(req) > most:
        issues.append(f"{len(req)} required fields, at most {most} "
                      f"({', '.join(i.get('name') or '?' for i in req)})")
    email = form.find(attrs={"name": "email"})
    if email is None or email.get("type") != "email" or not email.has_attr("required"):
        issues.append("the email field needs type=email and required")
    for n in ("first_name", "last_name"):
        f = form.find(attrs={"name": n})
        if f is None or not f.has_attr("required"):
            issues.append(f"{n} needs required")
    if form.get("data-inline-validation") != "blur":
        issues.append("inline validation must start when a field is left (blur), not while typing")
    for i in req:
        if i.get("type") != "checkbox" and not form.find(attrs={"data-error-for": i.get("name")}):
            issues.append(f"{i.get('name')}: no inline error message slot")
    css = " ".join(st.get_text() for st in s.find_all("style"))
    for rule in re.findall(r"\.lead(?![\w-])[^{,]*\{([^}]*)\}", css):
        m = re.search(r"grid-template-columns\s*:\s*([^;]+)", rule)
        if m and len(m.group(1).split()) > 1:
            issues.append(f"the form is not one column (grid-template-columns: {m.group(1).strip()})")
    return _ok(name, issues, f"≤ {most} required fields, type=email, one column, validation on leaving a field",
               required=len(req))


# ---------- U3: deciding answers never collapsed ----------

def check_deciding_open(html: str, cfg: dict) -> CheckResult:
    name = "deciding_open"
    keys = _guide(cfg).get("deciding_sections") or []
    s = _soup(html)
    secs = [x for x in s.find_all("section", attrs={"data-section": True}) if x["data-section"] in keys]
    if not keys or not secs:
        return _nr(name, "no deciding section on the page (config guide.deciding_sections)")
    issues = [f"{sec['data-section']}: a collapsed <details> hides a deciding answer"
              for sec in secs for d in sec.find_all("details")
              if not d.has_attr("open") and not d.has_attr("data-extra")]
    return _ok(name, issues, f"{len(secs)} deciding sections: nothing collapsed except extra detail")


# ---------- U4: the page shows it continues ----------

def check_continue_cue(html: str) -> CheckResult:
    name = "continue_cue"
    s = _soup(html)
    hero = s.find("section", attrs={"data-section": "hero"})
    if hero is None:
        return _nr(name, "the page has no hero")
    issues = []
    nxt = hero.find_next_sibling()
    # the nav links the sections that have a heading: the cue points at the first of those
    nexts = [x["data-section"] for x in s.find_all("section", attrs={"data-section": True})
             if x["data-section"] != "hero" and x.find("h2")]
    if nxt is None or not nxt.has_attr("data-continue-cue"):
        issues.append("no cue right after the hero (the next section's link must follow it)")
    elif nexts and not nxt.find("a", href="#" + nexts[0]):
        issues.append(f"the cue after the hero doesn't link to the next section ({nexts[0]})")
    css = " ".join(st.get_text() for st in s.find_all("style"))
    for rule in re.findall(r"\.hero(?![\w-])[^{]*\{([^}]*)\}", css):
        if re.search(r"(?:min-)?height\s*:\s*100(?:d|s|l)?vh", rule):
            issues.append("the hero fills the whole screen (100vh): nothing shows that the page continues")
    return _ok(name, issues, "a cue to the next section right after the hero; hero below full height")


# ---------- D3: models with equal weight ----------

def check_model_equal_weight(html: str, cfg: dict) -> CheckResult:
    name = "model_equal_weight"
    s = _soup(html)
    box = s.find(attrs={"data-model-cards": True})
    cards = box.find_all("li", recursive=False) if box else []
    if not cards:
        return _nr(name, "the page has no model cards")
    issues = []
    badges = [b for b in _guide(cfg).get("badge_words") or []]
    low = {b.lower(): b for b in badges}
    for c in cards:
        # a badge is a label of its own (a short text piece or a .badge element), not a word in
        # the card's sentences („Top" in „Top-Arbeitgeber" stays allowed)
        pieces = [_norm(t).lower().strip(" !:·-") for t in c.find_all(string=True)]
        found = sorted({low[p] for p in pieces if p in low})
        found += ["badge"] * bool(c.select('[class*="badge"]'))
        for b in found:
            issues.append(f"{c.get('data-model')}: badge „{b}“ gives one model more weight")
    if len({" ".join(sorted(c.get("class") or [])) for c in cards}) > 1:
        issues.append("the model cards don't share one style")
    links = [a for c in cards for a in c.find_all("a")]
    if len({" ".join(sorted(a.get("class") or [])) for a in links}) > 1:
        issues.append("the model links don't share one style")
    return _ok(name, issues, f"{len(cards)} model cards: same style, no badge")


# ---------- D7 / K4: sticky bars ----------

def _one_consent_bar(s) -> bool:
    """`.consent-bar` is exempt only when no element has it (static page: the rule is idle) or as
    the one `#consent` element holding the two consent buttons."""
    bars = s.select(".consent-bar")
    return not bars or (len(bars) == 1 and bars[0].get("id") == "consent"
            and {b.get("data-consent") for b in bars[0].select("button[data-consent]")} == {"ja", "nein"})


def check_sticky_bars(html: str, cfg: dict) -> CheckResult:
    name = "sticky_bars"
    s = _soup(html)
    css = " ".join(st.get_text() for st in s.find_all("style"))
    if not css:
        return _nr(name, "the page has no styles to check")
    most = int(_guide(cfg).get("max_sticky_bars", 1))
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)       # comments are not selectors
    # one pass over the innermost rules (a selector, then its body): linear, no backtracking.
    # The consent bar (personalisation spec 6.2) is the one exempt bar: it is a notice the visitor
    # answers away, not a bar that stays while scrolling.
    sel = {_norm(m.group(1)) for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css)
           if re.search(r"position\s*:\s*(?:sticky|fixed)", m.group(2))}
    sel -= {".consent-bar"} if _one_consent_bar(s) else set()
    issues = []
    if len(sel) > most:
        issues.append(f"{len(sel)} sticky or fixed bars ({', '.join(sorted(sel))}), at most {most}")
    if s.find(attrs={"data-sticky-cta": True}) and not ((cfg or {}).get("cta") or {}).get("sticky_bar"):
        issues.append("a sticky CTA bar is on the page, but config cta.sticky_bar is off (an A/B idea, not a default)")
    return _ok(name, issues, f"at most {most} sticky bar; the CTA bar only behind cta.sticky_bar")


# ---------- D10: finder ----------

def check_finder_rules(html: str, cfg: dict) -> CheckResult:
    name = "finder_rules"
    f = _soup(html).find(attrs={"data-interactive": "finder"})
    if f is None:
        return _nr(name, "the page has no finder")
    most = int(_guide(cfg).get("finder_max_questions", 4))
    qs = f.find_all("fieldset")
    issues = []
    if len(qs) > most:
        issues.append(f"{len(qs)} questions, at most {most}")
    if not f.find(attrs={"data-finder-result": True}):
        issues.append("no result on the page")
    for i in f.find_all(["input", "textarea", "select"]):
        if i.get("type") in ("email", "text", "tel") or i.name == "textarea" \
                or (i.get("name") or "") in ("email", "first_name", "last_name", "phone", "name"):
            issues.append(f"the finder asks for {i.get('name') or i.get('type')}: never ask a name or email for a result")
    return _ok(name, issues, f"≤ {most} questions, result at once, no personal data")


# ---------- C5, C6: hard facts ----------

def check_hard_fact_first(page: dict, cfg: dict) -> CheckResult:
    name = "hard_fact_first"
    keys = _guide(cfg).get("hard_fact_sections") or []
    secs = [s for s in _sections(page) if s.get("key") in keys and s.get("sentences")]
    if not secs:
        return _nr(name, "no fact section with sentences (config guide.hard_fact_sections)")
    issues = [f"{s['key']}: the first sentence ({s['sentences'][0]['id']}) cites no fact: lead with the hard fact"
              for s in secs if not s["sentences"][0].get("fact_ids")]
    return _ok(name, issues, f"{len(secs)} sections lead with a cited fact")


def paragraphs(sec: dict) -> list[list[dict]]:
    """Rendered paragraphs: the template prints two sentences per <p>; an FAQ answer is one."""
    by_id = {c["id"]: c for c in sec.get("sentences") or []}
    if sec.get("faq"):
        return [[by_id[i] for i in q.get("sentence_ids") or [] if i in by_id] for q in sec["faq"]]
    if sec.get("blocks"):                        # one block per study model, batched per block
        out = []
        for b in sec["blocks"]:
            s = [by_id[i] for i in b.get("sentence_ids") or [] if i in by_id]
            out += [s[i:i + 2] for i in range(0, len(s), 2)]
        return out
    s = sec.get("sentences") or []
    return [s[i:i + 2] for i in range(0, len(s), 2)]


def check_fact_density(page: dict, cfg: dict) -> CheckResult:
    name = "fact_density"
    keys = _guide(cfg).get("density_sections") or []
    secs = [s for s in _sections(page) if s.get("key") in keys and s.get("sentences")]
    if not secs:
        return _nr(name, "no prose section to check (config guide.density_sections)")
    issues, n = [], 0
    for sec in secs:
        for p in paragraphs(sec):
            if not p:
                continue
            n += 1
            if not any(x.get("fact_ids") for x in p):
                issues.append(f"{sec['key']}: the paragraph {', '.join(x['id'] for x in p)} has no hard fact")
    return _ok(name, issues, f"{n} paragraphs, each with at least one cited fact", paragraphs=n)


# ---------- C7, C9: wording ----------

def _texts(page):
    hook = ((page.get("hero") or {}).get("hook") or {}).get("text")
    out = [("hook", hook)] if hook else []
    return out + [(x["id"], x.get("text") or "") for s in _sections(page) for x in s.get("sentences") or []]


def check_vague_filler(page: dict, rules: dict) -> CheckResult:
    name = "vague_filler"
    words = (rules or {}).get("vague_filler") or []
    texts = _texts(page)
    if not words or not texts:
        return _nr(name, "no vague_filler list in config/text_rules.yaml or no text")
    issues = []
    for sid, t in texts:
        for w in words:
            if re.search(rf"(?<!\w){re.escape(w)}", t, re.I):
                issues.append(f"{sid}: vague filler „{w}“: say the fact instead")
    return _ok(name, issues, f"{len(texts)} sentences against {len(words)} filler words")


def check_no_visitor_age(page: dict, html: str) -> CheckResult:
    """No visitor's age anywhere the visitor reads (the user 2026-12-07: "mit 47" in an FAQ
    heading): the rendered page text (hero, headings, answers, FAQ questions) plus every hook
    of every personalised view. One shared pattern: pipeline/personal_age.py."""
    from pipeline.build.basics_checks import hook_entries
    from pipeline.checks.text import _page_texts
    from pipeline.personal_age import find_personal_ages
    name = "no_visitor_age"
    texts = [("page", t) for t in _page_texts(html or "")]
    texts += [(f"hook {n}", str(h.get("text") or "")) for n, h in hook_entries(page or {}).items()]
    for sec in _sections(page or {}):
        texts += [("FAQ question", str(q.get("question") or "")) for q in sec.get("faq") or []]
    texts = [(w, t) for w, t in texts if t.strip()]
    if not texts:
        return _nr(name, "no page text to read")
    issues = []
    for where, t in texts:
        for age in find_personal_ages(t):
            issues.append(f"{where}: the age „{age}“ of a person in „{t[:80]}“: name no age; ask in general")
    return _ok(name, list(dict.fromkeys(issues)), f"{len(texts)} text lines for a person's age")


def check_tradeoff_numbers(page: dict, rules: dict) -> CheckResult:
    name = "tradeoff_numbers"
    words = (rules or {}).get("tradeoff_words") or []
    hits = [(sid, t) for sid, t in _texts(page)
            if any(re.search(rf"(?<!\w){re.escape(w)}", t, re.I) for w in words)]
    if not words or not hits:
        return _nr(name, "no trade-off word on the page")
    issues = [f"{sid}: „{t}“ says a trade-off without a number (hours, months, euros)"
              for sid, t in hits if not re.search(r"\d", t)]
    return _ok(name, issues, f"{len(hits)} trade-off sentences carry a number")


# ---------- C8: hook and chips together ----------

def check_hook_chips(html: str) -> CheckResult:
    name = "hook_chips"
    hooks = _soup(html).find_all(attrs={"data-hook": True})
    if not hooks:
        return _nr(name, "the hero has no hook line")
    hook = hooks[0]
    nxt = hook.find_next_sibling()
    ok = nxt is not None and nxt.has_attr("data-chips") and nxt.find("li")
    issues = [] if ok else ["the hook stands alone: the chips must follow it directly"]
    if len(hooks) > 1:                 # a view shows exactly one hook (personalisation, spec 6.5)
        issues.append("two hook lines are visible at once")
    return _ok(name, issues, "the hook line with the chips under it, and only one hook line")


# ---------- E, K1–K3: buttons in their roles ----------

def check_cta_roles(html: str) -> CheckResult:
    name = "cta_roles"
    s = _soup(html)
    btns = [a for a in s.find_all(["a", "button"])
            if a.has_attr("data-cta") or "cta" in (a.get("class") or [])]
    if not btns:
        return _nr(name, "the page has no buttons")
    issues = []
    for b in btns:
        role, cls = b.get("data-cta"), b.get("class") or []
        label = _norm(b.get_text(" "))
        if role not in ("primary", "secondary"):
            issues.append(f"„{label}“: a third button type ({role or 'unmarked'}); only primary and secondary")
        if role == "secondary" and "cta-secondary" not in cls:
            issues.append(f"„{label}“: the secondary button must be the outline style")
        if role == "primary" and "cta-secondary" in cls:
            issues.append(f"„{label}“: the primary button must be filled")
        for area in ("data-model-cards", "data-interactive", "data-contact"):
            if b.find_parent(attrs={area: True}):
                issues.append(f"„{label}“: no button inside {area[5:]}: use a text link or the form")
    for parent in {id(b.parent): b.parent for b in btns}.values():
        filled = [b for b in parent.find_all(["a", "button"], recursive=False) if b.get("data-cta") == "primary"]
        if len(filled) > 1:
            issues.append("two filled buttons side by side")
    return _ok(name, issues, f"{len(btns)} buttons: primary filled, secondary outline, none in cards/finder/contact")
