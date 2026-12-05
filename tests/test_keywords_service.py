"""pipeline.keywords service: candidates from templates + facts, pick, validate, run.

Fixtures are tiny and fake (programme slug "x", name "X-Kurs"). Planted errors are built inline
in this file; each is marked PLANTED with what it plants.
"""
import copy
from pathlib import Path
import json

import pytest

from pipeline.decisions import load_decisions
from pipeline.fetch import write_snapshot
from pipeline.keywords.candidates import build_candidates
from pipeline.keywords.pick import backing, pick_keywords
from pipeline.keywords.service import run_keywords, validate_keyword_file
from pipeline.keywords.volume import NoVolumeProvider, apply_volumes

ALLOWED = ["approved", "auto_accepted"]
SECTION_KEYS = {"hero", "why", "why_iu", "models", "admission", "cost_time", "recognition", "content", "lead", "contact"}   # overview basics 2026-12-04
PROG = {"slug": "x", "name": "X-Kurs", "degree": "B.A."}
NOW = "2026-12-02T10:00:00Z"

TEMPLATES = {
    "topics": {
        "admission": {"section": "admission", "hints": ["abitur", "nc", "zulassung"]},
        "cost": {"section": "cost_time", "hints": ["kosten", "gebühr"]},
        "basics": {"section": "hero", "hints": []},
    },
    "templates": [
        {"pattern": "{name} studieren", "topic": "basics", "search_intent": "commercial",
         "target": "title", "primary_candidate": True, "needs": [{"field": "study_models"}]},
        {"pattern": "{name} fernstudium", "topic": "basics", "search_intent": "commercial",
         "target": "heading",
         "needs": [{"field": "study_models", "value_contains": "Fernstudium"}]},
        {"pattern": "{name} studieren ohne abitur", "topic": "admission",
         "search_intent": "transactional", "target": "section",
         "needs": [{"field": "admission_ohne_abitur"}]},
        {"pattern": "Kann ich {Name} ohne Abitur studieren?", "topic": "admission",
         "search_intent": "transactional", "target": "faq",
         "needs": [{"field": "admission_ohne_abitur"}]},
        {"pattern": "{name} kosten", "topic": "cost", "search_intent": "commercial",
         "target": "section", "needs": [{"field": "price"}]},
        {"pattern": "{name} dual", "topic": "basics", "search_intent": "commercial",
         "target": "heading",
         "needs": [{"field": "study_models", "value_contains": "Dual"}]},
    ],
    "limits": {"max_secondary": 5, "max_long_tail": 10},
    "intent_weight": {"transactional": 3, "commercial": 2, "informational": 1, "navigational": 1},
}


def fact(fid, field, value, status="approved"):
    return {"id": fid, "field": field, "value": value, "quote": f"{field}: {value}",
            "source_id": "src_x", "model": None, "status": status, "programme": "x"}


FACTS = [
    fact("f_models", "study_models", "Fernstudium, Vollzeit"),
    fact("f_abi", "admission_ohne_abitur", "ja"),
    fact("f_price", "price", "100 Euro", status="needs_review"),   # not usable
    fact("f_trial", "trial_month", "1 Monat"),
]


def faq_html(*questions):
    items = ",".join('{"@type":"Question","name":"%s","acceptedAnswer":{"text":"Ja."}}' % q
                     for q in questions)
    return ('<html><body><h1>Seite</h1><script type="application/ld+json">'
            '{"@type":"FAQPage","mainEntity":[%s]}</script></body></html>' % items)


@pytest.fixture
def sources(tmp_path):
    d = tmp_path / "sources"
    write_snapshot(d, "https://example.test/x", faq_html(
        "Wie hoch ist die Gebühr im X-Kurs?",
        "Wie lange dauert der X-Kurs?",                      # no topic hint -> skipped
        "KANN ich x-kurs ohne Abitur studieren?"),           # duplicate of template (case-insens.)
        "2026-12-01", 1, extra={"programme": "x"})
    write_snapshot(d, "https://example.test/other", faq_html("Welche Zulassung hat Y-Kurs?"),
                   "2026-12-01", 1, extra={"programme": "other"})
    return d


@pytest.fixture
def facts_path(tmp_path):
    p = tmp_path / "facts.json"
    p.write_text(json.dumps({"programme": "x", "facts": FACTS}), encoding="utf-8")
    return p


def run(tmp_path, sources, facts_path, provider=None, templates=None, **kw):
    return run_keywords(
        PROG, facts_path=facts_path, sources_dir=sources, templates=templates or TEMPLATES,
        section_keys=SECTION_KEYS, allowed_statuses=ALLOWED, provider=provider or NoVolumeProvider(),
        out_dir=tmp_path / "out", decisions_dir=tmp_path / "dec", now=NOW, **kw)


# ---------- validate_keyword_file helpers ----------

def kw(keyword="x-kurs studieren", priority="primary", **over):
    base = {"keyword": keyword, "topic": "basics", "search_intent": "commercial",
            "volume": None, "volume_source": "none", "target": "title", "section": "head",
            "priority": priority, "source": "template:{name} studieren", "must_appear": True,
            "decision_id": "d_" + keyword, "fact_ids": ["f_models"]}
    base.update(over)
    return base


