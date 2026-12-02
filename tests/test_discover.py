"""Rule-based source discovery (Stefan, 2026-12-02: reproducible, no hand-picked URL per
programme). Written BEFORE pipeline/discover.py and config/source_rules.yaml.
Assumption: load_rules raises ValueError for an invalid rules file.
Planted errors live in tests/planted_errors/discover_*.py."""
import json
import runpy
from pathlib import Path

import httpx
import pytest
import yaml

from pipeline.discover import discover, load_rules, pick_result, search_url_for
from pipeline.fetch import write_snapshot

ROOT = Path(__file__).resolve().parent.parent
PLANTED = ROOT / "tests" / "planted_errors"
BASE = "https://web.arbeitsagentur.de/berufenet/ergebnisseite?suchwoerter=x"

SOURCES = {"tiers": {1: {"domains": ["www.iu.de"]},
                     2: {"domains": ["web.arbeitsagentur.de", "www.kmk.org",
                                     "www.xn--bafg-7qa.de",
                                     "antrag.akkreditierungsrat.de"]}},
           "blocked": {"domains": []},
           "hand_saved_only_hosts": ["antrag.akkreditierungsrat.de"]}

SEARCH_RULE = {
    "id": "berufenet_study_subject", "fields": ["career_fields"],
    "kind": "search",
    "search_url": "https://web.arbeitsagentur.de/berufenet/ergebnisseite"
                  "?suchwoerter={name}&berufsgruppen=301&page=0",
    "render": True, "result_link": r"^/berufenet/beruf/\d+$",
    "pick": "title_equals_name", "page_suffix": "#perspektiven"}
TOPIC_RULE = {"id": "bafoeg_was_wird_gefoerdert", "fields": ["public_funding"],
              "kind": "topic",
              "urls": ["https://www.xn--bafg-7qa.de/bafoeg/de/was-wird-gefoerdert.html"]}
DISABLED_RULE = {"id": "hochschulkompass_institution", "fields": ["state_recognition"],
                 "kind": "disabled", "reason": "answers 503 to robots; no search address"}

SOZ = {"slug": "soziale-arbeit", "name": "Soziale Arbeit", "degree": "B.A.",
       "hub_url": "https://www.iu.de/bachelor/soziale-arbeit/"}
BWL = {"slug": "betriebswirtschaftslehre", "name": "Betriebswirtschaftslehre",
       "degree": "B.A.", "hub_url": "https://www.iu.de/bachelor/betriebswirtschaftslehre/"}

RESULTS = """<html><body><nav><a href="/berufenet/beruf/93948">Soziale Arbeit (grundständig)</a></nav>
<ul>
<li><a href="/berufenet/beruf/93948">Soziale Arbeit (grundständig)</a></li>
<li><a href="/berufenet/beruf/93996">Betriebswirtschaftslehre, Business Administration (grundständig)</a></li>
<li><a href="/berufenet/beruf/44444">Handelsbetriebswirtschaft (grundständig)</a></li>
<li><a href="/berufenet/beruf/22222">Sozialmanagement (grundständig)</a></li>
<li><a href="/berufenet/impressum">Impressum</a></li>
</ul></body></html>"""
PAGE = "<html><body><p>Perspektiven: Sozialarbeiter.</p></body></html>"


def planted(name):
    return runpy.run_path(str(PLANTED / f"{name}.py"))


class Renderer:
    def __init__(self, results=RESULTS):
        self.calls, self.results = [], results

    def __call__(self, url, user_agent, allow_host):
        self.calls.append(url)
        return (url, self.results if "ergebnisseite" in url else PAGE, 200)


def robots_ok(request):
    return httpx.Response(200, text="User-agent: *\nDisallow: /intern/\n")


def run(tmp_path, rules, programme=SOZ, handler=robots_ok, renderer=None):
    http = []

    def record(request):
        http.append(str(request.url))
        return handler(request)

    r = renderer or Renderer()
    res = discover(programme, rules, SOURCES, tmp_path, renderer=r,
                   transport=httpx.MockTransport(record), pause_seconds=0, backoff_seconds=0)
    return res, r, http


