"""Logged edits of the rule files, and rule examples that become tests."""
from __future__ import annotations

import difflib
import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

EDITABLE = {
    "style_guide": "docs/style_guide.md",
    "glossary": "docs/glossary.yaml",
    "text_rules": "config/text_rules.yaml",
    "keywords": "config/keywords.yaml",
    "page_blueprint": "docs/page_blueprint.md",
    "seo_rules": "docs/seo_rules.md",
    "design_system": "docs/design_system.md",
    "source_evals": "config/source_evals.yaml",      # the user 2026-12-04: reviewed and edited
}
TEXT_RULES_REQUIRED = ("formal_address", "pressure_phrases", "banned_phrases", "cta",
                       "readability", "seo")
EXAMPLE_CHECKS = ("du", "no_pressure", "glossary")
EXAMPLE_EXPECT = ("fail", "pass", "warn")
WORD_LISTS = ("formal_address", "pressure_phrases", "banned_phrases", "warning_phrases")
STRING_LISTS = WORD_LISTS + ("abbreviations",)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate(key: str, text: str) -> None:
    if not EDITABLE[key].endswith(".yaml"):
        return
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ValueError(f"not valid YAML: {e}") from e
    if key == "text_rules":
        missing = [k for k in TEXT_RULES_REQUIRED if not isinstance(data, dict) or k not in data]
        if missing:
            raise ValueError(f"text rules miss: {', '.join(missing)}")
        for name in STRING_LISTS:
            value = data.get(name, [])
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise ValueError(f"'{name}' must be a list of words or phrases")
    if key == "keywords":
        pages = (data or {}).get("pages") if isinstance(data, dict) else None
        if not isinstance(pages, dict) or not all(
                isinstance(v, list) and all(isinstance(k, str) for k in v)
                for v in pages.values()):
            raise ValueError("keywords: 'pages' must map each page to a list of keywords")
    if key == "source_evals":
        from app.source_checks import validate
        validate(data)
    if key == "glossary":
        for entry in (data or {}).get("forbidden") or []:
            if not isinstance(entry, dict) or not entry.get("term"):
                raise ValueError("every forbidden glossary entry needs a 'term'")


def save_rule_file(root: Path, key: str, new_text: str, reason: str, log_path: Path,
                   who: str = "user") -> dict:
    """Validate, write, and log one rule-file change (who, diff; a reason is optional since
    2026-12-02: the user edits in place, without a "why" field)."""
    if key not in EDITABLE:
        raise ValueError(f"not an editable rule file: {key!r}")
    path = Path(root) / EDITABLE[key]
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if new_text == old:
        raise ValueError("nothing changed")
    _validate(key, new_text)
    diff = "".join(difflib.unified_diff(old.splitlines(True), new_text.splitlines(True),
                                        fromfile=EDITABLE[key], tofile=EDITABLE[key]))
    rec = {"at": _now(), "who": who, "key": key, "path": EDITABLE[key],
           "reason": (reason or "").strip(), "diff": diff}
    path.write_text(new_text, encoding="utf-8")
    if key == "source_evals":                       # this process reads the new list at once
        from pipeline import source_evals
        source_evals.load_eval_rules.cache_clear()
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def _check_example_input(check: str, text: str, expect: str, reason: str) -> None:
    if check not in EXAMPLE_CHECKS:
        raise ValueError(f"check must be one of {EXAMPLE_CHECKS}")
    if expect not in EXAMPLE_EXPECT:
        raise ValueError(f"expect must be one of {EXAMPLE_EXPECT}")
    if not (text or "").strip():
        raise ValueError("example text is empty")


def example_outcome(check: str, text: str, rules: dict) -> str:
    """'fail', 'warn' or 'pass' for one sentence on a minimal German page."""
    from pipeline.checks.text import check_du, check_glossary, check_pressure, load_glossary
    page = ('<html lang="de"><head><title>Seite</title></head><body><h1>Seite</h1>'
            f"<p>{html.escape(text)}</p></body></html>")
    r = {"du": lambda: check_du(page, rules), "no_pressure": lambda: check_pressure(page, rules),
         "glossary": lambda: check_glossary(page, load_glossary())}[check]()
    return "fail" if not r.passed else ("warn" if r.warnings else "pass")


def add_rule_example(examples_path: Path, check: str, text: str, expect: str, reason: str,
                     who: str = "user") -> dict:
    """Add a real sentence + expected outcome; tests/test_rule_examples.py runs them all."""
    _check_example_input(check, text, expect, reason)
    path = Path(examples_path)
    rows = (yaml.safe_load(path.read_text(encoding="utf-8")) or []) if path.exists() else []
    rec = {"check": check, "text": text.strip(), "expect": expect, "reason": (reason or "").strip(),
           "who": who, "at": _now()}
    rows.append(rec)
    path.write_text(yaml.safe_dump(rows, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return rec


def update_word_list(root: Path, log_path: Path, examples_path: Path, list_name: str,
                     action: str, phrase: str, example: str, expect: str, reason: str,
                     who: str = "user") -> dict:
    """Add/remove one phrase in text_rules.yaml as text (comments survive).

    Checked before anything is written: the phrase, the example, and that the example
    gives the expected result under the NEW rules. Then rule file, then example.
    """
    if list_name not in WORD_LISTS:
        raise ValueError(f"only these lists can be edited here: {WORD_LISTS}")
    if action not in ("add", "remove"):
        raise ValueError("action must be add or remove")
    phrase = (phrase or "").strip()
    if not phrase:
        raise ValueError("phrase is empty")
    check = "du" if list_name == "formal_address" else "no_pressure"
    _check_example_input(check, example, expect, reason)

    path = Path(root) / EDITABLE["text_rules"]
    old = path.read_text(encoding="utf-8")
    lines = old.splitlines(keepends=True)
    start = next((i for i, l in enumerate(lines) if re.match(rf"^{list_name}:\s*(#.*)?$", l)),
                 None)
    if start is None:
        raise ValueError(f"'{list_name}' is not a block list in text_rules.yaml")
    end = start + 1
    while end < len(lines) and (lines[end].startswith("  ") or not lines[end].strip()):
        end += 1
    current = yaml.safe_load(old).get(list_name) or []
    if action == "add":
        if phrase in current:
            raise ValueError(f"'{phrase}' is already in {list_name}")
        last_item = max(i for i in range(start, end) if lines[i].lstrip().startswith("- ")) \
            if current else start
        item = yaml.safe_dump([phrase], allow_unicode=True).strip()
        lines.insert(last_item + 1, f"  {item}\n")
    else:
        idx = next((i for i in range(start + 1, end)
                    if lines[i].lstrip().startswith("- ")
                    and yaml.safe_load(lines[i].split(" #")[0].strip())[0] == phrase), None)
        if idx is None:
            raise ValueError(f"'{phrase}' is not in {list_name}")
        del lines[idx]
    new = "".join(lines)
    new_rules = yaml.safe_load(new)
    got = example_outcome(check, example, new_rules)
    if got != expect:
        raise ValueError(f"with this change the example gives '{got}', not '{expect}'")
    rec = save_rule_file(root, "text_rules", new, reason, log_path, who)
    add_rule_example(examples_path, check, example, expect, reason, who)
    return rec
