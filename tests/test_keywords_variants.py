"""Primary variants in the keyword service (tests written first, 2026-12-02).

A primary variant is a fact-backed keyword with the same topic, intent and word stems as the
final primary ("X studieren" / "X studium"). Max 2 per page (templates limits.max_variants).
Planted errors live in tests/planted_errors/keyword_variant_*.py (data modules). Tests named
test_planted_* must fail on a service without the feature; test_good_* are known-good.
"""
import copy
import importlib
import json

import pytest

from pipeline.decisions import latest, load_decisions
from pipeline.keywords.service import run_keywords, validate_keyword_file
from pipeline.keywords.volume import NoVolumeProvider
from tests.test_keywords_overrules import (by_kw, log_text, pick_of, primaries, seo,  # noqa: F401
                                           user_decide, valid)
from tests.test_keywords_service import (ALLOWED, FACTS, NOW, PROG, SECTION_KEYS,  # noqa: F401
                                         TEMPLATES, Fake, check, decision, doc, has, kw, run)
from tests.test_keywords_service import facts_path, sources  # noqa: F401  (pytest fixtures)

PRIMARY = "x-kurs studieren"
STUDIUM = "x-kurs studium"
STUDIEN = "x-kurs studien"
ORDER = ["primary", "primary_variant", "secondary", "long_tail"]


def plant(name):
    return importlib.import_module(f"tests.planted_errors.keyword_variant_{name}")


def tmpl(extra=(), limits=None):
    t = copy.deepcopy(TEMPLATES)
    t["templates"] += copy.deepcopy(list(extra))
    if limits:
        t["limits"] = {**t["limits"], **limits}
    return t


def vt(pattern, intent="commercial", target="heading"):
    return {"pattern": pattern, "topic": "basics", "search_intent": intent, "target": target,
            "needs": [{"field": "study_models"}]}


TWO = [vt("{name} studium", target="h1"), vt("{name} studien")]


def volumes(vol):
    return Fake("fake", lambda ks: {k: vol.get(k) for k in ks})


def variants(d):
    return [k["keyword"] for k in d["keywords"] if k["priority"] == "primary_variant"]


def vdec(keyword, variant_of=PRIMARY):
    return decision(keyword, evidence={"fact_ids": ["f_models"], "variant_of": variant_of})


def has_variant_problem(problems):
    """A problem about variants themselves (not just 'priority not allowed')."""
    return any("variant" in x.lower() and "not allowed" not in x.lower() for x in problems)


def variant_kw(keyword, **over):
    return kw(keyword, "primary_variant", **{"target": "h1", "section": "head", **over})


# ---------- stems ----------

def test_good_stems_examples():
    from pipeline.keywords.pick import stems
    want = frozenset({"sozial", "arbeit", "stud"})
    assert stems("Soziale Arbeit studieren") == want
    assert stems("soziale arbeit studium") == want
    assert isinstance(want, frozenset) and isinstance(stems("a b"), frozenset)


def test_planted_stems_other_word_differs():
    # PLANTED: "bachelor" is another word; stems must not collapse it into the same set.
    from pipeline.keywords.pick import stems
    assert stems("soziale arbeit bachelor") != stems("soziale arbeit studieren")


def test_good_stems_rules():
    from pipeline.keywords.pick import stems
    assert stems("x-kurs") == frozenset({"x", "kur"})     # split on non-letters, "s" stripped
    assert stems("Größe") == frozenset({"größ"})          # umlaut and ß are letters
    assert stems("Bücher") == frozenset({"büch"})
    assert stems("Zulassungen 2024!") == frozenset({"zulass"})
    assert stems("sie") == frozenset({"sie"})             # "e" would leave only 2 letters
    assert stems("") == frozenset() and stems(" - ") == frozenset()


# ---------- is_close_variant ----------

def cv(keyword, **over):
    c = {"keyword": keyword, "topic": "basics", "search_intent": "commercial"}
    c.update(over)
    return c