def metas(tmp_path):
    return [json.loads(p.read_text(encoding="utf-8")) for p in tmp_path.glob("*/meta.json")]


# ---- A: rules file ----

def _write(tmp_path, text):
    p = tmp_path / "rules.yaml"
    p.write_text(text, encoding="utf-8")
    return p


def test_known_good_real_rules_file_loads_and_covers_the_four_rules():
    rules = load_rules()
    by_id = {r["id"]: r for r in rules}
    assert {"berufenet_study_subject", "kmk_hochschulzugang", "bafoeg_was_wird_gefoerdert",
            "hochschulkompass_institution"} <= set(by_id)
    assert by_id["hochschulkompass_institution"]["kind"] == "disabled"
    assert "{name}" in by_id["berufenet_study_subject"]["search_url"]


def test_known_good_rules_file_with_explicit_path(tmp_path):
    p = _write(tmp_path, yaml.safe_dump({"rules": [SEARCH_RULE, TOPIC_RULE, DISABLED_RULE]}))
    assert [r["id"] for r in load_rules(p)] == [SEARCH_RULE["id"], TOPIC_RULE["id"],
                                                DISABLED_RULE["id"]]


@pytest.mark.parametrize("name", ["discover_rule_missing_kind", "discover_rule_unknown_field",
                                  "discover_rule_iu_field",
                                  "discover_rule_search_without_placeholder",
                                  "discover_rule_programme_name",
                                  "discover_rule_unknown_pick",
                                  "discover_rule_field_not_listed_for_host",
                                  "discover_rule_topic_field_not_listed"])
def test_plant_invalid_rules_file_is_rejected(tmp_path, name):
    """PLANT: see each tests/planted_errors/discover_rule_*.py."""
    with pytest.raises(ValueError):
        load_rules(_write(tmp_path, planted(name)["YAML"]))


def test_real_rules_file_names_no_programme():
    text = (ROOT / "config" / "source_rules.yaml").read_text(encoding="utf-8").lower()
    entries = yaml.safe_load((ROOT / "config" / "programmes.yaml")
                             .read_text(encoding="utf-8"))["programmes"]
    terms = [e[k].lower() for e in entries for k in ("slug", "name")]
    assert [t for t in terms if t in text] == []


# ---- B: search url and picking ----

def test_search_url_is_filled_and_url_encoded():
    url = search_url_for(SEARCH_RULE, SOZ)
    assert url == ("https://web.arbeitsagentur.de/berufenet/ergebnisseite"
                   "?suchwoerter=Soziale%20Arbeit&berufsgruppen=301&page=0")


def test_pick_known_good_soziale_arbeit_ignores_distractors_and_duplicates():
    url, reason = pick_result(SEARCH_RULE, SOZ, RESULTS, BASE)
    assert url == "https://web.arbeitsagentur.de/berufenet/beruf/93948#perspektiven"


def test_pick_known_good_title_with_comma_suffix_and_other_programme():
    url, _ = pick_result(SEARCH_RULE, BWL, RESULTS, BASE)
    assert url == "https://web.arbeitsagentur.de/berufenet/beruf/93996#perspektiven"


def test_pick_is_case_insensitive():
    url, _ = pick_result(SEARCH_RULE, {**SOZ, "name": "SOZIALE arbeit"}, RESULTS, BASE)
    assert url and url.endswith("/93948#perspektiven")


def test_plant_pick_zero_results_gives_none_and_no_result():
    html = planted("discover_pick_no_result")["HTML"]
    url, reason = pick_result(SEARCH_RULE, SOZ, html, BASE)
    assert url is None and "no result" in reason


def test_plant_pick_ambiguous_gives_none_and_lists_candidates():
    html = planted("discover_pick_ambiguous")["HTML"]
    url, reason = pick_result(SEARCH_RULE, SOZ, html, BASE)
    assert url is None and "ambiguous" in reason
    assert "Soziale Arbeit (grundst\u00e4ndig)" in reason and "Soziale Arbeit (dual)" in reason


# ---- C: discover end to end (fake renderer + transport) ----

