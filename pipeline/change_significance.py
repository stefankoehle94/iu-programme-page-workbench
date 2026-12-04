"""E9 change significance (the user approved "All core evals" 2026-12-04): is a changed page
worth a rebuild? Patterns: config/refresh.yaml change_significance.

  cosmetic         the texts are equal once dates, times, years and tracking ids are removed
  fact_changed     a fact quote from this page was on the old page and is gone
  content_changed  other text changed (new text may hold new facts)
  unknown          no earlier text was kept, so it can't be told
Only cosmetic skips the rebuild."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_rules(path: Path | None = None) -> dict:
    cfg = yaml.safe_load(Path(path or ROOT / "config" / "refresh.yaml").read_text(
        encoding="utf-8")) or {}
    return cfg.get("change_significance") or {"ignore_patterns": []}


def normalise(text: str, rules: dict) -> str:
    for rx in rules.get("ignore_patterns") or []:
        try:
            text = re.sub(rx, " ", text or "", flags=re.IGNORECASE)
        except re.error:
            continue                      # a broken pattern ignores nothing (never crashes)
    return re.sub(r"\s+", " ", text or "").strip()


def _has(quote: str, text: str) -> bool:
    from pipeline.facts import _match_norm
    q = _match_norm(quote)
    return bool(q) and re.search(rf"(?<!\w){re.escape(q)}(?!\w)", _match_norm(text)) is not None


def significance(old_text: str | None, new_text: str, quotes: list[str],
                 rules: dict | None = None) -> dict:
    """{kind, rebuild, why, evidence}."""
    rules = load_rules() if rules is None else rules
    if old_text is None:
        return {"kind": "unknown", "rebuild": True, "evidence": {},
                "why": "no earlier text was kept, so the change can't be judged: rebuild"}
    gone = [q for q in quotes if q and _has(q, old_text) and not _has(q, new_text)]
    if gone:
        return {"kind": "fact_changed", "rebuild": True, "evidence": {"quotes_gone": gone[:5]},
                "why": f"{len(gone)} fact quote(s) from this page are no longer on it"}
    if normalise(old_text, rules) == normalise(new_text, rules):
        return {"kind": "cosmetic", "rebuild": False, "evidence": {},
                "why": "only dates, times, years or tracking ids changed"}
    a, b = normalise(old_text, rules).split(" "), normalise(new_text, rules).split(" ")
    return {"kind": "content_changed", "rebuild": True,
            "evidence": {"words_before": len(a), "words_after": len(b)},
            "why": "the page text changed (no fact quote lost; new text may hold new facts)"}


def judge_source(root: Path, sid: str, facts: list[dict], rules: dict | None = None) -> dict:
    """significance() for a saved source: its previous_text.txt, text.txt and the quotes of
    the facts that cite it."""
    d = Path(root) / "data" / "sources" / sid
    old = d / "previous_text.txt"
    new = d / "text.txt"
    if not new.exists():
        return significance(None, "", [], rules)
    quotes = [f.get("quote") or "" for f in facts if f.get("source_id") == sid]
    return significance(old.read_text(encoding="utf-8") if old.exists() else None,
                        new.read_text(encoding="utf-8"), quotes, rules)
