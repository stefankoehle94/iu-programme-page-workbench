"""Sticky tone judging (Control 2026-12-04, the user: "why does it take multiple runs to fix tone
& voice"). In the Angewandte Ethik build of 2026-12-03 the judge reread the whole page every round
and found NEW findings in text nobody had touched, so tone never passed.

From round 2 on, a judge tone finding counts only when
- it is on a sentence that changed since the page this round revised (new text gets judged), or
- it breaks a hard rule (config tone_voice.hard_rules: Du/Sie, pressure, promises, sales words),
  which counts anywhere.
A sentence that did not change keeps its earlier verdict: a finding it had is carried (still
open) even when the judge is silent about it; a finding it didn't have is not added now.
Sentences are matched by their text (ids are renumbered every round), so a moved sentence is
still the same sentence. Fact-box and table values (box:/table: ids) pass through unchanged:
they are code-made and handled by route_tone_cells.
"""
from __future__ import annotations

from pipeline.build import tone_kinds

CELL_PREFIXES = ("box:", "table:")


def norm(text: str) -> str:
    return " ".join(str(text or "").split()).lower()


def texts(page: dict) -> dict[str, str]:
    """id -> text for what the judge reads for tone: title, meta description, every sentence."""
    out = {k: page.get(k) or "" for k in ("title", "meta_description")}
    for sec in page.get("sections") or []:
        for s in sec.get("sentences") or []:
            out[s["id"]] = s.get("text") or ""
    return out


def _locate(finding: dict, page_texts: dict[str, str]) -> str | None:
    """The id of the sentence a finding is about: its own id when that sentence holds the
    evidence, else the first sentence that does."""
    ev = norm(finding.get("evidence"))
    fid = finding.get("id")
    if fid in page_texts and (not ev or ev in norm(page_texts[fid])):
        return fid
    return next((i for i, t in page_texts.items() if ev and ev in norm(t)), None)


def remember(findings: list[dict], page: dict) -> dict:
    """What this round's judge saw and found: every text on the page, and each counted finding
    with the text of its sentence."""
    page_texts = texts(page)
    kept = []
    for f in findings or []:
        sid = f.get("id")
        if str(sid or "").startswith(CELL_PREFIXES):
            continue
        loc = _locate(f, page_texts)
        if loc is None:
            continue
        kept.append({"rule": f.get("rule"), "kind": f.get("kind"), "evidence": f.get("evidence"),
                     "fix": f.get("fix"), "text": norm(page_texts[loc])})
    return {"texts": sorted({norm(t) for t in page_texts.values() if t}), "findings": kept}


def changed_ids(page: dict, memory: dict) -> list[str]:
    seen = set(memory.get("texts") or [])
    return [i for i, t in texts(page).items() if t and norm(t) not in seen]


def scope(page: dict, memory: dict) -> dict:
    """What round 2+'s judge is told: judge tone only in these sentences, and confirm each
    earlier finding (shown with the id its sentence has now, if it is still there)."""
    by_text = {norm(t): i for i, t in texts(page).items()}
    return {"changed_ids": changed_ids(page, memory),
            "earlier_findings": [{"id": by_text.get(f["text"]), "rule": f["rule"],
                                  "kind": f.get("kind"), "evidence": f["evidence"],
                                  "fix": f["fix"]}
                                 for f in memory.get("findings") or []]}


def apply(tone: list[dict], page: dict, memory: dict, hard_rules=(),
          blocking=tone_kinds.DEFAULT_BLOCKING) -> tuple[list[dict], dict]:
    """The tone findings that count this round, and a log of what sticky judging did."""
    page_texts = texts(page)
    changed = set(changed_ids(page, memory))
    hard = set(hard_rules or ())
    out, dropped = [], []
    for f in tone or []:
        sid = str(f.get("id") or "")
        loc = _locate(f, page_texts)
        # a hard rule (du, no_pressure) or a blocking kind (formal address, pressure, an
        # unsupported claim) counts anywhere; a style point only in text that changed
        if (sid.startswith(CELL_PREFIXES) or f.get("rule") in hard or loc is None
                or loc in changed or tone_kinds.is_blocking(f, blocking)):
            out.append(f)
        else:
            dropped.append({**f, "why": "unchanged sentence: its earlier verdict stands"})
    # an earlier finding on a sentence that is still there word for word was not fixed
    by_text = {norm(t): i for i, t in page_texts.items()}
    have = {(norm(f.get("evidence")), _locate(f, page_texts)) for f in out}
    carried = []
    for f in memory.get("findings") or []:
        sid = by_text.get(f["text"])
        if sid is None or norm(f["evidence"]) not in f["text"]:
            continue                              # the sentence changed or is gone: re-judged
        if (norm(f["evidence"]), sid) in have:
            continue
        item = {"rule": f["rule"], "id": sid, "evidence": f["evidence"], "fix": f["fix"],
                **({"kind": f["kind"]} if f.get("kind") else {})}
        carried.append(item)
        out.append(item)
    return out, {"changed": [i for i in page_texts if i in changed], "sticky_dropped": dropped,
                 "carried": carried}


