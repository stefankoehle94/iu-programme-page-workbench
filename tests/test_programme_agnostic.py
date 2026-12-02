"""Guard: code and prompts must not mention any specific programme (Handover section 1)."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def find_programme_mentions(paths, terms, pattern="*.py"):
    """Return (file, term) for each whole-word, case-insensitive term found."""
    hits = []
    for base in paths:
        base = Path(base)
        files = [base] if base.is_file() else sorted(base.rglob(pattern))
        for f in files:
            text = f.read_text(encoding="utf-8")
            for term in terms:
                if re.search(rf"\b{re.escape(term)}\b", text, re.IGNORECASE):
                    hits.append((str(f), term))
    return hits


def programme_terms():
    path = ROOT / "config" / "programmes.yaml"
    assert path.exists(), f"missing config file: {path}"
    entries = yaml.safe_load(path.read_text(encoding="utf-8"))["programmes"]
    return [e[k] for e in entries for k in ("slug", "name") if e.get(k)]


def test_no_programme_names_in_code():
    """pipeline/ and app/ .py files contain no programme slug or name."""
    assert (ROOT / "pipeline").is_dir(), "pipeline/ folder is missing"
    folders = [f for f in (ROOT / "pipeline", ROOT / "app") if f.exists()]
    assert find_programme_mentions(folders, programme_terms()) == []


def test_no_programme_names_in_config():
    """config/ holds rules for any programme; only config/programmes.yaml names programmes
    (Control, 2026-12-02: the guard covers config too)."""
    files = [f for f in sorted((ROOT / "config").rglob("*.yaml")) if f.name != "programmes.yaml"]
    hits = []
    for f in files:
        hits += find_programme_mentions([f], programme_terms(), "*.yaml")
    assert hits == []


def test_no_programme_names_in_prompts():
    """prompts/ .md files contain no programme slug or name."""
    assert (ROOT / "prompts").is_dir(), "prompts/ folder is missing"
    hits = find_programme_mentions([ROOT / "prompts"], programme_terms(), "*.md")
    assert hits == []


def test_scanner_catches_planted_error():
    """The scanner flags the planted hardcoded programme file."""
    planted = ROOT / "tests" / "planted_errors" / "hardcoded_programme.py"
    hits = find_programme_mentions([planted], ["psychologie"])
    assert hits, "scanner failed to detect the planted hardcoded programme"


def test_scanner_ignores_longer_words(tmp_path):
    """A term inside a longer word (wirtschaftspsychologische) is not a hit."""
    clean = tmp_path / "clean.py"
    clean.write_text("# wirtschaftspsychologische Methoden\n", encoding="utf-8")
    assert find_programme_mentions([clean], ["psychologie"]) == []
