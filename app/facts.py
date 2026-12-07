"""Facts database: load, check quotes, edit with a logged reason (Handover §3.1, §8)."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from pipeline.facts import quote_in_source  # one quote check for pipeline and workbench

CHANGEABLE = ("value", "quote", "status", "source_id")
STATUSES = ("auto_accepted", "needs_review", "approved", "rejected", "conflict", "needs_source")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def load_facts(facts_dir: Path) -> list[dict]:
    facts_dir = Path(facts_dir)
    if not facts_dir.is_dir():
        return []
    rows = []
    for f in sorted(facts_dir.glob("*.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))
        rows += [{**fact, "file": f.name} for fact in doc.get("facts", [])]
    return rows


def update_fact(facts_dir: Path, sources_dir: Path, fact_id: str, changes: dict, reason: str,
                log_path: Path, who: str = "user") -> dict:
    """Change one fact. A quote that is no longer in its source forces 'needs_source'."""
    if not (reason or "").strip():
        raise ValueError("say why you change this fact (reason is empty)")
    bad = [k for k in changes if k not in CHANGEABLE]
    if bad:
        raise ValueError(f"these fields cannot be changed: {bad}")
    if "status" in changes and changes["status"] not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    for f in sorted(Path(facts_dir).glob("*.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))
        for i, fact in enumerate(doc.get("facts", [])):
            if fact.get("id") != fact_id:
                continue
            new = {**fact, **changes, "decided_by": who}
            if "value" in changes and changes["value"] != fact.get("value") \
                    and "status" not in changes:
                new["status"] = "needs_review"
            from pipeline.user_proof import is_user_fact     # its proof is the user's approval
            if ("quote" in changes or "source_id" in changes) and not is_user_fact(fact) \
                    and not quote_in_source(
                    new["quote"], new["source_id"], sources_dir):
                new["status"] = "needs_source"
            doc["facts"][i] = new
            f.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            rec = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "who": who,
                   "fact_id": fact_id, "changes": changes, "before": fact,
                   "reason": reason.strip()}
            log_path = Path(log_path)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as lf:
                lf.write(json.dumps(rec, ensure_ascii=False) + "\n")
            return new
    raise ValueError(f"unknown fact id: {fact_id}")


def keep_one(facts_dir: Path, sources_dir: Path, keep_id: str, group_ids: list[str],
             reason: str, log_path: Path, who: str = "user") -> None:
    """Resolve a conflict: approve the chosen fact, reject the others of the group (logged)."""
    update_fact(facts_dir, sources_dir, keep_id, {"status": "approved"}, reason, log_path, who)
    for other in group_ids:
        if other != keep_id:
            update_fact(facts_dir, sources_dir, other, {"status": "rejected"},
                        f"conflict resolved, kept {keep_id}: {reason}", log_path, who)
