"""Source checks for the Workbench (the user 2026-12-04: "I dont want to approve much, build in
a list of evals that approve it"; "track the checks somewhere so they can be reviewed and maybe
edited"). Reads data/sources/host_evals.json under the Workbench root (Facts:
pipeline/source_evals.py) and words each host in one line; the user's Overrule goes through
source_evals.overrule (who = user), never anything else.

  rows(root)              one row per evaluated host: {host, text, overrule}
  stop_rows(apps, rows)   the stop card's new sources: the eval result, else "waiting"
  overrule(root, host, approve)
  validate(text)          a changed config/source_evals.yaml (app/rules.py calls it on save)
"""
from __future__ import annotations

import re
from pathlib import Path

HOSTS_FILE = "data/sources/host_evals.json"
REASON = "the user overruled the source evals in the Workbench"


def _name(eval_id: str) -> str:
    return str(eval_id).replace("_", " ")


def rows(root: Path) -> list[dict]:
    from pipeline import source_evals as se
    out = []
    for host, e in sorted(se.load_approvals(Path(root) / HOSTS_FILE)["hosts"].items()):
        used = se._effective(e)
        o = e.get("overruled") if isinstance(e.get("overruled"), dict) else None
        if e.get("question_only"):
            text = f"{host} not used: a forum, it never proves a fact"
        elif o and "approve" in o:
            text = f"{host} {'used' if used else 'not used'}: you overruled the evals"
        elif used:
            text = f"{host} approved (evals passed)"
        else:
            failed = [_name(f) for f in e.get("failed") or []]
            text = f"{host} not used: " + (f"failed {', '.join(failed)}" if failed else "no eval result")
        if used:
            act = {"approve": False, "label": "Overrule: don't use it"}
        elif e.get("question_only"):
            act = None                              # a forum can never be approved
        else:
            act = {"approve": True, "label": "Overrule: use it"}
        out.append({"host": host, "text": text, "overrule": act, "evals": e.get("evals") or []})
    return out


def stop_rows(approvals, host_rows: list[dict]) -> list[dict]:
    """The stop card's hosts (term research): one row per host (its terms joined), each with
    its eval result, else still waiting."""
    by = {r["host"]: r for r in host_rows}
    terms: dict = {}
    for a in approvals or []:
        if isinstance(a, dict) and a.get("host"):
            t = terms.setdefault(str(a["host"]), [])
            if a.get("term") and str(a["term"]) not in t:
                t.append(str(a["term"]))
    out = []
    for h, ts in terms.items():
        if h in by:
            out.append({"host": h, "terms": ts, "text": by[h]["text"], "overrule": by[h]["overrule"]})
        else:
            words = ", ".join(f"“{t}”" for t in ts) or "a term"
            out.append({"host": h, "terms": ts, "overrule": None,
                        "text": f"{h}: not used yet, waiting for the source checks. It could "
                                f"explain {words}."})
    return out


def overrule(root: Path, host: str, approve: bool) -> dict:
    from pipeline import source_evals as se
    return se.overrule(host, approve, REASON, path=Path(root) / HOSTS_FILE,
                       decisions_dir=Path(root) / "data" / "decisions")


PATTERN_SECTIONS = ("publisher", "kind", "no_user_content", "fit", "impressum")
_NOT_PATTERNS = {"required", "block_lines", "field_authorities", "term_must_be_in_quote",
                 "paths"}


def _patterns(data: dict) -> dict:
    """Every regular expression in the config: dotted name -> pattern (non-text leaves are
    returned too, so a number where a pattern belongs is refused)."""
    out = {}

    def walk(name, v):
        if isinstance(v, dict):
            for k, x in v.items():
                if k not in _NOT_PATTERNS:
                    walk(f"{name}.{k}", x)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(f"{name}[{i}]", x)
        else:
            out[name] = v
    for sec in PATTERN_SECTIONS:
        if sec in data:
            walk(sec, data[sec])
    return out


def validate(data) -> None:
    from pipeline import source_evals as se
    if not isinstance(data, dict):
        raise ValueError("source evals: the file must be a mapping")
    evs = data.get("evals")
    if not isinstance(evs, list) or not evs:
        raise ValueError("source evals: keep at least one eval, or every new host is approved untested")
    ids = []
    for e in evs:
        i = e.get("id") if isinstance(e, dict) else e
        if not isinstance(i, str) or not i:
            raise ValueError("source evals: every eval needs an id")
        ids.append(i)
    if len(set(ids)) != len(ids):
        raise ValueError("source evals: an eval is listed twice")
    bad = [i for i in ids if i not in se.KNOWN_EVALS]
    if bad:
        raise ValueError(f"source evals: unknown evals {bad}; known: {list(se.KNOWN_EVALS)}")
    appr = data.get("approval")
    if not isinstance(appr, dict) or type(appr.get("tier")) is not int:
        raise ValueError("source evals: 'approval' needs a tier number")
    lists = data.get("never_approve_lists")
    if lists is not None and not (isinstance(lists, list) and all(isinstance(x, str) and x for x in lists)):
        raise ValueError("source evals: never_approve_lists must be a list of list names")
    for name, p in _patterns(data).items():
        if not isinstance(p, str) or not p.strip():
            raise ValueError(f"source evals: {name} must be a non-empty pattern (an empty one matches everything)")
        try:
            re.compile(p)
        except re.error as e:
            raise ValueError(f"source evals: {name} is not a valid pattern: {e}") from e
