"""Checks for the overview page basics (spec docs/superpowers/specs/2026-12-04-overview-page-basics-design.md
§7; the user approved 2026-12-04). Each one is not_run when its input is missing, never a pass.

fact_once         R1: a fact is cited by prose in one section only (FAQ excepted: a different
                  job, visitors jump to it). Code summaries (hero chips, tables, proof strip) are
                  exempt (§10a.5), but a sentence must not repeat a value its own section's table
                  already shows.
hook_framing      R2: the hero's hook line is framing: no digit, no fact id, no claim word.
faq_answer_first  R5: a yes/no FAQ question is answered with „Ja" or „Nein" first.
no_risk_stats     R7: no automation-risk statistic on an overview page: a fact of a
                  no_risk_stats_fields field, or a career_* fact whose quote says it
                  (no_risk_stats_words; today the IAB number sits in career_future).
"""
from __future__ import annotations

import re

from pipeline.build.gates import not_run
from pipeline.checks.text import CheckResult

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
SKIP_ONCE = {"faq"}


def _sections(page: dict) -> list[dict]:
    return page.get("sections") or []


def check_fact_once(page: dict) -> CheckResult:
    secs = [s for s in _sections(page) if s.get("sentences")]
    if not secs:
        return not_run("fact_once", "gate", "the page has no sentences")
    where: dict[str, list[str]] = {}
    issues = []
    for sec in secs:
        if sec["key"] in SKIP_ONCE:
            continue
        table_values = {r.get("fact_id"): str(r.get("value") or "") for r in sec.get("table") or []}
        for k, s in enumerate(sec["sentences"]):
            repeats = []
            for fid in s.get("fact_ids") or []:
                where.setdefault(fid, [])
                if sec["key"] not in where[fid]:
                    where[fid].append(sec["key"])
                shown = table_values.get(fid)
                nums = set(NUMBER.findall(shown or ""))
                if nums and nums <= set(NUMBER.findall(s.get("text") or "")):   # the whole value again
                    repeats.append((fid, shown))
            # C5 (Control's call 2026-12-04): the lead sentence may repeat exactly ONE value of
            # its own section's table, the most decisive one; any further repeat fails
            allowed = 1 if k == 0 else 0
            for fid, shown in repeats[allowed:]:
                issues.append(f"{s['id']}: repeats the table's value „{shown}“ ({fid}) in "
                              f"{sec['key']}: say the trade-off, not the number again"
                              + (" (the lead sentence may repeat one value only)" if k == 0 else ""))
    issues += [f"{fid} is said in {len(keys)} sections ({', '.join(keys)}): say it once"
               for fid, keys in where.items() if len(keys) > 1]
    return CheckResult("fact_once", "gate", not issues, None, issues,
                       checked=f"{len(where)} cited facts across {len(secs)} sections")


def hook_entries(page: dict) -> dict[str, dict]:
    """Every hook on the page by interest: the hero hook as `default`, then the variants
    block's alternatives (spec §6.3). Each entry has `text` and maybe `fact_ids`."""
    hook = ((page.get("hero") or {}).get("hook") or {})
    out = {"default": hook} if str(hook.get("text") or "").strip() else {}
    alts = (((page.get("variants") or {}).get("slots") or {}).get("hero_hook") or {}) \
        .get("alternatives") or {}
    for name, alt in alts.items():
        if name != "default" and isinstance(alt, dict) and str(alt.get("text") or "").strip():
            out[name] = alt
    return out


def check_hook_framing(page: dict, cfg: dict) -> CheckResult:
    entries = hook_entries(page)
    if not entries:
        return not_run("hook_framing", "gate", "the hero has no hook line")
    issues = []
    for name, hook in entries.items():
        text = str(hook.get("text") or "").strip()
        if re.search(r"\d", text):
            issues.append(f"hook {name}: the hook has a digit (a number is a fact, not framing): „{text}“")
        if hook.get("fact_ids"):
            issues.append(f"hook {name}: the hook cites facts ({', '.join(hook['fact_ids'])}): it must be framing")
        low = text.lower()
        words = [w for w in cfg.get("hook_claim_words") or [] if w.lower() in low]
        if words:
            issues.append(f"hook {name}: the hook makes a claim or promise ({', '.join(words)}): „{text}“")
    return CheckResult("hook_framing", "gate", not issues, None, issues,
                       checked=f"{len(entries)} hook line(s)")


