"""E4 extractor evals (the user approved "All core evals" 2026-12-04): labelled expected facts
for two programmes, scored by precision and recall. A change to the extractor prompt counts
only with a fresh run that meets config/extractor_evals.yaml; the suite re-scores the recorded
run offline (tests/test_extractor_evals.py) and fails on a prompt changed without a run or a
score below the threshold.

    python -m pipeline.run extractor-evals      # run the real extractor on the fixtures
"""
from __future__ import annotations

import gzip
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "extractor_evals.yaml"
FIXTURES = ROOT / "tests" / "fixtures"
LABELS_PATH = FIXTURES / "extractor_evals" / "labels.yaml"


def load_config(path: Path | None = None) -> dict:
    return yaml.safe_load(Path(path or CONFIG_PATH).read_text(encoding="utf-8"))


def load_cases(path: Path | None = None) -> list[dict]:
    return yaml.safe_load(Path(path or LABELS_PATH).read_text(encoding="utf-8"))["cases"]


def case_text(case: dict) -> str:
    from pipeline.facts import FAQ_MARKER
    from pipeline.fetch import extract_text
    html = gzip.open(FIXTURES / case["fixture"], "rt", encoding="utf-8").read()
    return extract_text(html).split(FAQ_MARKER)[0].strip()


def prompt_hash(cfg: dict | None = None, root: Path = ROOT) -> str:
    """The prompt files and the answer schema: what an eval run must match."""
    from pipeline.extract import SCHEMA
    cfg = cfg or load_config()
    h = hashlib.sha256()
    files = list(cfg.get("prompt_files") or [])
    if "prompts/extractor.md" not in files:
        files.insert(0, "prompts/extractor.md")       # the gate can't be switched off by config
    for rel in files:
        h.update((Path(root) / rel).read_bytes())
    h.update(json.dumps(SCHEMA, sort_keys=True).encode())
    if cfg.get("include_field_list", True):
        from pipeline.facts import load_fields
        h.update(json.dumps([[f["key"], f.get("hint"), f.get("label"), f.get("scope")]
                             for f in load_fields() if not f.get("value_shape")],
                            ensure_ascii=False).encode())
    if cfg.get("include_model", True):
        models = yaml.safe_load((ROOT / "config" / "models.yaml").read_text(encoding="utf-8"))
        h.update(str(models["agents"]["extractor"]).encode())
    return h.hexdigest()[:16]


def _matches(prop: dict, label: dict, case: dict) -> bool:
    if prop.get("field") != label["field"]:
        return False
    value = str(prop.get("value") or "").casefold()
    return all(w.casefold() in value for w in label["must"])


def _quote_on_page(p: dict, text: str | None) -> bool:
    if text is None:
        return True
    from pipeline.facts import _match_norm
    q = _match_norm(p.get("quote") or "")
    return bool(q) and q in _match_norm(text)


def score(proposals: list[dict], case: dict, text: str | None = None) -> dict:
    """{precision, recall, tp, fp, fn, missed, wrong} on the case's labelled fields. With the
    page text, a proposal whose quote is not on the page counts as wrong."""
    labels = case["labels"]
    if any(not lb.get("must") for lb in labels):
        raise ValueError(f"{case.get('id')}: every label needs at least one must-word")
    fields = {lb["field"] for lb in labels}
    props = [p for p in proposals if p.get("field") in fields]
    wrong = [p for p in props if not _quote_on_page(p, text)
             or not any(_matches(p, lb, case) for lb in labels)]
    good = [p for p in props if p not in wrong]
    missed = [lb for lb in labels if not any(_matches(p, lb, case) for p in good)]
    tp_props = len(props) - len(wrong)
    found = len(labels) - len(missed)
    return {"precision": round(tp_props / len(props), 3) if props else 0.0,
            "recall": round(found / len(labels), 3) if labels else 1.0,
            "tp": found, "fp": len(wrong), "fn": len(missed),
            "wrong": [{k: p.get(k) for k in ("field", "value")} for p in wrong],
            "missed": missed}


def score_run(record: dict, cases: list[dict]) -> dict:
    """Per case and overall (micro over all proposals and labels)."""
    per, props, wrong, labels, missed = {}, 0, 0, 0, 0
    for case in cases:
        s = score(record["cases"].get(case["id"]) or [], case,
                  case_text(case) if case.get("fixture") else None)
        per[case["id"]] = s
        fields = {lb["field"] for lb in case["labels"]}
        props += len([p for p in record["cases"].get(case["id"]) or []
                      if p.get("field") in fields])
        wrong += s["fp"]
        labels += len(case["labels"])
        missed += s["fn"]
    return {"cases": per,
            "precision": round((props - wrong) / props, 3) if props else 0.0,
            "recall": round((labels - missed) / labels, 3) if labels else 1.0}


def gate(record: dict | None, cfg: dict | None = None, cases: list[dict] | None = None,
         root: Path = ROOT) -> list[str]:
    """Why the current extractor prompt is NOT cleared ([] = cleared)."""
    cfg = cfg or load_config()
    if not record:
        return ["no recorded eval run: run `python -m pipeline.run extractor-evals`"]
    problems = []
    if record.get("prompt_hash") != prompt_hash(cfg, root):
        problems.append("the extractor prompt changed since the last eval run: run "
                        "`python -m pipeline.run extractor-evals`")
    s = score_run(record, cases or load_cases())
    if s["precision"] < cfg["min_precision"]:
        problems.append(f"precision {s['precision']} below {cfg['min_precision']}")
    if s["recall"] < cfg["min_recall"]:
        problems.append(f"recall {s['recall']} below {cfg['min_recall']}")
    return problems


def run_evals(extractor, cfg: dict | None = None, cases: list[dict] | None = None,
              sources_cfg: dict | None = None) -> dict:
    """Run the extractor on every labelled fixture page; the record to save."""
    from pipeline.facts import fields_for_source, load_fields
    from pipeline.source_evals import sources_config
    cfg, cases = cfg or load_config(), cases or load_cases()
    sources_cfg = sources_cfg if sources_cfg is not None else sources_config()
    out = {}
    for case in cases:
        own = fields_for_source(case["meta"], load_fields(), sources_cfg)
        props = extractor.extract(f"eval_{case['id']}", case_text(case), own)
        out[case["id"]] = [{k: p.get(k) for k in ("field", "value", "quote", "model")}
                           for p in props]
    record = {"prompt_hash": prompt_hash(cfg), "model": getattr(extractor, "model", None),
              "run_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "cases": out}
    record["scores"] = score_run(record, cases)
    return record