def decision(keyword, fact_ids=("f_models",), **over):
    d = {"id": "d_" + keyword, "step": "seo", "action": "pick", "subject": keyword,
         "evidence": {"fact_ids": list(fact_ids)}}
    d.update(over)
    return d


def doc(*keywords):
    return {"programme": "x", "decided_at": NOW, "keywords": list(keywords)}


def check(d, decisions=None, facts=None):
    if decisions is None:
        decisions = [decision(k["keyword"]) for k in d["keywords"]]
    return validate_keyword_file(d, SECTION_KEYS, decisions, FACTS if facts is None else facts,
                                 ALLOWED)


def has(problems, *words):
    return any(all(w.lower() in p.lower() for w in words) for p in problems)


# ---------- volume ----------

class Fake:
    def __init__(self, name, result):
        self.name, self._r = name, result

    def lookup(self, keywords):
        return self._r(keywords) if callable(self._r) else self._r


def test_no_volume_provider_returns_none_for_all():
    p = NoVolumeProvider()
    assert p.name == "none"
    assert p.lookup(["a", "b"]) == {"a": None, "b": None}


def test_apply_volumes_sets_volume_and_source():
    out = apply_volumes([{"keyword": "a"}, {"keyword": "b"}],
                        Fake("fake", {"a": 50, "b": None}))
    assert [(c["volume"], c["volume_source"]) for c in out] == [(50, "fake"), (None, "fake")]


def test_apply_volumes_none_provider_gives_none_and_none_source():
    out = apply_volumes([{"keyword": "a"}], NoVolumeProvider())
    assert out[0]["volume"] is None and out[0]["volume_source"] == "none"


def test_planted_invented_volume_from_none_provider_raises():
    # PLANTED: provider "none" returns 1200 = an invented number.
    with pytest.raises(ValueError):
        apply_volumes([{"keyword": "a"}], Fake("none", {"a": 1200}))


@pytest.mark.parametrize("bad", ["viel", -5, 3.5, True])
def test_planted_bad_volume_types_raise(bad):
    # PLANTED: volume that is not a non-negative int (str, negative, float, bool).
    with pytest.raises(ValueError):
        apply_volumes([{"keyword": "a"}], Fake("fake", {"a": bad}))


def test_planted_provider_returns_unasked_keyword():
    # PLANTED: provider answers for a keyword nobody asked for.
    with pytest.raises(ValueError):
        apply_volumes([{"keyword": "a"}], Fake("fake", {"a": 1, "zzz": 2}))


def test_planted_provider_misses_keyword():
    # PLANTED: provider leaves out a requested keyword.
    with pytest.raises(ValueError):
        apply_volumes([{"keyword": "a"}, {"keyword": "b"}], Fake("fake", {"a": 1}))


# ---------- candidates ----------

def test_build_candidates_from_templates(tmp_path):
    cands = build_candidates(PROG, TEMPLATES, tmp_path / "none")
    by = {c["keyword"]: c for c in cands}
    assert set(by) >= {"x-kurs studieren", "x-kurs fernstudium", "Kann ich X-Kurs ohne Abitur studieren?"}
    t = by["x-kurs studieren"]
    assert (t["section"], t["topic"], t["target"], t["primary_candidate"]) == ("head", "basics", "title", True)
    assert t["source"] == "template:{name} studieren"
    assert by["x-kurs fernstudium"]["section"] == "hero"
    assert by["x-kurs fernstudium"]["needs"] == [{"field": "study_models", "value_contains": "Fernstudium"}]
    assert by["x-kurs fernstudium"]["primary_candidate"] is False


def test_build_candidates_faq_from_own_snapshot_only(sources):
    cands = build_candidates(PROG, TEMPLATES, sources)
    kws = {c["keyword"].lower() for c in cands}
    assert "wie hoch ist die gebühr im x-kurs?" in kws
    assert "welche zulassung hat y-kurs?" not in kws          # other programme ignored
    assert "wie lange dauert der x-kurs?" not in kws          # no topic matches
    faq = next(c for c in cands if c["keyword"].startswith("Wie hoch"))
    assert (faq["target"], faq["search_intent"], faq["topic"], faq["section"]) == (
        "faq", "informational", "cost", "cost_time")
    assert faq["needs_mode"] == "any"
    # cost_time also holds time fields: only the cost topic's fields answer a cost question
    assert {n["field"] for n in faq["needs"]} == {"price", "funding", "public_funding"}
    assert faq["source"].startswith("src_")


def test_build_candidates_template_needs_mode_defaults_to_all(tmp_path):
    c = build_candidates(PROG, TEMPLATES, tmp_path / "none")[0]
    assert c["needs_mode"] == "all"


def test_build_candidates_drops_case_insensitive_duplicates_first_wins(sources):
    cands = build_candidates(PROG, TEMPLATES, sources)
    same = [c for c in cands if c["keyword"].lower() == "kann ich x-kurs ohne abitur studieren?"]
    assert len(same) == 1 and same[0]["source"].startswith("template:")


# ---------- backing / pick ----------

