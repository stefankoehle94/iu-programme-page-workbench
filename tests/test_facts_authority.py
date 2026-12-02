"""Offline checks for the fact-checking rework (Stefan, 2026-12-02): authority, marketing,
external claims, conflict ranking, decision log, no human review queue.

Written BEFORE the code (test-first). No network. Snapshots are built in tmp dirs with
write_snapshot. Planted errors live in tests/planted_errors/fact_*.py; tests marked "PLANT:"
must fail if the matching check is missing.
"""
import json
import runpy
from pathlib import Path

import pytest
import yaml

from pipeline.decisions import load_decisions, open_exceptions
from pipeline.facts import (
    authority_problems,
    build_fact_file,
    external_claim_problems,
    load_fields,
    log_decisions,
    marketing_problems,
    merge_with_previous,
    validate_fact,
)
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
PLANTED = Path(__file__).parent / "planted_errors"
NOW = "2026-12-02T10:00:00Z"
CFG = {
    "tiers": {
        1: {"domains": ["www.iu.de"]},
        2: {"domains": ["akkreditierungsrat.de", "www.kmk.org", "zfu.de"]},
        3: {"domains": ["research.example"]},
    },
    "blocked": {"domains": ["blog.example"]},
    "independent_fields": {
        "akkreditierungsrat.de": ["accreditation"],
        "www.kmk.org": ["next_degree", "state_recognition"],
        "zfu.de": [],
        # a tier-3 host listed for a field must STILL back nothing
        "research.example": ["accreditation"],
    },
}


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


def page(body):
    return f"<html><head><title>t</title></head><body>{body}</body></html>"


def by_key(fields):
    return {f["key"]: f for f in fields}


@pytest.fixture
def fields():
    return load_fields()


@pytest.fixture
def sources_dir(tmp_path):
    d = tmp_path / "sources"
    prog = {"programme": "x", "role": "model", "model": "vollzeit"}  # Vollzeit page = model evidence
    wide = {"role": "iu_wide"}

    def iu(path, body, extra=prog):
        write_snapshot(d, f"https://www.iu.de/{path}/", page(body), NOW, 1, extra)

    iu("bachelor/x", "<p>Der Preis liegt bei monatlich 359 € im Vollzeitmodell.</p>")
    iu("bachelor/x/modelle", "<p>Studienmodelle: Vollzeit oder Berufsbegleitend, 100% flexibel.</p>"
                             "<p>Du studierst in Vollzeit oder Berufsbegleitend.</p>")
    iu("bachelor/x/finanzierung", "<p>Finanzierung: BAföG und Studienkredit möglich.</p>"
                                  "<p>Praxispartner übernehmen die Studiengebühren.</p>")
    iu("bachelor/x/abschluss", "<p>Abschluss: B.A., staatlich anerkannte Sozialarbeiterin.</p>"
                               "<p>Du erhältst den Abschluss Bachelor of Arts.</p>")
    iu("bachelor/x/inhalte", "<p>Das Studium ist einzigartig und praxisnah.</p>"
                             "<p>Inhalte: Soziale Arbeit, Recht und Psychologie.</p>")
    iu("bachelor/x/dauer-a", "<p>Die Regelstudienzeit von 36 Monaten gilt im Vollzeitmodell.</p>")
    iu("bachelor/x/dauer-b", "<p>Die Regelstudienzeit von 48 Monaten gilt im Vollzeitmodell.</p>")
    iu("bachelor/x/probemonat", "<p>Du kannst 1 Monat kostenlos testen.</p>")
    iu("probemonat", "<p>Du kannst 3 Monate kostenlos testen.</p>", wide)
    iu("hochschule", "<p>IU ist eine staatlich anerkannte Hochschule.</p>", wide)
    iu("bachelor/x/recognition", "<p>Der Studiengang ist akkreditiert bis 2030 laut IU.</p>")
    write_snapshot(d, "https://akkreditierungsrat.de/register/x/",
                   page("<p>Der Studiengang ist akkreditiert bis 2030.</p>"), NOW, 2)
    write_snapshot(d, "https://akkreditierungsrat.de/register/y/",
                   page("<p>Der Studiengang ist akkreditiert bis 2031.</p>"), NOW, 2)
    write_snapshot(d, "https://www.kmk.org/berufe/",
                   page("<p>Berufsfeld Sozialarbeit und Sozialpädagogik</p>"), NOW, 2)
    write_snapshot(d, "https://www.kmk.org/master/",
                   page("<p>Danach ist ein Masterstudium möglich.</p>"), NOW, 2)
    write_snapshot(d, "https://research.example/studie/",
                   page("<p>Der Studiengang ist akkreditiert bis 2030.</p>"
                        "<p>Der Preis liegt bei monatlich 359 € im Vollzeitmodell.</p>"), NOW, 3)
    write_snapshot(d, "https://portal.example/vergleich/",
                   page("<p>Nur monatlich 199 € laut Portal</p>"), NOW, 1)  # meta lies: tier 1
    return d


