"""Conflict preference by the user's decision (2026-12-02: trial conflict "Use '1 Monat'",
for every Fernstudium variant, decided once). One rule in config, never per-page clicks."""
from pathlib import Path

import yaml

from pipeline.fact_decide import auto_decide
from pipeline.facts import build_fact_file, load_fields
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
CFG = {"tiers": {1: {"domains": ["www.iu.de"]}}, "blocked": {"domains": []}}
NOW = "2026-12-02T10:00:00Z"
A = "Du kannst uns dann 1 Monat kostenlos testen."
B = "Vier Wochen kostenlos und unverbindlich testen."


def snaps(d, a_text=A, b_text=B):
    for slug, text in (("a", a_text), ("b", b_text)):
        write_snapshot(d, f"https://www.iu.de/bachelor/x/fernstudium/{slug}/",
                       f"<html><body><p>{text}</p></body></html>", NOW, 1,
                       {"programme": "x", "role": "variant", "model": "fernstudium",
                        "variant": "v"})


def raw(sid, field, text):
    return {"field": field, "value": text, "quote": text, "source_id": sid, "model": None}


def decide(d, raws):
    fields = load_fields()
    doc = build_fact_file("x", raws, fields, d, CFG)
    return auto_decide(doc, fields, d, "B.A.", [])


def test_real_config_has_the_trial_preference_with_the_users_reason():
    rules = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    pref = rules["rules"]["conflict_preferences"]["trial_month"]
    assert pref["prefer"] and "1 Monat" in pref["decided"]


def test_plant_trial_conflict_is_settled_by_the_rule(tmp_path):
    """PLANT: 1 Monat vs Vier Wochen on equal pages used to stay an open conflict."""
    snaps(tmp_path)
    doc, dec = decide(tmp_path, [raw("src_iu-de_bachelor_x_fernstudium_a", "trial_month", A),
                                 raw("src_iu-de_bachelor_x_fernstudium_b", "trial_month", B)])
    st = {f["value"]: f["status"] for f in doc["facts"] if f["field"] == "trial_month"}
    assert st[A] == "auto_accepted" and st[B] == "rejected"
    lost = next(d for d in dec if d.get("evidence", {}).get("value") == B
                or (d["action"] == "reject" and "Vier" in str(d)))
    assert "1 Monat" in lost["reason"] and "user" in lost["reason"]
    assert not any(d.get("exception_kind") == "unresolved_conflict" for d in dec)


def test_other_conflicts_still_wait_for_the_user(tmp_path):
    """The rule is only for trial_month: a duration conflict on equal pages stays held."""
    snaps(tmp_path, "Das Studium dauert 36 Monate.", "Das Studium dauert 48 Monate.")
    doc, dec = decide(tmp_path, [
        raw("src_iu-de_bachelor_x_fernstudium_a", "duration", "Das Studium dauert 36 Monate."),
        raw("src_iu-de_bachelor_x_fernstudium_b", "duration", "Das Studium dauert 48 Monate.")])
    assert any(d.get("exception_kind") == "unresolved_conflict" for d in dec)


def test_rule_never_invents_a_winner(tmp_path):
    """No fact matches the preferred wording -> the conflict stays held, nothing is made up."""
    snaps(tmp_path, "Zwei Wochen kostenlos testen.", B)
    doc, dec = decide(tmp_path, [
        raw("src_iu-de_bachelor_x_fernstudium_a", "trial_month", "Zwei Wochen kostenlos testen."),
        raw("src_iu-de_bachelor_x_fernstudium_b", "trial_month", B)])
    assert any(d.get("exception_kind") == "unresolved_conflict" for d in dec)