def cand(keyword, needs, **over):
    c = {"keyword": keyword, "topic": "admission", "search_intent": "commercial",
         "target": "section", "section": "admission", "needs": needs,
         "primary_candidate": False, "needs_mode": "all", "source": "template:p",
         "volume": None, "volume_source": "none"}
    c.update(over)
    return c


def test_backing_returns_fact_ids_of_usable_facts():
    c = cand("k", [{"field": "study_models"}])
    assert backing(c, FACTS, ALLOWED) == ["f_models"]


def test_planted_needs_review_fact_does_not_back():
    # PLANTED: only fact for the field is needs_review (also rejected).
    c = cand("k", [{"field": "price"}])
    assert backing(c, FACTS, ALLOWED) == []
    rej = [fact("f_r", "price", "5", status="rejected")]
    assert backing(c, rej, ALLOWED) == []


def test_planted_value_contains_not_matched_is_not_backed():
    # PLANTED: fact exists but its value lacks the required text.
    c = cand("k", [{"field": "study_models", "value_contains": "Dual"}])
    assert backing(c, FACTS, ALLOWED) == []


def test_backing_value_contains_is_case_insensitive():
    c = cand("k", [{"field": "study_models", "value_contains": "fernSTUDIUM"}])
    assert backing(c, FACTS, ALLOWED) == ["f_models"]


def test_backing_all_vs_any_mode():
    needs = [{"field": "study_models"}, {"field": "price"}]
    assert backing(cand("k", needs, needs_mode="all"), FACTS, ALLOWED) == []
    assert backing(cand("k", needs, needs_mode="any"), FACTS, ALLOWED) == ["f_models"]


def test_pick_one_primary_only_backed_and_unbacked_go_to_gaps():
    cands = [
        cand("p1", [{"field": "price"}], primary_candidate=True, target="title", section="head"),
        cand("p2", [{"field": "study_models"}], primary_candidate=True, target="title",
             section="head", search_intent="informational"),
        cand("p3", [{"field": "study_models"}], primary_candidate=True, target="title",
             section="head", search_intent="transactional"),
    ]
    picked, gaps = pick_keywords(cands, FACTS, TEMPLATES, ALLOWED)
    prim = [p for p in picked if p["priority"] == "primary"]
    assert [p["keyword"] for p in prim] == ["p3"]                 # best-scoring backed one
    assert prim[0]["must_appear"] is True and prim[0]["section"] == "head"
    assert "p1" in [g["keyword"] for g in gaps]
    assert next(g for g in gaps if g["keyword"] == "p1")["missing_fields"] == ["price"]


def test_no_backed_primary_means_no_primary_no_fallback():
    cands = [cand("p1", [{"field": "price"}], primary_candidate=True, target="title", section="head"),
             cand("s1", [{"field": "study_models"}], section="hero", topic="basics")]
    picked, _ = pick_keywords(cands, FACTS, TEMPLATES, ALLOWED)
    assert [p["priority"] for p in picked] == ["secondary"]


def test_pick_secondary_best_per_section_rest_long_tail_and_limits():
    t = copy.deepcopy(TEMPLATES)
    t["limits"] = {"max_secondary": 1, "max_long_tail": 1}
    cands = [
        cand("a-admission", [{"field": "study_models"}], search_intent="transactional"),
        cand("b-admission", [{"field": "study_models"}], search_intent="informational"),
        cand("c-hero", [{"field": "study_models"}], section="hero", topic="basics"),
        cand("d-faq", [{"field": "study_models"}], target="faq", section="admission",
             search_intent="informational"),
    ]
    picked, _ = pick_keywords(cands, FACTS, t, ALLOWED)
    sec = [p["keyword"] for p in picked if p["priority"] == "secondary"]
    lt = [p for p in picked if p["priority"] == "long_tail"]
    assert sec == ["a-admission"] and len(lt) == 1 and len(picked) == 2
    assert all(p["must_appear"] is (p["target"] == "faq") for p in lt)


def test_pick_tie_broken_alphabetically_and_deterministic():
    cands = [cand("zebra", [{"field": "study_models"}]), cand("apfel", [{"field": "study_models"}])]
    a, _ = pick_keywords(cands, FACTS, TEMPLATES, ALLOWED)
    b, _ = pick_keywords(list(reversed(cands)), FACTS, TEMPLATES, ALLOWED)
    assert [p["keyword"] for p in a if p["priority"] == "secondary"] == ["apfel"]
    assert a == b


def test_pick_score_formula():
    picked, _ = pick_keywords([cand("k", [{"field": "study_models"}], search_intent="transactional")],
                              FACTS, TEMPLATES, ALLOWED)
    assert picked[0]["score"] == 31 and picked[0]["fact_ids"] == ["f_models"]


# ---------- validate_keyword_file ----------

def test_valid_doc_has_no_problems():
    d = doc(kw(), kw("x-kurs fernstudium", "secondary", target="heading", section="hero",
                    source="template:y"))
    assert check(d) == []


def test_valid_doc_real_provider_with_no_data_is_ok():
    d = doc(kw(volume=None, volume_source="semrush"))
    assert check(d) == []