def raw(**kw):
    base = {"field": "price", "value": "359 €", "quote": "monatlich 359 €",
            "source_id": "src_iu-de_bachelor_x", "model": "vollzeit"}
    base.update(kw)
    return base


def accreditation_raw(sid="src_akkreditierungsrat-de_register_x", **kw):
    return raw(field="accreditation", value="akkreditiert bis 2030",
               quote="akkreditiert bis 2030", source_id=sid, model=None, **kw)


def problems_of(r, sources_dir, fields, cfg=CFG):
    fact, problems = validate_fact(r, fields, sources_dir, cfg, programme="x")
    return fact, problems


# ---- config shape ----

def _cfg_files():
    ff = yaml.safe_load((ROOT / "config" / "fact_fields.yaml").read_text(encoding="utf-8"))
    src = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    return ff, src


def test_every_field_has_authority_iu_or_external():
    ff, _ = _cfg_files()
    for f in ff["fields"]:
        assert f.get("authority") in {"iu", "external"}, f["key"]


def test_independent_hosts_are_tier_2_hosts():
    _, src = _cfg_files()
    tier2 = set(src["tiers"][2]["domains"])
    assert set(src["independent_fields"]) <= tier2


def test_independent_fields_are_external_fields_that_exist():
    ff, src = _cfg_files()
    authority = {f["key"]: f["authority"] for f in ff["fields"]}
    for host, keys in src["independent_fields"].items():
        for k in keys:
            assert authority.get(k) == "external", f"{host} -> {k}"


def test_content_fields_exist_with_question_and_risk():
    ff, _ = _cfg_files()
    fs = {f["key"]: f for f in ff["fields"]}
    for k in ("content_topics", "focus_areas", "modules_per_semester", "practice",
              "learning_method", "semester_abroad"):
        assert fs[k]["question"] == "content", k
    assert fs["practice"]["risk"] == "high" and fs["semester_abroad"]["risk"] == "high"


def test_rules_have_marketing_and_external_claim_lists():
    ff, _ = _cfg_files()
    assert ff["rules"]["marketing_phrases"] and ff["rules"]["external_claim_words"]
    assert "tier2_questions" not in ff["rules"] and "audit_every" not in ff["rules"]


# ---- authority_problems ----