def test_good_close_variant_gives_reason_with_stems():
    from pipeline.keywords.pick import is_close_variant
    why = is_close_variant(cv("soziale arbeit studium"), cv("Soziale Arbeit studieren"))
    assert isinstance(why, str) and why.strip()
    assert all(s in why for s in ("sozial", "arbeit", "stud"))


@pytest.mark.parametrize("cand", [
    cv("soziale arbeit studieren"),                              # same keyword, other case
    cv("Soziale Arbeit Studieren"),
    cv("soziale arbeit studium", topic="cost"),                  # other topic
    cv("soziale arbeit studium", search_intent="informational"),  # other intent
    cv("soziale arbeit bachelor"),                               # other word
])
def test_planted_not_a_close_variant(cand):
    # PLANTED: same keyword / other topic / other intent / other word -> must be None.
    from pipeline.keywords.pick import is_close_variant
    assert is_close_variant(cand, cv("Soziale Arbeit studieren")) is None


# ---------- validate_keyword_file ----------

def test_good_valid_doc_with_variants_has_no_problems():
    d = doc(kw(), variant_kw(STUDIUM), variant_kw(STUDIEN, target="heading", section="hero"))
    dec = [decision(PRIMARY), vdec(STUDIUM), vdec(STUDIEN)]
    assert check(d, dec) == []


def test_planted_three_variants_flagged():
    # PLANTED: 3 primary_variant lines in a hand-made file.
    p = plant("third")
    d = doc(kw(), *[variant_kw(k) for k in p.VARIANTS + [p.LEFT_OUT]])
    dec = [decision(PRIMARY)] + [vdec(k) for k in p.VARIANTS + [p.LEFT_OUT]]
    assert has_variant_problem(check(d, dec))


def test_planted_variant_without_primary_flagged():
    # PLANTED: file has a primary_variant but no primary.
    p = plant("no_primary")
    assert has_variant_problem(check(doc(variant_kw(p.KEYWORD)), [vdec(p.KEYWORD)]))


def test_planted_variant_of_wrong_keyword_flagged():
    # PLANTED: decision evidence says the variant belongs to another keyword.
    d = doc(kw(), variant_kw(STUDIUM))
    assert has_variant_problem(
        check(d, [decision(PRIMARY), vdec(STUDIUM, variant_of="x-kurs fernstudium")]))


def test_planted_variant_decision_without_variant_of_flagged():
    # PLANTED: variant decision has no variant_of evidence at all.
    d = doc(kw(), variant_kw(STUDIUM))
    assert has_variant_problem(check(d, [decision(PRIMARY), decision(STUDIUM)]))


# ---------- run_keywords ----------

def test_good_two_variants_file_order_and_targets(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path, templates=tmpl(TWO))
    ks = d["keywords"]
    assert [k["priority"] for k in ks] == sorted([k["priority"] for k in ks], key=ORDER.index)
    assert primaries(d) == [PRIMARY] and ks[0]["keyword"] == PRIMARY
    assert variants(d) == [STUDIEN, STUDIUM]          # no volume: score tie -> keyword order
    v1, v2 = by_kw(d)[STUDIEN], by_kw(d)[STUDIUM]
    assert (v1["target"], v1["section"], v1["must_appear"]) == ("h1", "head", True)
    # hero has no heading in config/build.yaml, so the second variant goes into its text
    assert (v2["target"], v2["section"], v2["must_appear"]) == ("section", "hero", True)
    assert [k["keyword"] for k in ks].count(STUDIUM) == 1      # not also secondary/long_tail
    assert valid(tmp_path, d) == []


def test_good_variant_decision_has_variant_of_and_stems_in_reason(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path, templates=tmpl(TWO))
    assert len(variants(d)) == 2
    for k in variants(d):
        dec = pick_of(tmp_path, d, k)
        assert (dec["step"], dec["action"], dec["who"]) == ("seo", "pick", "pipeline")
        assert dec["evidence"]["variant_of"] == PRIMARY
        assert dec["evidence"]["fact_ids"] and dec["evidence"]["priority"] == "primary_variant"
        assert "stud" in dec["reason"] and dec["reason"].strip()
    assert "variant_of" not in pick_of(tmp_path, d, PRIMARY)["evidence"]