def test_planted_invented_volume_with_none_source_flagged():
    # PLANTED: volume 1200 while volume_source is "none".
    assert has(check(doc(kw(volume=1200, volume_source="none"))), "volume")


@pytest.mark.parametrize("bad", ["viel", -5, 3.5, True])
def test_planted_bad_volume_in_file_flagged(bad):
    # PLANTED: volume of wrong type/range in the file.
    assert has(check(doc(kw(volume=bad, volume_source="semrush"))), "volume")


def test_planted_keyword_without_facts_in_decision_flagged():
    # PLANTED: decision evidence has no fact ids (keyword with no fact behind it).
    d = doc(kw())
    assert has(check(d, [decision("x-kurs studieren", fact_ids=())]), "fact")


def test_planted_keyword_backed_by_needs_review_fact_flagged():
    # PLANTED: decision cites a fact that is needs_review.
    d = doc(kw())
    assert has(check(d, [decision("x-kurs studieren", fact_ids=("f_price",))]), "f_price")


def test_planted_keyword_backed_by_unknown_fact_flagged():
    # PLANTED: decision cites a fact id that does not exist.
    d = doc(kw())
    assert has(check(d, [decision("x-kurs studieren", fact_ids=("f_nope",))]), "f_nope")


def test_planted_decision_id_missing_flagged():
    # PLANTED: field decision_id absent.
    k = kw()
    del k["decision_id"]
    assert has(check(doc(k), []), "decision_id")


def test_planted_decision_id_unknown_flagged():
    # PLANTED: decision_id not in the log.
    assert has(check(doc(kw(decision_id="d_ghost")), [decision("x-kurs studieren")]), "d_ghost")


@pytest.mark.parametrize("over", [{"subject": "anderes keyword"}, {"action": "gap"}, {"step": "facts"}])
def test_planted_decision_subject_action_step_mismatch_flagged(over):
    # PLANTED: the decision exists but is about another keyword / is a gap / is another step.
    d = doc(kw())
    assert check(d, [decision("x-kurs studieren", **over)]) != []


def test_planted_two_primaries_flagged():
    # PLANTED: two keywords with priority primary.
    d = doc(kw(), kw("zweites", "primary"))
    assert has(check(d), "primary")


def test_planted_section_sidebar_flagged():
    # PLANTED: section "sidebar" is not a page section.
    assert has(check(doc(kw(section="sidebar"))), "section")


def test_planted_target_footer_flagged():
    # PLANTED: target "footer" is not an allowed target.
    assert has(check(doc(kw(target="footer"))), "target")


def test_planted_empty_source_flagged():
    # PLANTED: keyword without a source.
    assert has(check(doc(kw(source=""))), "source")


def test_planted_duplicate_keyword_flagged():
    # PLANTED: same keyword twice.
    d = doc(kw(), kw("x-kurs studieren", "secondary"))
    assert has(check(d), "duplicate")


def test_planted_missing_field_and_bad_enums_flagged():
    # PLANTED: missing must_appear; bad topic; bad search_intent; bad priority.
    k = kw()
    del k["must_appear"]
    assert has(check(doc(k)), "must_appear")
    assert has(check(doc(kw(topic="wetter"))), "topic")
    assert has(check(doc(kw(search_intent="lustig"))), "search_intent")
    assert has(check(doc(kw(priority="tertiary"))), "priority")


# ---------- run_keywords end to end ----------

def test_run_writes_valid_file_with_at_most_one_primary(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path)
    f = tmp_path / "out" / "x.json"
    assert f.exists() and json.loads(f.read_text(encoding="utf-8")) == d
    assert d["programme"] == "x" and d["decided_at"] == NOW
    prios = [k["priority"] for k in d["keywords"]]
    assert prios.count("primary") == 1
    order = {"primary": 0, "secondary": 1, "long_tail": 2}
    assert prios == sorted(prios, key=order.get)
    decs = load_decisions(tmp_path / "dec", "x")
    assert validate_keyword_file(d, SECTION_KEYS, decs, FACTS, ALLOWED) == []


def test_run_decision_ids_exist_in_seo_log(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path)
    by_id = {x["id"]: x for x in load_decisions(tmp_path / "dec", "x")}
    for k in d["keywords"]:
        dec = by_id[k["decision_id"]]
        assert (dec["step"], dec["action"], dec["subject"], dec["who"]) == (
            "seo", "pick", k["keyword"], "pipeline")
        assert dec["evidence"]["fact_ids"]


def test_run_without_provider_volume_is_none_everywhere_and_gap_logged(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path)
    assert all(k["volume"] is None and k["volume_source"] == "none" for k in d["keywords"])
    gaps = [x for x in load_decisions(tmp_path / "dec", "x")
            if x["subject"] == "search_volume"]
    assert len(gaps) == 1 and gaps[0]["action"] == "gap" and gaps[0]["step"] == "seo"
    assert gaps[0]["reason"].strip()


def test_run_unbacked_template_is_gap_decision_not_in_file(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path)
    assert "x-kurs kosten" not in [k["keyword"] for k in d["keywords"]]
    gap = next(x for x in load_decisions(tmp_path / "dec", "x") if x["subject"] == "x-kurs kosten")
    assert gap["action"] == "gap" and gap["evidence"]["missing_fields"] == ["price"]


