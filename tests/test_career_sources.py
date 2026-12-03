"""Phase B part 3 (docs/fact_model.md §3-4, decisions Q2-Q4, 2026-12-03), written BEFORE the code.

- New hosts (Q4 "Yes, all four"): Statistik der BA, IAB, BIBB, Destatis, each with publisher,
  licence and the fields it may prove.
- Three external career fields: career_pay (Entgeltatlas median), career_demand (BA shortage
  analysis), career_future (IAB / BIBB). Each is a statistic: it needs a "Stand" date.
- Q2: a pay figure only when BERUFENET names the occupation for the study subject, framed as the
  market median. Rule in code for any programme (no per-programme look-up): a career_pay,
  career_demand or career_future fact must name a job that a live career_fields fact names;
  career_pay must say "Median". Otherwise it is rejected with the reason.
- Every career field has a source rule (search, topic, or disabled with a reason), so a gap
  always says why. Fixtures only.
"""
from pathlib import Path

import yaml

from pipeline.facts import career_link, load_fields

ROOT = Path(__file__).resolve().parent.parent
NEW = ("career_pay", "career_demand", "career_future")
NEW_HOSTS = {"statistik.arbeitsagentur.de": "career_demand", "job-futuromat.iab.de": "career_future",
             "www.iab.de": "career_future", "www.bibb.de": "career_future",
             "www.destatis.de": "career_pay"}


def _cfg(name):
    return yaml.safe_load((ROOT / "config" / name).read_text(encoding="utf-8"))


# ---------------- config ----------------

def test_new_hosts_are_tier_2_with_publisher_and_field():
    src = _cfg("sources.yaml")
    for host, field in NEW_HOSTS.items():
        assert host in src["tiers"][2]["domains"], host
        assert src["publishers"][host]["publisher"], host
        assert field in src["independent_fields"][host], host
    # BERUFENET shares web.arbeitsagentur.de: its pages must not be asked for pay (Q2)
    assert "career_pay" not in src["independent_fields"]["web.arbeitsagentur.de"]


def test_career_fields_are_external_statistics_owned_by_independent_pages():
    by = {f["key"]: f for f in load_fields()}
    for k in NEW:
        f = by[k]
        assert f["authority"] == "external" and f["question"] == "career"
        assert f["owner_pages"] == ["independent"]
        assert f.get("needs_data_as_of") is True and f.get("needs_named_job") is True


def test_some_real_field_needs_a_data_date():
    """The Stand rule runs on real config, not only on test-injected fields."""
    assert {f["key"] for f in load_fields() if f.get("needs_data_as_of")} >= set(NEW)


def test_every_career_field_has_a_source_rule():
    rules = _cfg("source_rules.yaml")["rules"]
    assert fields_without_rule(rules, NEW) == []
    for r in rules:
        if set(r["fields"]) & set(NEW) and r["kind"] == "disabled":
            assert r.get("reason"), r["id"]


def fields_without_rule(rules, keys):
    covered = {k for r in rules for k in r["fields"]}
    return [k for k in keys if k not in covered]


def test_planted_career_field_without_rule_is_caught():
    assert fields_without_rule([{"fields": ["career_pay"]}], NEW) == ["career_demand",
                                                                       "career_future"]


# ---------------- Q2: the job must be named by BERUFENET ----------------

def _f(fid, field, value, status="auto_accepted"):
    return {"id": fid, "field": field, "value": value, "status": status, "owner": "independent"}


JOB = _f("job", "career_fields", "Psychologe/Psychologin")


def test_pay_for_a_berufenet_job_framed_as_median_is_kept():
    pay = _f("pay", "career_pay",
             "Median aller Vollzeitbeschäftigten im Beruf Psychologe/Psychologin: 5.012 € brutto")
    kept, rejected = career_link([JOB, pay], load_fields())
    assert {f["id"] for f in kept} == {"job", "pay"} and rejected == []


def test_planted_pay_for_a_job_berufenet_does_not_name_is_rejected():
    pay = _f("pay", "career_pay", "Median aller Vollzeitbeschäftigten im Beruf Pilot/in: 9.000 €")
    kept, rejected = career_link([JOB, pay], load_fields())
    assert [f["id"] for f in kept] == ["job"]
    assert "BERUFENET" in rejected[0]["problems"][0]


def test_planted_pay_not_framed_as_median_is_rejected():
    pay = _f("pay", "career_pay", "Psychologe/Psychologin verdient 5.012 € brutto")
    kept, rejected = career_link([JOB, pay], load_fields())
    assert [f["id"] for f in kept] == ["job"] and "Median" in rejected[0]["problems"][0]


def test_planted_no_career_fields_means_no_pay():
    pay = _f("pay", "career_pay",
             "Median aller Vollzeitbeschäftigten im Beruf Psychologe/Psychologin: 5.012 €")
    kept, rejected = career_link([pay], load_fields())
    assert kept == [] and len(rejected) == 1


def test_rejected_career_field_does_not_count_as_named():
    pay = _f("pay", "career_demand", "Engpass im Beruf Psychologe/Psychologin")
    kept, _ = career_link([{**JOB, "status": "rejected"}, pay], load_fields())
    assert kept == [{**JOB, "status": "rejected"}]


def test_demand_and_future_need_the_named_job_too():
    demand = _f("d", "career_demand", "Engpassberuf: Psychologe/Psychologin")
    future = _f("u", "career_future", "Substituierbarkeitspotenzial Pilot/in 20 %")
    kept, rejected = career_link([JOB, demand, future], load_fields())
    assert {f["id"] for f in kept} == {"job", "d"} and len(rejected) == 1


def test_other_fields_pass_untouched():
    other = _f("p", "price", "359 € im Monat")
    assert career_link([other], load_fields()) == ([other], [])