@pytest.mark.parametrize("key,url,ok", [
    ("price", "https://www.iu.de/bachelor/x/", True),                       # iu <- tier 1
    ("price", "https://www.kmk.org/berufe/", False),                        # iu <- tier 2
    ("price", "https://research.example/studie/", False),                   # iu <- tier 3
    ("state_recognition", "https://www.iu.de/hochschule/", False),          # PLANT: external <- IU
    ("accreditation", "https://akkreditierungsrat.de/register/x/", True),   # listed host
    ("career_fields", "https://www.kmk.org/berufe/", False),                # PLANT: host not listed
    ("accreditation", "https://zfu.de/x/", False),                          # tier 2, lists nothing
    ("accreditation", "https://research.example/studie/", False),           # tier 3 backs nothing
    ("accreditation", "https://portal.example/vergleich/", False),          # unknown host
    ("price", "https://blog.example/x/", False),                            # blocked host
    ("next_degree", "https://www.kmk.org/master/", True),
])
def test_authority_problems(fields, key, url, ok):
    problems = authority_problems(by_key(fields)[key], url, CFG)
    assert (problems == []) is ok
    assert all(p.startswith("authority:") for p in problems)


# ---- marketing_problems ----

@pytest.mark.parametrize("value,quote,bad", [
    ("Vollzeit", "Vollzeit oder Berufsbegleitend, 100% flexibel", True),   # "100 %" matches "100%"
    ("Vollzeit", "Vollzeit, 100 % flexibel", True),
    ("einzigartig", "Das Studium ist Einzigartig", True),                  # in value, any case
    ("Vollzeit", "EXZELLENT betreut", True),
    ("beste Wahl", "Du studierst in Vollzeit", True),                      # value only
    ("Vollzeit", "Das ist die Nr. 1 unter Fernstudiengängen", True),
    ("Vollzeit", "Du studierst idealerweise in Vollzeit", False),          # whole words only
    ("Vollzeit", "Das Bestellformular steht bereit", False),
    ("359 €", "monatlich 359 €", False),
    ("1 Monat", "Du kannst 100 Tage warten", False),                       # "100" alone is fine
])
def test_marketing_problems(value, quote, bad):
    problems = marketing_problems(value, quote)
    assert bool(problems) is bad
    assert all(p.startswith("marketing:") for p in problems)


# ---- external_claim_problems ----

@pytest.mark.parametrize("key,value,bad", [
    ("funding", "BAföG und Studienkredit möglich", True),                  # PLANT
    ("degree", "B.A., staatlich anerkannte Sozialarbeiterin", True),       # PLANT
    ("degree", "Bachelor of Arts", False),
    ("funding", "Förderung durch Praxispartner", False),
    ("price", "359 €", False),
    ("public_funding", "BAföG möglich", False),     # external field may name outside things
    ("state_recognition", "staatlich anerkannt", False),
])
def test_external_claim_problems(fields, key, value, bad):
    problems = external_claim_problems(by_key(fields)[key], value)
    assert bool(problems) is bad
    assert all(p.startswith("external claim:") for p in problems)


# ---- validate_fact: planted errors and known-good ----

def test_plant_external_field_from_iu_page_rejected(sources_dir, fields):
    """PLANT: state_recognition quoted from www.iu.de."""
    r = planted("fact_external_from_iu_page")["RAW"]
    fact, problems = problems_of(r, sources_dir, fields)
    assert fact is None and any(p.startswith("authority:") for p in problems)


def test_plant_career_from_unlisted_independent_host_rejected(sources_dir, fields):
    """PLANT: career_fields from www.kmk.org, which is listed only for other fields."""
    r = planted("fact_career_wrong_independent_host")["RAW"]
    fact, problems = problems_of(r, sources_dir, fields)
    assert fact is None and any(p.startswith("authority:") for p in problems)


def test_plant_unknown_host_rejected(sources_dir, fields):
    """PLANT: host in no list; meta.json says tier 1, the URL decides."""
    r = planted("fact_unknown_host")["RAW"]
    fact, problems = problems_of(r, sources_dir, fields)
    assert fact is None and any("blocked" in p or "not allowed" in p for p in problems)


def test_plant_marketing_quote_rejected(sources_dir, fields):
    """PLANT: study_models quote with "100% flexibel"."""
    r = planted("fact_marketing_quote")["RAW"]
    fact, problems = problems_of(r, sources_dir, fields)
    assert fact is None and any(p.startswith("marketing:") for p in problems)