def test_run_faq_from_own_snapshot_picked_other_programme_ignored(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path)
    kws = {k["keyword"].lower(): k for k in d["keywords"]}
    # since 2026-12-04 the trial month is a why_iu fact, not a cost fact: no cost fact of the
    # fixture answers „Gebühr" (no price fact), so the own-snapshot question isn't picked
    assert "wie hoch ist die gebühr im x-kurs?" not in kws
    assert "welche zulassung hat y-kurs?" not in kws
    assert all("y-kurs" not in x["subject"].lower() for x in load_decisions(tmp_path / "dec", "x"))


def test_run_second_run_adds_no_decisions(tmp_path, sources, facts_path):
    d1 = run(tmp_path, sources, facts_path)
    p = tmp_path / "dec" / "x.jsonl"
    before = p.read_text(encoding="utf-8")
    d2 = run(tmp_path, sources, facts_path)
    assert p.read_text(encoding="utf-8") == before
    assert d1 == d2


def test_run_no_backed_primary_gives_zero_primaries_and_valid(tmp_path, sources, facts_path):
    t = copy.deepcopy(TEMPLATES)
    t["templates"][0]["needs"] = [{"field": "price"}]            # primary now unbacked
    d = run(tmp_path, sources, facts_path, templates=t)
    assert [k for k in d["keywords"] if k["priority"] == "primary"] == []
    decs = load_decisions(tmp_path / "dec", "x")
    assert validate_keyword_file(d, SECTION_KEYS, decs, FACTS, ALLOWED) == []


def test_run_reason_is_nonempty_and_names_a_backing_field(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path)
    by_id = {x["id"]: x for x in load_decisions(tmp_path / "dec", "x")}
    facts_by_id = {f["id"]: f for f in FACTS}
    for k in d["keywords"]:
        dec = by_id[k["decision_id"]]
        fields = [facts_by_id[i]["field"] for i in dec["evidence"]["fact_ids"]]
        assert dec["reason"].strip()
        assert any(f in dec["reason"] for f in fields), dec["reason"]


def test_run_invalid_result_raises_and_writes_nothing(tmp_path, sources, facts_path):
    # PLANTED: provider invents a volume under the name "none" -> run must refuse.
    bad = Fake("none", lambda ks: {k: 1200 for k in ks})
    with pytest.raises(ValueError):
        run(tmp_path, sources, facts_path, provider=bad)
    assert not (tmp_path / "out" / "x.json").exists()


def test_run_with_real_provider_volume_is_carried_into_file(tmp_path, sources, facts_path):
    prov = Fake("fake", lambda ks: {k: (500 if k == "x-kurs studieren" else None) for k in ks})
    d = run(tmp_path, sources, facts_path, provider=prov)
    prim = next(k for k in d["keywords"] if k["priority"] == "primary")
    assert (prim["volume"], prim["volume_source"]) == (500, "fake")
    # Some keywords have no volume from the real provider: logged as a gap naming that provider.
    gap = [x for x in load_decisions(tmp_path / "dec", "x") if x["subject"] == "search_volume"]
    assert len(gap) == 1 and gap[0]["evidence"]["provider"] == "fake"
    assert "No keyword data source is connected" not in gap[0]["reason"]


def test_planted_template_with_unknown_topic_raises(tmp_path):
    # PLANTED: template names a topic that has no section.
    t = copy.deepcopy(TEMPLATES)
    t["templates"].append({"pattern": "iu {name}", "topic": "wetter", "search_intent": "navigational",
                           "target": "meta", "needs": [{"field": "degree"}]})
    with pytest.raises(ValueError, match="wetter"):
        build_candidates(PROG, t, tmp_path / "none")


def test_real_templates_file_builds():
    import yaml
    from pipeline.keywords.candidates import ROOT
    t = yaml.safe_load((ROOT / "config" / "keyword_templates.yaml").read_text(encoding="utf-8"))
    cands = build_candidates(PROG, t, ROOT / "does-not-exist")
    from pipeline.keywords.candidates import not_for_degree
    excluded = not_for_degree(PROG["degree"])          # PROG is a Bachelor
    expected = [x for x in t["templates"]
                if "bachelor" in x.get("degrees", ["bachelor"])
                and not any(n["field"] in excluded for n in x["needs"])]
    assert len(cands) == len(expected)


def test_planted_faq_question_needs_a_fact_that_answers_it(tmp_path):
    # PLANTED: "how long" question while only an exam fact exists -> must not be backed.
    t = copy.deepcopy(TEMPLATES)
    t["topics"]["time_model"] = {"section": "time_model",
                                 "hints": {"lange": ["duration"], "prüfung": ["exam_format"]}}
    d = tmp_path / "s"
    write_snapshot(d, "https://example.test/x2", faq_html("Wie lange studiert man X-Kurs?"),
                   "2026-12-01", 1, extra={"programme": "x"})
    c = next(c for c in build_candidates(PROG, t, d) if c["keyword"].startswith("Wie lange"))
    assert c["needs"] == [{"field": "duration"}]
    facts = [fact("f_exam", "exam_format", "online")]
    assert backing(c, facts, ALLOWED) == []