def test_good_higher_volume_variant_comes_first_as_h1(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path, templates=tmpl(TWO),
            provider=volumes({STUDIUM: 900, STUDIEN: 100}))
    assert variants(d) == [STUDIUM, STUDIEN]
    assert by_kw(d)[STUDIUM]["target"] == "h1" and by_kw(d)[STUDIEN]["target"] == "section"
    assert valid(tmp_path, d) == []


def test_good_variant_without_volume_comes_last(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path, templates=tmpl(TWO),
            provider=volumes({STUDIEN: None, STUDIUM: 5}))
    assert variants(d) == [STUDIUM, STUDIEN]


def test_good_max_variants_comes_from_template_limits(tmp_path, sources, facts_path):
    d = run(tmp_path, sources, facts_path, templates=tmpl(TWO, {"max_variants": 1}))
    assert variants(d) == [STUDIEN] and by_kw(d)[STUDIEN]["target"] == "h1"
    d0 = run(tmp_path / "zero", sources, facts_path, templates=tmpl(TWO, {"max_variants": 0}))
    assert variants(d0) == []


def test_planted_third_variant_is_left_out(tmp_path, sources, facts_path):
    p = plant("third")
    d = run(tmp_path, sources, facts_path, templates=tmpl(p.EXTRA), provider=volumes(p.VOLUMES))
    assert variants(d) == p.VARIANTS
    assert by_kw(d).get(p.LEFT_OUT, {}).get("priority") != "primary_variant"
    assert valid(tmp_path, d) == []


def test_planted_other_search_intent_is_no_variant(tmp_path, sources, facts_path):
    p = plant("other_intent")
    # control: a real variant ("x-kurs studien") is found in the same run, the plant is not
    d = run(tmp_path, sources, facts_path, templates=tmpl(p.EXTRA + [vt("{name} studien")]))
    assert variants(d) == [STUDIEN]
    assert by_kw(d)[p.KEYWORD]["priority"] != "primary_variant"


def test_planted_other_word_is_no_variant(tmp_path, sources, facts_path):
    p = plant("other_word")
    # control: a real variant ("x-kurs studien") is found in the same run, the plant is not
    d = run(tmp_path, sources, facts_path, templates=tmpl(p.EXTRA + [vt("{name} studien")]))
    assert variants(d) == [STUDIEN]
    assert by_kw(d)[p.KEYWORD]["priority"] != "primary_variant"


def test_planted_variants_follow_the_users_primary_not_the_pipelines(tmp_path, sources,
                                                                      facts_path):
    p = plant("follows_pipeline_primary")
    t = tmpl(p.EXTRA)
    d0 = run(tmp_path, sources, facts_path, templates=t)
    assert variants(d0) == [p.WRONG_VARIANT]             # baseline: pipeline primary
    user_decide(tmp_path, p.USER_PRIMARY, "keep_as_primary")
    d = run(tmp_path, sources, facts_path, templates=t)
    assert primaries(d) == [p.USER_PRIMARY]
    assert variants(d) == [p.RIGHT_VARIANT]
    assert by_kw(d)[p.RIGHT_VARIANT]["target"] == "h1" and by_kw(d)[p.RIGHT_VARIANT]["section"] == "head"
    assert by_kw(d)[p.WRONG_VARIANT]["priority"] != "primary_variant"
    assert by_kw(d)[p.PIPELINE_PRIMARY]["priority"] != "primary_variant"
    assert pick_of(tmp_path, d, p.RIGHT_VARIANT)["evidence"]["variant_of"] == p.USER_PRIMARY
    assert valid(tmp_path, d) == []