def test_plant_external_claim_in_funding_rejected(sources_dir, fields):
    """PLANT: funding value "BAföG und Studienkredit möglich" from iu.de."""
    r = planted("fact_external_claim_in_funding")["RAW"]
    fact, problems = problems_of(r, sources_dir, fields)
    assert fact is None and any(p.startswith("external claim:") for p in problems)


def test_plant_external_claim_in_degree_rejected(sources_dir, fields):
    """PLANT: degree value "B.A., staatlich anerkannte Sozialarbeiterin" from iu.de."""
    r = raw(field="degree", value="B.A., staatlich anerkannte Sozialarbeiterin", model=None,
            quote="B.A., staatlich anerkannte Sozialarbeiterin",
            source_id="src_iu-de_bachelor_x_abschluss")
    fact, problems = problems_of(r, sources_dir, fields)
    assert fact is None and any(p.startswith("external claim:") for p in problems)


def test_plant_marketing_in_value_rejected(sources_dir, fields):
    """PLANT: marketing phrase in the VALUE (the quote has it too)."""
    r = raw(field="content_topics", value="einzigartig", model=None,
            quote="Das Studium ist einzigartig und praxisnah",
            source_id="src_iu-de_bachelor_x_inhalte")
    fact, problems = problems_of(r, sources_dir, fields)
    assert fact is None and any(p.startswith("marketing:") for p in problems)


def test_plant_tier3_backs_nothing(sources_dir, fields):
    """PLANT: tier 3 page, listed for accreditation in the config, still backs nothing."""
    r = accreditation_raw("src_research-example_studie")
    assert problems_of(r, sources_dir, fields)[0] is None
    r2 = raw(source_id="src_research-example_studie")
    assert problems_of(r2, sources_dir, fields)[0] is None


def test_known_good_accreditation_from_independent_source(sources_dir, fields):
    fact, problems = problems_of(accreditation_raw(), sources_dir, fields)
    assert problems == [] and fact["authority"] == "external" and fact["tier"] == 2


def test_known_good_iu_price_and_clean_content(sources_dir, fields):
    assert problems_of(raw(), sources_dir, fields)[1] == []
    clean = raw(field="content_topics", value="Soziale Arbeit, Recht und Psychologie", model=None,
                quote="Inhalte: Soziale Arbeit, Recht und Psychologie",
                source_id="src_iu-de_bachelor_x_inhalte")
    assert problems_of(clean, sources_dir, fields)[1] == []
    clean_funding = raw(field="funding", value="Praxispartner übernehmen Studiengebühren",
                        model=None, quote="Praxispartner übernehmen die Studiengebühren",
                        source_id="src_iu-de_bachelor_x_finanzierung")
    assert problems_of(clean_funding, sources_dir, fields)[1] == []


def test_accepted_fact_carries_snapshot_proof(sources_dir, fields):
    """Every accepted fact carries tier, authority, page_kind, url, fetched_at, hash."""
    meta = json.loads((sources_dir / "src_iu-de_bachelor_x" / "meta.json").read_text("utf-8"))
    fact, _ = problems_of(raw(), sources_dir, fields)
    assert fact["tier"] == 1 and fact["authority"] == "iu" and fact["page_kind"] == "programme"
    assert fact["url"] == meta["url"] == "https://www.iu.de/bachelor/x/"
    assert fact["fetched_at"] == meta["fetched_at"] == NOW
    assert fact["hash"] == meta["hash"] and fact["hash"]
    ext, _ = problems_of(accreditation_raw(), sources_dir, fields)
    assert ext["page_kind"] == "external" and ext["url"].startswith("https://akkreditierungsrat.de")


# ---- build_fact_file: status, conflicts, gaps ----

def _build(raws, sources_dir, fields):
    return build_fact_file("x", raws, fields, sources_dir, CFG)