def test_keyword_no_longer_picked_is_logged_as_drop(tmp_path, sources, facts_path):
    # PLANTED: a keyword picked in run 1 disappears in run 2; the log must not keep it as "pick".
    from pipeline.decisions import latest
    run(tmp_path, sources, facts_path)
    t = copy.deepcopy(TEMPLATES)
    t["templates"] = [x for x in t["templates"] if x["pattern"] != "{name} fernstudium"]
    run(tmp_path, sources, facts_path, templates=t)
    now = latest(load_decisions(tmp_path / "dec", "x"))
    assert now["x-kurs fernstudium"]["action"] == "drop"


def test_planted_failed_check_writes_no_decisions(tmp_path, sources, facts_path):
    # PLANTED: page has no "hero" section -> file check fails -> neither log nor file written.
    with pytest.raises(ValueError, match="section"):
        run_keywords(PROG, facts_path=facts_path, sources_dir=sources, templates=TEMPLATES,
                     section_keys=SECTION_KEYS - {"hero"}, allowed_statuses=ALLOWED,
                     provider=NoVolumeProvider(), out_dir=tmp_path / "out",
                     decisions_dir=tmp_path / "dec", now=NOW)
    assert not (tmp_path / "dec" / "x.jsonl").exists()
    assert not (tmp_path / "out" / "x.json").exists()


def test_backed_but_over_limit_is_logged_as_skip(tmp_path, sources, facts_path):
    from pipeline.decisions import latest
    t = copy.deepcopy(TEMPLATES)
    t["limits"] = {"max_secondary": 0, "max_long_tail": 0}
    run(tmp_path, sources, facts_path, templates=t)
    now = latest(load_decisions(tmp_path / "dec", "x"))
    assert now["x-kurs fernstudium"]["action"] == "skip"


def test_planted_hint_inside_another_word_does_not_match(tmp_path):
    # PLANTED: "nc" inside "Chancen" must not make it an admission question.
    d = tmp_path / "s"
    write_snapshot(d, "https://example.test/x3", faq_html("Welche Chancen bietet der X-Kurs?"),
                   "2026-12-01", 1, extra={"programme": "x"})
    assert not any(c["keyword"].startswith("Welche Chancen")
                   for c in build_candidates(PROG, TEMPLATES, d))


def test_rerun_without_changes_keeps_decided_at(tmp_path, sources, facts_path):
    kwargs = dict(facts_path=facts_path, sources_dir=sources, templates=TEMPLATES,
                  section_keys=SECTION_KEYS, allowed_statuses=ALLOWED, provider=NoVolumeProvider(),
                  out_dir=tmp_path / "out", decisions_dir=tmp_path / "dec")
    d1 = run_keywords(PROG, **kwargs)
    d2 = run_keywords(PROG, **kwargs)
    assert d1 == d2


def test_planted_decision_id_not_latest_flagged():
    # PLANTED: file points at an old pick; a later decision (drop) is the one that counts.
    d = doc(kw())
    old = decision("x-kurs studieren")
    newer = {"id": "d_new", "step": "seo", "action": "drop", "subject": "x-kurs studieren",
             "evidence": {}}
    assert has(check(d, [old, newer]), "latest")


def test_value_contains_also_matches_the_facts_study_model():
    c = cand("k", [{"field": "study_models", "value_contains": "Fernstudium"}])
    f = [dict(fact("f_m", "study_models", "Vollzeit, Teilzeit I"), model="Fernstudium")]
    assert backing(c, f, ALLOWED) == ["f_m"]


def test_stale_gap_of_removed_candidate_is_dropped(tmp_path, sources, facts_path):
    # PLANTED: a gap from run 1 whose template is removed must not stay the current decision.
    from pipeline.decisions import latest
    run(tmp_path, sources, facts_path)
    t = copy.deepcopy(TEMPLATES)
    t["templates"] = [x for x in t["templates"] if x["pattern"] != "{name} kosten"]
    run(tmp_path, sources, facts_path, templates=t)
    assert latest(load_decisions(tmp_path / "dec", "x"))["x-kurs kosten"]["action"] == "drop"


# ---------- backing must state the promise (state recognition) ----------

def test_planted_institution_fact_does_not_back_degree_promise():
    # PLANTED: "IU ist staatlich anerkannt" is about the university, not the degree.
    c = cand("x-kurs staatlich anerkannt",
             [{"field": "state_recognition",
               "value_contains_any": ["Abschluss", "Abschlüsse", "Bachelor", "Studiengang"]}])
    assert backing(c, [fact("f_iu", "state_recognition", "IU ist staatlich anerkannt")], ALLOWED) == []
    ok = fact("f_deg", "state_recognition", "Staatlich anerkannter Bachelor-Abschluss")
    assert backing(c, [ok], ALLOWED) == ["f_deg"]


