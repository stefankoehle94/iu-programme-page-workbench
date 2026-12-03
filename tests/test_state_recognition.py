"""state_recognition research (Control, 2026-12-03, after the first real soziale-arbeit run).
Written BEFORE the code.

1. A page counts as "checked" for a field only if the rule that found it is about that field
   (or the hand-saved entry names it). The KMK admission page was listed as "checked" for
   state_recognition only because www.kmk.org is listed for both fields: a false trail.
2. The state_recognition gap names exactly what was tried and what the user can approve.
Fixtures only.
"""
from pathlib import Path

import yaml

from pipeline.facts import independent_checked
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
CFG = {"tiers": {2: {"domains": ["www.kmk.org"]}},
       "independent_fields": {"www.kmk.org": ["admission_legal_basis", "state_recognition"]}}
NOW = "2026-12-03T10:00:00Z"


def _snap(d, url, meta):
    return write_snapshot(d, url, "<html><body><p>x</p></body></html>", NOW, 2,
                          {"role": "independent", **meta}).name


def test_rule_page_counts_only_for_its_rule_fields(tmp_path):
    sid = _snap(tmp_path, "https://www.kmk.org/a.html", {"rule": "kmk_hochschulzugang"})
    rules = {"kmk_hochschulzugang": {"fields": ["admission_legal_basis"]}}
    got = independent_checked("x", tmp_path, CFG, rules=rules)
    assert got == {"admission_legal_basis": [sid]}


def test_hand_saved_page_counts_for_its_listed_fields(tmp_path):
    sid = _snap(tmp_path, "https://www.kmk.org/b.html", {"fields": ["state_recognition"],
                                                         "fetch_method": "hand-saved"})
    assert independent_checked("x", tmp_path, CFG, rules={}) == {"state_recognition": [sid]}


def test_planted_page_without_rule_or_fields_keeps_the_host_list(tmp_path):
    """Older snapshots without a rule: unchanged behaviour (host list)."""
    sid = _snap(tmp_path, "https://www.kmk.org/c.html", {})
    got = independent_checked("x", tmp_path, CFG, rules={})
    assert got == {"admission_legal_basis": [sid], "state_recognition": [sid]}


def test_state_recognition_gap_reason_names_tries_and_the_user_action():
    rules = yaml.safe_load((ROOT / "config" / "source_rules.yaml").read_text(encoding="utf-8"))
    r = next(r for r in rules["rules"] if "state_recognition" in r["fields"])
    assert r["kind"] == "disabled"
    why = r["reason"]
    for must in ("Wartungsarbeiten", "landesrecht.thueringen.de", "8813-21", "approve"):
        assert must in why, must