def test_known_good_high_risk_price_is_auto_accepted(sources_dir, fields):
    """No human review queue: high risk or not, a fact that passes every gate is accepted."""
    doc = _build([raw(), accreditation_raw()], sources_dir, fields)
    assert {f["field"]: f["status"] for f in doc["facts"]} == {
        "price": "auto_accepted", "accreditation": "auto_accepted"}
    assert all(f["review_reasons"] == [] for f in doc["facts"])
    assert any(f["risk"] == "high" for f in doc["facts"])


def test_plant_no_needs_review_status_ever(sources_dir, fields):
    """PLANT: statuses are only auto_accepted or conflict; reasons only ever 'conflict'."""
    raws = [raw(), accreditation_raw(), raw(field="trial_month", value="1 Monat kostenlos",
                                           quote="1 Monat kostenlos testen",
                                           source_id="src_iu-de_bachelor_x_probemonat")]
    raws += planted("fact_conflict_same_rank")["RAWS"]
    doc = _build(raws, sources_dir, fields)
    assert doc["facts"]
    for f in doc["facts"]:
        assert f["status"] in ("auto_accepted", "conflict")
        assert set(f["review_reasons"]) <= {"conflict"}
        assert (f["status"] == "conflict") == ("conflict" in f["review_reasons"])


def test_plant_same_rank_conflict_keeps_both_as_conflict(sources_dir, fields):
    """PLANT: 36 vs 48 Monate, both programme pages."""
    doc = _build(planted("fact_conflict_same_rank")["RAWS"], sources_dir, fields)
    assert [f["status"] for f in doc["facts"]] == ["conflict", "conflict"]
    assert len(doc["conflicts"]) == 1
    c = doc["conflicts"][0]
    assert c["field"] == "duration" and c["model"] == "Fernstudium Vollzeit"
    assert sorted(c["fact_ids"]) == sorted(f["id"] for f in doc["facts"])
    assert doc["rejected"] == []
    assert "duration" in {g["field"] for g in doc["gaps"]}      # a conflict is not an accepted fact


def test_plant_programme_page_overrules_iu_wide_page(sources_dir, fields):
    """PLANT: programme says 1 Monat, IU-wide says 3 Monate: programme wins."""
    doc = _build(planted("fact_conflict_rank_programme_over_iu")["RAWS"], sources_dir, fields)
    assert [(f["value"], f["status"]) for f in doc["facts"]] == [("1 Monat kostenlos",
                                                                  "auto_accepted")]
    assert doc["facts"][0]["page_kind"] == "programme"
    assert doc["conflicts"] == []
    over = [r for r in doc["rejected"] if any(p.startswith("overruled:") for p in r["problems"])]
    assert len(over) == 1 and over[0]["raw"]["source_id"] == "src_iu-de_probemonat"
    assert "trial_month" not in {g["field"] for g in doc["gaps"]}


def test_overruling_works_in_any_input_order(sources_dir, fields):
    raws = list(reversed(planted("fact_conflict_rank_programme_over_iu")["RAWS"]))
    doc = _build(raws, sources_dir, fields)
    assert [f["value"] for f in doc["facts"]] == ["1 Monat kostenlos"]


def test_same_numbers_other_wording_is_accepted_not_conflict(sources_dir, fields):
    """Variants (same numbers, other wording) are simply accepted."""
    raws = [raw(field="trial_month", value="1 Monat kostenlos", quote="1 Monat kostenlos testen",
                source_id="src_iu-de_bachelor_x_probemonat"),
            raw(field="trial_month", value="1 Monat testen", quote="1 Monat kostenlos testen",
                source_id="src_iu-de_bachelor_x_probemonat")]
    doc = _build(raws, sources_dir, fields)
    assert len(doc["facts"]) == 2 and doc["conflicts"] == []
    assert {f["status"] for f in doc["facts"]} == {"auto_accepted"}