def test_real_templates_state_recognition_needs_degree_wording():
    import yaml
    from pipeline.keywords.candidates import ROOT
    t = yaml.safe_load((ROOT / "config" / "keyword_templates.yaml").read_text(encoding="utf-8"))
    for tpl in t["templates"]:
        for n in tpl["needs"]:
            if n["field"] == "state_recognition":
                assert n.get("value_contains_any") or n.get("value_contains"), tpl["pattern"]


def test_value_contains_and_any_must_both_hold():
    c = cand("k", [{"field": "state_recognition", "value_contains": "staatlich",
                    "value_contains_any": ["Bachelor"]}])
    assert backing(c, [fact("a", "state_recognition", "Bachelor akkreditiert")], ALLOWED) == []
    assert backing(c, [fact("b", "state_recognition", "staatlich anerkannter Bachelor")], ALLOWED) == ["b"]


def test_planted_value_contains_any_as_plain_string_is_not_letterwise():
    # PLANTED: "Abschluss" written as a string must not match any value containing an "a".
    c = cand("k", [{"field": "state_recognition", "value_contains_any": "Abschluss"}])
    assert backing(c, [fact("a", "state_recognition", "IU ist staatlich anerkannt")], ALLOWED) == []


def test_gap_reason_names_missing_wording(tmp_path, sources, facts_path):
    t = copy.deepcopy(TEMPLATES)
    t["templates"][5]["needs"] = [{"field": "study_models", "value_contains": "Dual"}]
    run(tmp_path, sources, facts_path, templates=t)
    gap = next(x for x in load_decisions(tmp_path / "dec", "x") if x["subject"] == "x-kurs dual")
    assert "study_models stating 'Dual'" in gap["reason"]


# ---------- fact_ids in the file (page builder reads them) ----------

def test_planted_must_appear_without_fact_ids_flagged():
    # PLANTED: a must_appear keyword in the file with no backing fact ids.
    assert has(check(doc(kw(fact_ids=[]))), "fact_ids")
    k = kw()
    del k["fact_ids"]
    assert has(check(doc(k)), "fact_ids")


def test_planted_file_fact_ids_differ_from_decision_flagged():
    # PLANTED: file says f_abi, the decision says f_models.
    assert has(check(doc(kw(fact_ids=["f_abi"]))), "fact_ids")


def test_planted_file_fact_id_not_usable_flagged():
    # PLANTED: file cites a needs_review fact.
    d = doc(kw(fact_ids=["f_price"]))
    assert has(check(d, [decision("x-kurs studieren", fact_ids=("f_price",))]), "f_price")


def test_run_writes_fact_ids_for_every_keyword(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path)
    usable = {f["id"] for f in FACTS if f["status"] in ALLOWED}
    assert d["keywords"] and all(k["fact_ids"] and set(k["fact_ids"]) <= usable for k in d["keywords"])


def test_keyword_config_names_no_programme():
    # Guard: keyword templates and volume config must stay generic (no programme names).
    from pipeline.keywords.candidates import ROOT
    from tests.test_programme_agnostic import find_programme_mentions, programme_terms
    files = [ROOT / "config" / "keyword_templates.yaml", ROOT / "config" / "keyword_volume.yaml"]
    assert find_programme_mentions(files, programme_terms()) == []


def test_planted_heading_target_in_section_without_heading_becomes_section(tmp_path):
    # PLANTED: hero has no heading in config/build.yaml; a "heading" keyword there can't be placed.
    cands = build_candidates(PROG, TEMPLATES, tmp_path / "none")
    fern = next(c for c in cands if c["keyword"] == "x-kurs fernstudium")
    assert fern["section"] == "hero" and fern["target"] == "section"


def test_written_map_has_no_heading_target_in_headingless_section(tmp_path, sources, facts_path):
    import yaml
    cfg = yaml.safe_load((Path(__file__).resolve().parent.parent / "config/build.yaml").read_text(encoding="utf-8"))
    heads = {s["key"]: bool(s.get("heading") or s.get("heading_template")) for s in cfg["sections"]}
    d = run(tmp_path, sources, facts_path)
    assert all(heads.get(k["section"]) for k in d["keywords"] if k["target"] == "heading")


# ---------- search names (short names people search for, e.g. an abbreviation) ----------

def test_search_names_build_extra_candidates_but_not_questions(tmp_path):
    prog = {**PROG, "search_names": ["XK"]}
    kws = {c["keyword"]: c for c in build_candidates(prog, TEMPLATES, tmp_path / "none")}
    assert "xk studieren" in kws and "x-kurs studieren" in kws
    assert kws["xk studieren"]["primary_candidate"] is True
    assert kws["xk studieren"]["needs"] == kws["x-kurs studieren"]["needs"]   # same facts
    assert "search name" in kws["xk studieren"]["source"]
    assert not any("XK" in k for k in kws)            # questions ({Name}) keep the full name


def test_no_search_names_changes_nothing(tmp_path):
    a = build_candidates(PROG, TEMPLATES, tmp_path / "none")
    b = build_candidates({**PROG, "search_names": []}, TEMPLATES, tmp_path / "none")
    assert a == b