def test_known_good_search_rule_saves_the_picked_page(tmp_path):
    res, r, _ = run(tmp_path, [SEARCH_RULE])
    picked = "https://web.arbeitsagentur.de/berufenet/beruf/93948#perspektiven"
    assert [p["url"] for p in res["pages"]] == [picked]
    page = res["pages"][0]
    assert page["programme"] == "soziale-arbeit" and page["render"] is True
    assert page["rule"] == "berufenet_study_subject" and page["term"] == "Soziale Arbeit"
    assert any("93948" in c for c in r.calls)
    ind = [m for m in metas(tmp_path) if m.get("role") == "independent"]
    assert len(ind) == 1
    assert ind[0]["rule"] == "berufenet_study_subject" and ind[0]["term"] == "Soziale Arbeit"
    assert ind[0]["for_programme"] == "soziale-arbeit" and ind[0]["fetch_method"] == "browser"
    src = {d["field"]: d for d in res["decisions"] if d["rule"] == "berufenet_study_subject"}
    assert set(src) == {"career_fields"}
    assert all(d["action"] == "source" and d["url"] == picked for d in src.values())


def test_search_page_is_stored_with_role_search_and_never_independent(tmp_path):
    run(tmp_path, [SEARCH_RULE])
    search = [m for m in metas(tmp_path) if "ergebnisseite" in m["url"]]
    assert len(search) == 1 and search[0]["role"] == "search"


def test_topic_and_disabled_rules_become_pages_and_decisions(tmp_path):
    res, _, _ = run(tmp_path, [TOPIC_RULE, DISABLED_RULE])
    assert [(p["url"], p["programme"], p["rule"]) for p in res["pages"]] == \
        [(TOPIC_RULE["urls"][0], None, TOPIC_RULE["id"])]
    by = {d["field"]: d for d in res["decisions"]}
    assert by["public_funding"]["action"] == "source"
    assert by["public_funding"]["url"] == TOPIC_RULE["urls"][0]
    assert by["state_recognition"]["action"] == "none"
    assert by["state_recognition"]["reason"] == DISABLED_RULE["reason"]


def test_same_rules_for_another_programme_need_no_new_config(tmp_path):
    res, _, _ = run(tmp_path, [SEARCH_RULE], programme=BWL)
    assert res["pages"][0]["url"].endswith("/93996#perspektiven")
    assert res["pages"][0]["programme"] == "betriebswirtschaftslehre"


def test_plant_ambiguous_results_save_no_page(tmp_path):
    """PLANT: two matching results -> no page, decision none, 'ambiguous'."""
    res, r, _ = run(tmp_path, [SEARCH_RULE],
                    renderer=Renderer(planted("discover_pick_ambiguous")["HTML"]))
    assert res["pages"] == []
    assert len(r.calls) == 1                      # only the search page
    assert not [m for m in metas(tmp_path) if m.get("role") == "independent"]
    decs = [d for d in res["decisions"] if d["rule"] == SEARCH_RULE["id"]]
    assert decs and all(d["action"] == "none" and "ambiguous" in d["reason"] for d in decs)


def test_plant_no_result_saves_no_page(tmp_path):
    """PLANT: no matching result -> no page, decision none, 'no result'."""
    res, _, _ = run(tmp_path, [SEARCH_RULE],
                    renderer=Renderer(planted("discover_pick_no_result")["HTML"]))
    assert res["pages"] == []
    assert all(d["action"] == "none" and "no result" in d["reason"] for d in res["decisions"])


@pytest.mark.parametrize("name,why", [("discover_link_other_host", "other host"),
                                      ("discover_link_hand_saved_host", "other host")])
def test_plant_picked_link_on_forbidden_host_is_never_requested(tmp_path, name, why):
    """PLANT: the picked link resolves to a non-allowlisted / hand-saved-only host."""
    p = planted(name)
    rule = {**SEARCH_RULE, "result_link": p["RESULT_LINK"]}
    res, r, http = run(tmp_path, [rule], renderer=Renderer(p["HTML"]))
    assert not any(p["HOST"] in c for c in r.calls + http)
    assert res["pages"] == []
    decs = [d for d in res["decisions"] if d["rule"] == rule["id"]]
    assert decs and all(d["action"] == "none" and why in d["reason"] for d in decs)
    assert not [m for m in metas(tmp_path) if m.get("role") == "independent"]