def test_independent_sources_that_disagree_stay_conflict(sources_dir, fields):
    """Top rank (independent) disagrees with itself: no winner."""
    second = accreditation_raw("src_akkreditierungsrat-de_register_y")
    second.update(value="akkreditiert bis 2031", quote="akkreditiert bis 2031")
    raws = [accreditation_raw(), second]
    doc = _build(raws, sources_dir, fields)
    assert [f["status"] for f in doc["facts"]] == ["conflict", "conflict"]
    assert len(doc["conflicts"]) == 1


def test_gap_for_external_field_with_only_iu_proposals(sources_dir, fields):
    """Only IU's own pages say it: gap that names the missing independent source."""
    doc = _build([planted("fact_external_from_iu_page")["RAW"]], sources_dir, fields)
    assert doc["facts"] == []
    gap = {g["field"]: g for g in doc["gaps"]}["state_recognition"]
    assert gap["authority"] == "external" and "independent" in gap["reason"].lower()
    assert gap["label"] and gap["question"] == "recognition"


def test_every_gap_has_authority_and_reason(sources_dir, fields):
    doc = _build([raw()], sources_dir, fields)
    fs = by_key(fields)
    assert {g["field"] for g in doc["gaps"]} == set(fs) - {"price"}
    for g in doc["gaps"]:
        assert {"field", "label", "question", "authority", "reason"} <= set(g)
        assert g["authority"] == fs[g["field"]]["authority"] and g["reason"].strip()


def test_rejected_raws_are_listed_with_problems(sources_dir, fields):
    raws = [planted(n)["RAW"] for n in ("fact_external_from_iu_page",
                                         "fact_career_wrong_independent_host",
                                         "fact_unknown_host", "fact_marketing_quote",
                                         "fact_external_claim_in_funding")]
    doc = _build(raws + [raw()], sources_dir, fields)
    assert len(doc["facts"]) == 1 and len(doc["rejected"]) == 5
    assert all(r["problems"] for r in doc["rejected"])


# ---- merge: human decisions do not outlive the new rules ----

def test_plant_merge_drops_old_human_fact_that_fails_new_rules(fields):
    """PLANT: approved under the old rules, but external-by-IU / marketing now: dropped."""
    p = planted("fact_merge_survivor_fails_authority")
    merged = merge_with_previous(p["NEW_DOC"], p["OLD_DOC"], fields)
    ids = {f["id"] for f in merged["facts"]}
    assert "f_ext" not in ids and "f_mkt" not in ids
    assert "f_ok" in ids
    assert {"public_funding", "study_models"} <= {g["field"] for g in merged["gaps"]}
    assert "price" not in {g["field"] for g in merged["gaps"]}


# ---- decision log ----

def _logged_doc(sources_dir, fields):
    raws = [raw(), accreditation_raw(),
            planted("fact_external_from_iu_page")["RAW"],
            planted("fact_marketing_quote")["RAW"],
            planted("fact_unknown_host")["RAW"]]
    raws += planted("fact_conflict_same_rank")["RAWS"]
    raws += planted("fact_conflict_rank_programme_over_iu")["RAWS"]
    return _build(raws, sources_dir, fields)


def test_log_writes_one_line_per_decision(sources_dir, fields, tmp_path):
    doc = _logged_doc(sources_dir, fields)
    lines = log_decisions(doc, tmp_path / "dec", "x", fields)
    on_disk = load_decisions(tmp_path / "dec", "x")
    assert [d["id"] for d in lines] == [d["id"] for d in on_disk]
    assert all(d["step"] == "facts" and d["who"] == "pipeline" for d in on_disk)

    accepts = [d for d in on_disk if d["action"] == "accept"]
    ok = [f for f in doc["facts"] if f["status"] == "auto_accepted"]
    assert sorted(d["subject"] for d in accepts) == sorted(f["id"] for f in ok) and ok
    for d in accepts:
        assert {"url", "quote", "tier", "authority", "fetched_at", "hash"} <= set(d["evidence"])

    rejects = [d for d in on_disk if d["action"] == "reject"]
    assert len(rejects) == len(doc["rejected"]) >= 4
    assert len({d["subject"] for d in rejects}) == len(rejects)          # stable, unique ids
    assert all(d["evidence"]["problems"] for d in rejects)

    gap_lines = [d for d in on_disk if d["action"] == "gap"]
    assert sorted(d["subject"] for d in gap_lines) == sorted(g["field"] for g in doc["gaps"])
    assert all("authority" in d["evidence"] for d in gap_lines)