def test_planted_dropped_variant_stays_dropped(tmp_path, sources, facts_path):
    p = plant("dropped_comes_back")
    t = tmpl(p.EXTRA)
    d1 = run(tmp_path, sources, facts_path, templates=t)
    assert p.DROPPED in variants(d1)
    u = user_decide(tmp_path, p.DROPPED, "drop")
    for _ in range(2):
        d = run(tmp_path, sources, facts_path, templates=t)
        assert p.DROPPED not in by_kw(d)
        assert variants(d) == [p.REMAINING] and by_kw(d)[p.REMAINING]["target"] == "h1"
        assert latest(seo(tmp_path))[p.DROPPED]["id"] == u["id"]
        assert valid(tmp_path, d) == []


def test_good_user_keep_as_secondary_variant_stays_secondary(tmp_path, sources, facts_path):
    t = tmpl(TWO)
    run(tmp_path, sources, facts_path, templates=t)
    u = user_decide(tmp_path, STUDIEN, "keep_as_secondary")
    d = run(tmp_path, sources, facts_path, templates=t)
    assert by_kw(d)[STUDIEN]["priority"] == "secondary"
    assert pick_of(tmp_path, d, STUDIEN)["evidence"]["user_overrule"] == u["id"]
    assert variants(d) == [STUDIUM] and by_kw(d)[STUDIUM]["target"] == "h1"
    assert valid(tmp_path, d) == []


def test_good_no_primary_means_no_variants(tmp_path, sources, facts_path):
    t = tmpl(TWO)
    t["templates"][0]["needs"] = [{"field": "price"}]    # primary unbacked
    d = run(tmp_path, sources, facts_path, templates=t)
    assert primaries(d) == [] and variants(d) == []
    assert valid(tmp_path, d) == []
    ok = run(tmp_path / "ok", sources, facts_path, templates=tmpl(TWO))   # control: with primary
    assert variants(ok) == [STUDIEN, STUDIUM]


def test_good_rerun_adds_no_lines_and_same_file(tmp_path, sources, facts_path):
    t = tmpl(TWO)
    d1 = run(tmp_path, sources, facts_path, templates=t)
    assert len(variants(d1)) == 2
    before = log_text(tmp_path)
    d2 = run(tmp_path, sources, facts_path, templates=t)
    assert log_text(tmp_path) == before and d1 == d2
    assert json.loads((tmp_path / "out" / "x.json").read_text("utf-8")) == d2
    assert validate_keyword_file(d2, SECTION_KEYS, load_decisions(tmp_path / "dec", "x"), FACTS,
                                 ALLOWED) == []


def test_planted_word_order_or_extra_word_is_no_variant():
    # PLANTED (review): stems compared as a set let reordered / repeated words count as variants.
    from pipeline.keywords.pick import is_close_variant
    prim = {"keyword": "x-kurs studieren", "topic": "basics", "search_intent": "commercial"}
    for kw in ("studieren x-kurs studium", "x-kurs studium studium"):
        assert is_close_variant({**prim, "keyword": kw}, prim) is None


def test_planted_config_max_variants_above_two_is_capped(tmp_path, sources, facts_path):
    # PLANTED (review): max_variants 3 in config must not build 3 and crash the file check.
    import copy as _c
    t = _c.deepcopy(TEMPLATES)
    t["limits"]["max_variants"] = 3
    t["templates"] += [
        {"pattern": p, "topic": "basics", "search_intent": "commercial", "target": "heading",
         "needs": [{"field": "study_models"}]}
        for p in ("{name} studium", "{name} studien", "{name} studieren!")]
    d = run_keywords(PROG, facts_path=facts_path, sources_dir=sources, templates=t,
                     section_keys=SECTION_KEYS, allowed_statuses=ALLOWED,
                     provider=NoVolumeProvider(), out_dir=tmp_path / "out",
                     decisions_dir=tmp_path / "dec", now=NOW)
    assert sum(k["priority"] == "primary_variant" for k in d["keywords"]) <= 2