def check_faq_answer_first(page: dict, cfg: dict) -> CheckResult:
    items = [(q, sec) for sec in _sections(page) for q in sec.get("faq") or []]
    if not items:
        return not_run("faq_answer_first", "gate", "the page has no FAQ questions")
    openers = {w.lower() for w in cfg.get("faq_yes_no_openers") or []}
    issues, judged = [], 0
    for q, sec in items:
        first_word = (re.findall(r"[\wÄÖÜäöüß]+", q.get("question") or "") or [""])[0].lower()
        if first_word not in openers or re.search(r"\boder\b", q.get("question") or "", re.I):
            continue                                    # a W-question or a choice: not yes/no
        judged += 1
        by_id = {s["id"]: s for s in sec.get("sentences") or []}
        first = next((by_id[i]["text"] for i in q.get("sentence_ids") or [] if i in by_id), "")
        if not re.match(r"\s*(ja|nein)\b", first, re.I):
            issues.append(f"„{q['question']}“ is a yes/no question; its answer must start with "
                          f"Ja or Nein: „{first}“")
    return CheckResult("faq_answer_first", "gate", not issues, None, issues,
                       checked=f"{judged} yes/no question(s) of {len(items)}")


def check_no_risk_stats(page: dict, facts_by_id: dict, cfg: dict) -> CheckResult:
    sents = [s for sec in _sections(page) for s in sec.get("sentences") or []]
    if not sents:
        return not_run("no_risk_stats", "gate", "the page has no sentences")
    fields = set(cfg.get("no_risk_stats_fields") or [])
    words = [w.lower() for w in cfg.get("no_risk_stats_words") or []]
    issues = []
    for s in sents:
        for fid in s.get("fact_ids") or []:
            f = facts_by_id.get(fid) or {}
            quote = str(f.get("quote") or f.get("value") or "").lower()
            if f.get("field") in fields or (str(f.get("field") or "").startswith("career_")
                                            and any(w in quote for w in words)):
                issues.append(f"{s['id']}: an automation-risk statistic ({fid}) has no place on an "
                              f"overview page: „{s['text']}“")
                break
    return CheckResult("no_risk_stats", "gate", not issues, None, issues,
                       checked=f"{len(sents)} sentences")


def is_risk_fact(fact: dict, cfg: dict) -> bool:
    """The same rule for the writer's input: such a fact never reaches the writer."""
    quote = str(fact.get("quote") or fact.get("value") or "").lower()
    return fact.get("field") in set(cfg.get("no_risk_stats_fields") or []) or (
        str(fact.get("field") or "").startswith("career_")
        and any(w.lower() in quote for w in cfg.get("no_risk_stats_words") or []))


def check_layer_cards(page: dict, facts_by_id: dict, cfg: dict) -> CheckResult:
    """R3: every study model (layer) the facts name has a card with a link to its page."""
    from pipeline.build.blocks import layers
    if "model_cards" not in page:
        return not_run("layer_cards", "gate", "the page has no model cards block")
    # only usable facts make a layer: the cards come from them too
    allowed = set(cfg.get("allowed_statuses") or ["approved", "auto_accepted"])
    usable = [f for f in (facts_by_id or {}).values() if f.get("status") in allowed]
    want = layers(usable)
    from pipeline.build.loop import model_links
    links = model_links(usable)
    if not want:
        return not_run("layer_cards", "gate", "no study_models fact names a study model")
    cards = {c.get("model"): c for c in page.get("model_cards") or []}
    issues = [f"study model „{m}“ has no card" for m in want if m not in cards]
    # a link is required where the facts know the model's page (a programme from a brief has
    # none: its card stays without a link, never an invented URL)
    issues += [f"the card for „{m}“ has no link to its page {links[m]}" for m in want
               if m in cards and m in links and not cards[m].get("href")]
    return CheckResult("layer_cards", "gate", not issues, None, issues,
                       checked=f"{len(want)} study model(s), {len(cards)} card(s)")


def check_images_logged(page: dict, facts_by_id: dict, cfg: dict) -> CheckResult:
    """R8: every picture the page uses (page["images"], from the images manifest) has its entry
    in the selection log (why it was chosen)."""
    imgs = page.get("images") or []
    if not imgs:
        return not_run("images_logged", "gate", "the page uses no pictures from the images step")
    issues = [f"picture for {e.get('slot')} has no selection-log entry: {e.get('source_url')}"
              for e in imgs if not e.get("logged")]
    return CheckResult("images_logged", "gate", not issues, None, issues,
                       checked=f"{len(imgs)} picture(s)")


def check_mock_honest(html: str, cfg: dict) -> CheckResult:
    """R6: while the lead adapter is a mock, the page never claims a real transfer."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html or "", "html.parser")
    if not soup.find("form", attrs={"data-lead": True}):
        return not_run("mock_honest", "gate", "the page has no lead form")
    # the form and its note only: an FAQ answer may say „gesendet" about something else
    text = " ".join(" ".join(x.get_text(" ") for x in soup.select("[data-lead], [data-mock-note]")).split()).lower()
    hits = [w for w in cfg.get("mock_honest_words") or [] if w.lower() in text]
    issues = [f"the page says „{w}“ while the form is a test (mock)" for w in hits]
    return CheckResult("mock_honest", "gate", not issues, None, issues, checked="the lead form text")