def test_plant_search_page_disallowed_by_robots_is_not_fetched(tmp_path):
    """PLANT: robots.txt disallows the search host."""
    robots = planted("discover_search_robots_disallow")["ROBOTS"]
    res, r, http = run(tmp_path, [SEARCH_RULE],
                       handler=lambda req: httpx.Response(200, text=robots))
    assert r.calls == [] and res["pages"] == []
    decs = [d for d in res["decisions"] if d["rule"] == SEARCH_RULE["id"]]
    assert decs and all(d["action"] == "none" and "robots" in d["reason"] for d in decs)
    assert metas(tmp_path) == []


# ---- D: run._sources_for ----

def _snap(base, url, html, extra):
    return write_snapshot(base, url, html, "2026-12-02T10:00:00+00:00", 2, extra).name


def test_sources_for_skips_search_snapshots_but_keeps_independent(tmp_path, monkeypatch):
    """PLANT: a role-search snapshot that carries the programme slug must not be listed."""
    import pipeline.run as run_mod
    monkeypatch.setattr(run_mod, "SOURCES_DIR", tmp_path)
    html = planted("discover_search_in_sources_for")["HTML"]
    search = _snap(tmp_path, "https://web.arbeitsagentur.de/berufenet/ergebnisseite?x=1", html,
                   {"role": "search", "programme": "soziale-arbeit",
                    "for_programme": "soziale-arbeit"})
    good = _snap(tmp_path, "https://web.arbeitsagentur.de/berufenet/beruf/93948", PAGE,
                 {"role": "independent", "for_programme": "soziale-arbeit"})
    out = run_mod._sources_for("soziale-arbeit")
    assert good in out and search not in out


# ---- E: fixes of 2026-12-02 (pick whole title head, field per host, decisions, same host) ----

def test_plant_pick_longer_names_are_not_the_programme():
    html = planted("discover_pick_longer_name")["HTML"]
    url, reason = pick_result(SEARCH_RULE, SOZ, html, BASE)
    assert url is None and "no result" in reason


def test_known_good_real_rules_use_listed_fields_and_known_pick():
    rules = load_rules()
    assert {r["pick"] for r in rules if r["kind"] == "search"} == {"title_equals_name"}
    by_id = {r["id"]: r for r in rules}
    assert by_id["berufenet_study_subject"]["fields"] == ["career_fields", "next_degree"]


def test_plant_decisions_are_one_per_field_with_only_that_field(tmp_path):
    rule = planted("discover_decisions_duplicated_fields")["RULE"]
    res, _, _ = run(tmp_path, [rule])
    assert [d["field"] for d in res["decisions"]] == ["state_recognition", "accreditation"]
    assert [d["fields"] for d in res["decisions"]] == [["state_recognition"], ["accreditation"]]


def test_known_good_search_decisions_have_only_their_own_field(tmp_path):
    res, _, _ = run(tmp_path, [{**SEARCH_RULE, "fields": ["career_fields"]}])
    assert all(d["fields"] == [d["field"]] for d in res["decisions"])


def test_plant_link_on_other_allowed_host_is_not_picked():
    p = planted("discover_link_other_allowed_host")
    rule = {**SEARCH_RULE, "result_link": p["RESULT_LINK"]}
    url, reason = pick_result(rule, SOZ, p["HTML"], BASE)
    assert url is None and "other host" in reason


def test_plant_link_on_other_allowed_host_is_never_requested(tmp_path):
    p = planted("discover_link_other_allowed_host")
    rule = {**SEARCH_RULE, "result_link": p["RESULT_LINK"]}
    res, r, http = run(tmp_path, [rule], renderer=Renderer(p["HTML"]))
    assert not any(p["HOST"] in c for c in r.calls + http)
    assert res["pages"] == []
    assert all(d["action"] == "none" and "other host" in d["reason"] for d in res["decisions"])
