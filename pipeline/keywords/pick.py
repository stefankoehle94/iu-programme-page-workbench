"""Pick keywords from candidates. Only fact-backed candidates can be picked; the rest are gaps."""
from __future__ import annotations

import math
import re

SUFFIXES = ("ieren", "ungen", "ium", "ien", "ung", "en", "er", "es", "e", "s", "n")


def is_usable_fact(fact: dict, allowed_statuses) -> bool:
    """One place for 'may a page use this fact'. Switch here when fact statuses change."""
    return fact.get("status") in set(allowed_statuses)


def _meets(need: dict, fact: dict) -> bool:
    if fact.get("field") != need["field"]:
        return False
    want = need.get("value_contains")
    said = f"{fact.get('value', '')} {fact.get('model') or ''}".lower()   # value or its study model
    any_of = need.get("value_contains_any")      # the fact must state the promise in one of these
    if isinstance(any_of, str):                  # a plain string would match letter by letter
        any_of = [any_of]
    if any_of and not any(w.lower() in said for w in any_of):
        return False
    return not want or want.lower() in said


def backing(candidate: dict, facts: list[dict], allowed_statuses) -> list[str]:
    """Ids of usable facts that back the candidate; [] when it is not backed."""
    usable = [f for f in facts if is_usable_fact(f, allowed_statuses)]
    per_need = [[f["id"] for f in usable if _meets(n, f)] for n in candidate["needs"]]
    if candidate.get("needs_mode", "all") == "any":
        if not any(per_need):
            return []
    elif not per_need or not all(per_need):
        return []
    ids: list[str] = []
    for group in per_need:
        ids += [i for i in group if i not in ids]
    return ids


def missing_fields(candidate: dict, facts: list[dict], allowed_statuses) -> list[str]:
    usable = [f for f in facts if is_usable_fact(f, allowed_statuses)]
    return [n["field"] for n in candidate["needs"] if not any(_meets(n, f) for f in usable)]


def pick_score(c: dict, n_facts: int, weights: dict) -> float:
    s = weights.get(c["search_intent"], 1) * 10 + min(n_facts, 3)
    if c.get("volume"):
        s += round(math.log10(c["volume"] + 1), 2)
    return s


def _reason(c: dict, fields: list[str], priority: str) -> str:
    vol = (f"search volume {c['volume']} ({c['volume_source']})" if c.get("volume") is not None
           else "no search volume data")
    return (f"Picked as {priority}: backed by usable fact(s) for {', '.join(fields)}; "
            f"search intent {c['search_intent']}; {vol}.")


def pick_keywords(candidates, facts, templates, allowed_statuses):
    """-> (picked, gaps). Deterministic: score desc, then keyword alphabetically."""
    weights, limits = templates["intent_weight"], templates["limits"]
    field_of = {f["id"]: f["field"] for f in facts}
    backed, gaps = [], []
    for c in candidates:
        ids = backing(c, facts, allowed_statuses)
        if ids:
            backed.append({**c, "fact_ids": ids, "score": pick_score(c, len(ids), weights)})
        else:
            gaps.append({**c, "missing_fields": missing_fields(c, facts, allowed_statuses)})
    backed.sort(key=lambda c: (-c["score"], c["keyword"]))

    picked, used = [], set()

    def take(c, priority, must_appear):
        fields = list(dict.fromkeys(field_of[i] for i in c["fact_ids"]))
        picked.append({**c, "priority": priority, "must_appear": must_appear,
                       "reason": _reason(c, fields, priority)})
        used.add(c["keyword"])

    primary = next((c for c in backed if c.get("primary_candidate")), None)
    if primary:
        take({**primary, "target": "title", "section": "head"}, "primary", True)

    best_per_section = {}
    for c in backed:
        if (c["keyword"] not in used and c["section"] not in ("head", "next_step", "contact")
                and c["target"] not in ("faq", "cta")):
            best_per_section.setdefault(c["section"], c)
    for c in list(best_per_section.values())[:limits["max_secondary"]]:
        take(c, "secondary", True)

    rest = [c for c in backed if c["keyword"] not in used]
    for c in rest[:limits["max_long_tail"]]:
        take(c, "long_tail", c["target"] == "faq")
    return picked, gaps


def stem_list(keyword: str) -> list[str]:
    """Word stems in order: lowercase, letters only, the longest listed suffix removed when at
    least 3 letters remain ("studieren" and "studium" -> "stud")."""
    out = []
    for w in re.findall(r"[^\W\d_]+", keyword.lower()):
        for suf in SUFFIXES:
            if w.endswith(suf) and len(w) - len(suf) >= 3:
                w = w[:-len(suf)]
                break
        out.append(w)
    return out


def stems(keyword: str) -> frozenset[str]:
    return frozenset(stem_list(keyword))


def is_close_variant(candidate: dict, primary: dict) -> str | None:
    """Reason text when the candidate is a close variant of the primary (same meaning, other
    word form): other keyword, same topic, same search intent, same word stems. Else None."""
    if candidate["keyword"].lower() == primary["keyword"].lower():
        return None
    if (candidate["topic"], candidate["search_intent"]) != (primary["topic"],
                                                             primary["search_intent"]):
        return None
    a, b = stem_list(candidate["keyword"]), stem_list(primary["keyword"])
    if not a or a != b:                 # same stems, same order, same number of words
        return None
    return (f"Close variant of the primary {primary['keyword']!r}: same topic "
            f"({primary['topic']}), same search intent ({primary['search_intent']}), same word "
            f"stems ({', '.join(a)}).")