def test_search_name_with_more_volume_becomes_primary(tmp_path, sources, facts_path):
    prog = {**PROG, "search_names": ["XK"]}
    prov = Fake("fake", lambda ks: {k: (5000 if k.startswith("xk ") else 100) for k in ks})
    d = run_keywords(prog, facts_path=facts_path, sources_dir=sources, templates=TEMPLATES,
                     section_keys=SECTION_KEYS, allowed_statuses=ALLOWED, provider=prov,
                     out_dir=tmp_path / "out", decisions_dir=tmp_path / "dec", now=NOW)
    prim = next(k for k in d["keywords"] if k["priority"] == "primary")
    assert prim["keyword"] == "xk studieren"


def test_real_programmes_search_names_are_lists_of_strings():
    import yaml
    from pipeline.keywords.candidates import ROOT
    progs = yaml.safe_load((ROOT / "config" / "programmes.yaml").read_text(encoding="utf-8"))
    for p in progs["programmes"]:
        names = p.get("search_names", [])
        assert isinstance(names, list) and all(isinstance(n, str) and n.strip() for n in names)


# ---------- heading targets must fit the section's heading words (page builder rule) ----------

def test_heading_words_rule_unit():
    from pipeline.keywords.candidates import placeable_target
    words = {"career": {"was", "kann", "ich", "danach", "machen", "mit"}, "hero": None}
    prog = {"x", "kurs"}
    # "berufsfelder" is not a heading word of career -> section text
    assert placeable_target("heading", "career", "x-kurs berufsfelder", prog, words) == "section"
    # all words (minus the programme's) fit -> heading stays
    assert placeable_target("heading", "career", "x-kurs danach", prog, words) == "heading"
    # section without a heading -> section text
    assert placeable_target("heading", "hero", "x-kurs danach", prog, words) == "section"
    assert placeable_target("section", "career", "x-kurs berufsfelder", prog, words) == "section"


def test_planted_heading_target_with_foreign_words_flagged():
    # PLANTED: a heading keyword whose words are not in the section's heading words.
    words = {"admission": {"kann", "ich", "das", "studieren"}, "head": None}
    d = doc(kw(), kw("x-kurs berufsfelder", "secondary", target="heading", section="admission"))
    probs = validate_keyword_file(d, SECTION_KEYS, [decision(k["keyword"]) for k in d["keywords"]],
                                  FACTS, ALLOWED, heading_words=words, programme_words={"x", "kurs"})
    assert has(probs, "heading")
    ok = doc(kw(), kw("x-kurs studieren!", "secondary", target="heading", section="admission"))
    probs = validate_keyword_file(ok, SECTION_KEYS, [decision(k["keyword"]) for k in ok["keywords"]],
                                  FACTS, ALLOWED, heading_words=words, programme_words={"x", "kurs"})
    assert not has(probs, "heading words")


# ---------- degree-scoped templates (Master: first degree, not Abitur) ----------

def _real_templates():
    import yaml
    from pipeline.keywords.candidates import ROOT
    return yaml.safe_load((ROOT / "config" / "keyword_templates.yaml").read_text(encoding="utf-8"))


def test_planted_master_gets_no_abitur_keywords(tmp_path):
    # PLANTED: a Master programme must not get keywords that need Bachelor-only fields.
    master = {"slug": "m", "name": "Y-Kurs", "degree": "M.Sc."}
    kws = build_candidates(master, _real_templates(), tmp_path / "none")
    fields = {n["field"] for c in kws for n in c["needs"]}
    assert not fields & {"admission_abitur", "admission_ohne_abitur"}
    assert not any("abitur" in c["keyword"].lower() or c["keyword"].endswith(" bachelor")
                   for c in kws)
    assert any(n["field"] == "admission_first_degree" for c in kws for n in c["needs"])
    assert any(c["keyword"] == "y-kurs master" for c in kws)


def test_bachelor_keeps_abitur_keywords_and_gets_no_master_ones(tmp_path):
    bachelor = {"slug": "b", "name": "Y-Kurs", "degree": "B.A."}
    kws = build_candidates(bachelor, _real_templates(), tmp_path / "none")
    fields = {n["field"] for c in kws for n in c["needs"]}
    assert "admission_ohne_abitur" in fields and "admission_first_degree" not in fields
    assert not any(c["keyword"] == "y-kurs master" for c in kws)


def test_unknown_degree_level_keeps_all_templates(tmp_path):
    other = {"slug": "o", "name": "Y-Kurs", "degree": "MBA"}
    t = _real_templates()
    assert len(build_candidates(other, t, tmp_path / "none")) == len(t["templates"])


def test_planted_faq_hint_does_not_map_to_field_of_other_degree(tmp_path):
    # PLANTED: an "Abitur" FAQ question on a Master page must not need Bachelor-only fields.
    d = tmp_path / "s"
    write_snapshot(d, "https://example.test/m", faq_html("Welche Voraussetzung gilt für Y-Kurs?"),
                   "2026-12-01", 1, extra={"programme": "m"})
    master = {"slug": "m", "name": "Y-Kurs", "degree": "M.A."}
    q = next(c for c in build_candidates(master, _real_templates(), d) if c["target"] == "faq"
             and c["keyword"].startswith("Welche Voraussetzung"))
    assert {n["field"] for n in q["needs"]} == {"admission_first_degree"}