def test_log_exceptions_for_conflicts_and_top_fact_gaps(sources_dir, fields, tmp_path):
    doc = _logged_doc(sources_dir, fields)
    assert len(doc["conflicts"]) >= 1
    log_decisions(doc, tmp_path / "dec", "x", fields)
    exc = [d for d in load_decisions(tmp_path / "dec", "x") if d["action"] == "exception"]

    unresolved = [d for d in exc if d["exception_kind"] == "unresolved_conflict"]
    assert sorted(d["subject"] for d in unresolved) == sorted(
        f"conflict:{c['field']}:{c['model']}" for c in doc["conflicts"])

    high = {g["field"] for g in doc["gaps"] if by_key(fields)[g["field"]]["risk"] == "high"}
    top = [d for d in exc if d["exception_kind"] == "top_fact_gap"]
    named = {d["evidence"].get("field") or d["subject"] for d in top}   # subject = field key
    assert high and named == high and len(top) == len(high)
    assert {d["exception_kind"] for d in exc} == {"unresolved_conflict", "top_fact_gap"}


def test_plant_log_is_idempotent(sources_dir, fields, tmp_path):
    """PLANT: a second run with the same doc must not add lines or open exceptions."""
    doc = _logged_doc(sources_dir, fields)
    first = log_decisions(doc, tmp_path / "dec", "x", fields)
    before = (tmp_path / "dec" / "x.jsonl").read_text(encoding="utf-8")
    open_before = len(open_exceptions(load_decisions(tmp_path / "dec", "x")))
    second = log_decisions(doc, tmp_path / "dec", "x", fields)
    assert first and second == []
    assert (tmp_path / "dec" / "x.jsonl").read_text(encoding="utf-8") == before
    assert len(open_exceptions(load_decisions(tmp_path / "dec", "x"))) == open_before > 0


def test_log_new_gap_after_rerun_adds_only_the_new_line(sources_dir, fields, tmp_path):
    doc = _build([raw(), accreditation_raw()], sources_dir, fields)
    log_decisions(doc, tmp_path / "dec", "x", fields)
    n = len(load_decisions(tmp_path / "dec", "x"))
    doc2 = _build([raw()], sources_dir, fields)             # accreditation gone: now a gap
    written = log_decisions(doc2, tmp_path / "dec", "x", fields)
    assert written and len(load_decisions(tmp_path / "dec", "x")) == n + len(written)
    assert "accreditation" in {d["subject"] for d in written if d["action"] == "gap"}


def test_plant_log_never_writes_empty_reason(sources_dir, fields, tmp_path):
    """PLANT: rejected raw with no problems, gap with empty reason: reason is still filled."""
    doc = planted("fact_decision_empty_reason")["DOC"]
    lines = log_decisions(doc, tmp_path / "dec", "x", fields)
    assert lines
    for d in lines + load_decisions(tmp_path / "dec", "x"):
        assert isinstance(d["reason"], str) and d["reason"].strip()


def test_log_reasons_are_plain_words(sources_dir, fields, tmp_path):
    doc = _logged_doc(sources_dir, fields)
    lines = log_decisions(doc, tmp_path / "dec", "x", fields)
    for d in lines:
        assert len(d["reason"].split()) >= 4, d
        assert not d["reason"].lstrip().startswith(("authority:", "marketing:", "scope:"))