# ---------- sticky verdicts beyond tone (the per-check fix loop, the user 2026-12-06) ----------
# After a fix, the judge reads only what changed: a sentence whose words, section and cited
# facts are unchanged keeps the verdict it had; a copied value (fact box, table, blocks) keeps
# its verdict while its text is the same. The judge gets the sections with a changed sentence
# (whole, for coverage), the changed head lines and new copied values; nothing changed = no call.

def _keys(page: dict, copied: dict[str, str]) -> dict[str, tuple]:
    """id -> what makes the verdict reusable."""
    out = {k: ("head", k, norm(page.get(k))) for k in ("title", "meta_description")}
    from pipeline.build.basics_checks import hook_entries
    for name, h in hook_entries(page).items():
        out[f"hook:{name}"] = ("head", f"hook:{name}", norm(h.get("text")))
    for sec in page.get("sections") or []:
        for s in sec.get("sentences") or []:
            out[s["id"]] = ("s", sec["key"], norm(s.get("text")),
                            tuple(sorted(s.get("fact_ids") or [])), s.get("type"))
    for vid, text in copied.items():
        out[vid] = ("copied", vid, norm(text))
    return out


def verdict_memory(judge: dict, page: dict, copied: dict[str, str]) -> dict:
    """What a complete judge answer said, keyed so a later page can reuse it."""
    keys = _keys(page, copied)
    items = {keys[v["id"]]: {k: x for k, x in v.items() if k != "id"}
             for v in judge.get("sentences") or [] if v.get("id") in keys}
    return {"items": items, "coverage": {c["section"]: dict(c) for c in judge.get("coverage") or []}}


def judge_scope(page: dict, memory: dict, copied: dict[str, str]) -> dict:
    """{send: ids the judge reads, changed: ids whose verdict is new, sections: section keys
    sent}. Unchanged sentences in a sent section are read for context and keep their verdict."""
    keys = _keys(page, copied)
    known = memory.get("items") or {}
    changed = [i for i, k in keys.items() if k not in known]
    sections = []
    for sec in page.get("sections") or []:
        if any(s["id"] in changed for s in sec.get("sentences") or []):
            sections.append(sec["key"])
    send = [i for i, k in keys.items()
            if i in changed or (k[0] == "s" and k[1] in sections)]
    return {"send": send, "changed": changed, "sections": sections}


def merge_verdicts(new: dict | None, page: dict, memory: dict, scope_: dict,
                   copied: dict[str, str]) -> dict:
    """The judge answer for the whole page: new verdicts for changed ids, the remembered ones
    for the rest; coverage new for the sections sent; tone findings only from the new call
    (sticky.apply carries the earlier ones)."""
    keys = _keys(page, copied)
    known = memory.get("items") or {}
    got = {v["id"]: v for v in (new or {}).get("sentences") or []}
    changed = set(scope_["changed"])
    sents = []
    for i, k in keys.items():
        if i in changed:
            if i in got:
                sents.append(dict(got[i]))
        elif k in known:
            sents.append({"id": i, **known[k]})
    cov = dict(memory.get("coverage") or {})
    for c in (new or {}).get("coverage") or []:
        if c.get("section") in scope_["sections"] or c.get("section") not in cov:
            cov[c["section"]] = dict(c)
    return {"sentences": sents, "coverage": list(cov.values()),
            "tone": list((new or {}).get("tone") or [])}
