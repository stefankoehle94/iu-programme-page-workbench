"""Source evals (the user 2026-12-04: "I dont want to approve much, build in a list of evals
that approve it"; Control's task). Written BEFORE the code.

A new host is approved as tier 2 (with publisher) only when all six evals pass: publisher,
kind, trust_chain, no_user_content, technical, fit. Any fail -> not used, with the failing eval.
Forums stay question-only whatever the evals say. No network: fixtures + fake HTTP.
"""
import copy
import json
from pathlib import Path

import httpx
import pytest
import yaml

from pipeline import source_evals as se

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).parent / "fixtures" / "source_evals"
BASE = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
NOW = "2026-12-04T12:00:00Z"
ALL = ["publisher", "kind", "trust_chain", "no_user_content", "technical", "fit"]


def _f(name):
    return (FIX / f"{name}.html").read_text(encoding="utf-8")


def _cfg_without(host):
    """The real sources config as if `host` had never been approved."""
    cfg = copy.deepcopy(BASE)
    for t in cfg["tiers"].values():
        t["domains"] = [d for d in t.get("domains") or [] if d != host]
    for k in ("publishers", "independent_fields"):
        cfg[k].pop(host, None)
    return cfg


def _eval(host, name, url, need, refs, cfg=None, page_html=None, imp_html=None, ok=True,
          reason=""):
    page = {"url": url, "html": page_html if page_html is not None else _f(f"{name}_page"),
            "ok": ok, "reason": reason}
    imp = None if imp_html is False else {
        "url": f"https://{host}/impressum/",
        "html": imp_html if imp_html is not None else _f(f"{name}_impressum")}
    return se.evaluate_host(page, imp, need, refs, cfg or _cfg_without(host))


def _by(res):
    return {e["eval"]: e for e in res["evals"]}


NEXT = "Ein Bachelorabschluss berechtigt grundsätzlich zur Aufnahme eines Masterstudiums."
CASES = {
    "www.kmk.org": ("kmk", "https://www.kmk.org/themen/hochschulen.html",
                    {"kind": "field", "key": "next_degree", "quote": NEXT},
                    [("https://web.arbeitsagentur.de/berufenet/weiter", "ref_ba_links_kmk")]),
    "web.arbeitsagentur.de": (
        "ba", "https://web.arbeitsagentur.de/berufenet/beruf/58737",
        {"kind": "field", "key": "career_fields",
         "quote": "Sozialarbeiter/innen beraten und betreuen Menschen in schwierigen Lebenslagen."},
        [("https://www.kmk.org/links.html", "ref_kmk_links_ba")]),
    "www.wissenschaftsrat.de": (
        "wr", "https://www.wissenschaftsrat.de/akkreditierung.html",
        {"kind": "field", "key": "accreditation",
         "quote": "Der Wissenschaftsrat akkreditiert nichtstaatliche Hochschulen institutionell."},
        [("https://www.kmk.org/akkreditierung.html", "ref_kmk_names_wr")]),
    "fbts-ev.de": (
        "fbts", "https://fbts-ev.de/qr/",
        {"kind": "term", "key": "Qualifikationsrahmen Soziale Arbeit",
         "quote": "Der Qualifikationsrahmen Soziale Arbeit beschreibt die Kompetenzen, die "
                  "Absolventinnen und Absolventen eines Bachelorstudiums erwerben."},
        [("https://verwaltung.bund.de/leistungsverzeichnis/anerkennung", "ref_land_names_fbts")]),
}


def _case(host, **kw):
    name, url, need, refs = CASES[host]
    refs = [{"url": u, "html": _f(n)} for u, n in refs]
    return _eval(host, name, url, need, refs, **kw)


# ---------------- the eval set: must approve ----------------

@pytest.mark.parametrize("host", list(CASES))
def test_official_hosts_are_approved(host):
    res = _case(host)
    assert res["approved"], [e for e in res["evals"] if not e["passed"]]
    assert [e["eval"] for e in res["evals"]] == ALL
    assert all(e["evidence"] for e in res["evals"])          # every eval shows why
    assert res["tier"] == 2 and res["publisher"]


def test_publisher_is_named_from_the_impressum():
    assert _case("web.arbeitsagentur.de")["publisher"] == "Bundesagentur für Arbeit"
    assert _case("fbts-ev.de")["publisher"] == "Fachbereichstag Soziale Arbeit e.V."


def test_designer_gmbh_in_impressum_is_not_the_publishers_form():
    """The KMK fixture credits a design agency (GmbH) after the publisher block."""
    ev = _by(_case("www.kmk.org"))["kind"]
    assert ev["passed"] and "GmbH" not in json.dumps(ev["evidence"])


# ---------------- the eval set: must reject ----------------

REF_ALL = [{"url": "https://web.arbeitsagentur.de/links/", "html": _f("ref_ba_links_all")}]
REJECT = {
    "www.gutefrage.net": ("gutefrage", "commercial"),
    "www.studis-online.de": ("studis", "commercial"),
    "www.fernstudi.net": ("fernstudi", "forum"),
    "www.studycheck.de": ("studycheck", "rating"),
    "www.beispiel-hochschule.de": ("private_uni", "private_university"),
    "www.mein-studienblog.de": ("blog", "blog"),
}


@pytest.mark.parametrize("host", list(REJECT))
def test_unfit_hosts_are_rejected(host):
    name, marker = REJECT[host]
    res = _eval(host, name, f"https://{host}/x/", {"kind": "field", "key": "next_degree",
                                                    "quote": NEXT}, REF_ALL)
    assert not res["approved"] and res["tier"] is None
    kind = _by(res)["kind"]
    assert not kind["passed"] and marker in json.dumps(kind["evidence"]), kind
    assert "kind" in res["failed"]


def test_forum_never_approved_even_if_evals_pass():
    """A question-only host with an official-looking Impressum and a clean page: still no."""
    host = "www.fernstudi.net"
    res = _eval(host, "fbts", f"https://{host}/qr/", CASES["fbts-ev.de"][2],
                [{"url": "https://verwaltung.bund.de/x", "html": f"<p>{host}</p>"}], cfg=BASE)
    assert not res["approved"] and "question-only" in json.dumps(_by(res)["kind"]["evidence"])


def test_reject_marker_beats_public_word():
    imp = _f("studycheck_impressum").replace(
        "</main>", "<p>Wir sind keine Körperschaft des öffentlichen Rechts.</p></main>")
    res = _eval("www.studycheck.de", "studycheck", "https://www.studycheck.de/x/",
                {"kind": "field", "key": "next_degree", "quote": NEXT}, REF_ALL, imp_html=imp)
    assert not _by(res)["kind"]["passed"]


# ---------------- planted errors, one eval at a time (all else is fbts-ev.de) ----------------

def _fails_only(res, name):
    assert not res["approved"]
    assert res["failed"] == [name], res["evals"]


def test_planted_publisher_no_address():
    imp = _f("fbts_impressum").replace("12345 Musterstadt", "Musterstadt")
    _fails_only(_case("fbts-ev.de", imp_html=imp), "publisher")


def test_no_impressum_fails_publisher():
    res = _case("fbts-ev.de", imp_html=False)
    assert "publisher" in res["failed"] and not res["approved"]


def test_planted_publisher_no_legal_form():
    imp = (_f("fbts_impressum").replace(" e.V.", "")
           .replace("Eingetragen im Vereinsregister des Amtsgerichts Musterstadt", ""))
    res = _case("fbts-ev.de", imp_html=imp)
    assert "publisher" in res["failed"] and not res["approved"]


def test_planted_kind_association_outside_any_field():
    imp = (_f("fbts_impressum").replace("Fachbereichstag Soziale Arbeit e.V.",
                                        "Kleingartenverein Sonnenschein e.V.")
           .replace("Der Fachbereichstag ist der Zusammenschluss der Hochschulen mit "
                    "Studiengängen der Sozialen Arbeit.", "Wir pflegen Gärten."))
    page = _f("fbts_page").replace("Fachbereichstag Soziale Arbeit", "Gartenfreunde")
    _fails_only(_case("fbts-ev.de", imp_html=imp, page_html=page), "kind")


def test_planted_trust_chain_nobody_names_the_host():
    res = _eval("fbts-ev.de", "fbts", "https://fbts-ev.de/qr/", CASES["fbts-ev.de"][2],
                [{"url": "https://verwaltung.bund.de/x", "html": "<p>Nichts dazu.</p>"}])
    _fails_only(res, "trust_chain")


def test_iu_page_does_not_vouch():
    res = _eval("fbts-ev.de", "fbts", "https://fbts-ev.de/qr/", CASES["fbts-ev.de"][2],
                [{"url": "https://www.iu.de/bachelor/soziale-arbeit/", "html": _f("ref_iu_links_fbts")}])
    _fails_only(res, "trust_chain")


def test_referrer_on_an_unapproved_host_does_not_vouch():
    res = _eval("fbts-ev.de", "fbts", "https://fbts-ev.de/qr/", CASES["fbts-ev.de"][2],
                [{"url": "https://www.mein-studienblog.de/x", "html": _f("ref_land_names_fbts")}])
    _fails_only(res, "trust_chain")


def test_planted_user_content_comment_form():
    page = _f("fbts_page").replace("</main>", '<form><textarea name="comment"></textarea></form></main>')
    _fails_only(_case("fbts-ev.de", page_html=page), "no_user_content")


def test_planted_ads_marker():
    page = _f("fbts_page").replace(
        "</main>", '<script src="https://pagead2.googlesyndication.com/a.js"></script></main>')
    _fails_only(_case("fbts-ev.de", page_html=page), "no_user_content")


def test_planted_technical_http_only():
    name, url, need, refs = CASES["fbts-ev.de"]
    res = _eval("fbts-ev.de", name, url.replace("https", "http"), need,
                [{"url": u, "html": _f(n)} for u, n in refs])
    _fails_only(res, "technical")


def test_planted_technical_robots_disallow():
    res = _case("fbts-ev.de", ok=False, reason="robots.txt disallows")
    assert "technical" in res["failed"] and not res["approved"]
    assert "robots" in json.dumps(_by(res)["technical"]["evidence"])


def test_planted_fit_quote_not_on_page():
    name, url, need, refs = CASES["fbts-ev.de"]
    res = _eval("fbts-ev.de", name, url, {**need, "quote": "Der Qualifikationsrahmen ist alt."},
                [{"url": u, "html": _f(n)} for u, n in refs])
    _fails_only(res, "fit")


def test_planted_fit_iu_field_never_from_outside():
    name, url, need, refs = CASES["fbts-ev.de"]
    res = _eval("fbts-ev.de", name, url, {"kind": "field", "key": "price", "quote": need["quote"]},
                [{"url": u, "html": _f(n)} for u, n in refs])
    _fails_only(res, "fit")


# ---------------- record, merged config, overrule, refresh ----------------

def test_record_logs_each_eval_and_merges_into_config(tmp_path):
    from pipeline import decisions
    res = _case("www.kmk.org")
    path, ddir = tmp_path / "approvals.json", tmp_path / "decisions"
    se.record(res, path, ddir, at=NOW)
    log = decisions.load_decisions(ddir, se.LOG_SLUG)
    evals = [d for d in log if d["subject"].startswith("source_eval:www.kmk.org:")]
    assert [d["subject"].rsplit(":", 1)[1] for d in evals] == ALL
    assert all(d["who"] == "pipeline" and d["evidence"] for d in evals)
    final = [d for d in log if d["subject"] == "source:www.kmk.org"]
    assert final[-1]["action"] == "approve" and final[-1]["reason"].startswith("source evals passed")
    cfg = se.with_approved_hosts(_cfg_without("www.kmk.org"), se.load_approvals(path))
    assert "www.kmk.org" in cfg["tiers"][2]["domains"]
    assert cfg["publishers"]["www.kmk.org"]["publisher"]
    assert cfg["independent_fields"]["www.kmk.org"] == ["next_degree"]   # only what it showed


def test_rejected_host_stays_out_and_names_the_failing_eval(tmp_path):
    host = "www.studycheck.de"
    res = _eval(host, "studycheck", f"https://{host}/x/", {"kind": "field", "key": "next_degree",
                                                           "quote": NEXT}, REF_ALL)
    path = tmp_path / "a.json"
    se.record(res, path, tmp_path / "d", at=NOW)
    entry = se.load_approvals(path)["hosts"][host]
    assert entry["status"] == "rejected" and "kind" in entry["failed"]
    cfg = se.with_approved_hosts(BASE, se.load_approvals(path))
    assert host not in cfg["tiers"][2]["domains"] and host not in cfg["publishers"]


def test_term_approval_adds_no_fact_field(tmp_path):
    path = tmp_path / "a.json"
    se.record(_case("fbts-ev.de"), path, tmp_path / "d", at=NOW)
    cfg = se.with_approved_hosts(BASE, se.load_approvals(path))
    assert "fbts-ev.de" in cfg["tiers"][2]["domains"]
    assert not cfg["independent_fields"].get("fbts-ev.de")


def test_approved_host_proves_its_field_through_the_fact_gate(tmp_path):
    """End to end: after the evals, a fact from the new host passes authority; before, not."""
    from pipeline.facts import build_fact_file, load_fields
    from pipeline.fetch import write_snapshot
    host = "www.kmk.org"
    src = tmp_path / "src"
    sid = write_snapshot(src, CASES[host][1], _f("kmk_page"), NOW, 2,
                         {"role": "independent"}).name
    raw = [{"field": "next_degree", "value": "Master nach dem Bachelor", "quote": NEXT,
            "source_id": sid}]
    before = build_fact_file("x", raw, load_fields(), src, _cfg_without(host))
    assert before["facts"] == []
    path = tmp_path / "a.json"
    se.record(_case(host), path, tmp_path / "d", at=NOW)
    after = build_fact_file("x", raw, load_fields(), src,
                            se.with_approved_hosts(_cfg_without(host), se.load_approvals(path)))
    assert [f["field"] for f in after["facts"]] == ["next_degree"], after["rejected"]


def test_overrule_by_the_user(tmp_path):
    from pipeline import decisions
    path, ddir = tmp_path / "a.json", tmp_path / "d"
    se.record(_case("www.kmk.org"), path, ddir, at=NOW)
    se.overrule("www.kmk.org", False, "not for this programme", path, ddir, at=NOW)
    cfg = se.with_approved_hosts(_cfg_without("www.kmk.org"), se.load_approvals(path))
    assert "www.kmk.org" not in cfg["tiers"][2]["domains"]
    last = decisions.load_decisions(ddir, se.LOG_SLUG)[-1]
    assert last["who"] == "user" and last["overrules"]


def test_forum_cannot_be_overruled_into_facts(tmp_path):
    host = "www.fernstudi.net"
    path, ddir = tmp_path / "a.json", tmp_path / "d"
    res = _eval(host, "fernstudi", f"https://{host}/x/", {"kind": "field", "key": "next_degree",
                                                          "quote": NEXT}, REF_ALL, cfg=BASE)
    se.record(res, path, ddir, at=NOW)
    with pytest.raises(ValueError):
        se.overrule(host, True, "please", path, ddir, at=NOW)


def test_results_list_for_the_workbench(tmp_path):
    path = tmp_path / "a.json"
    se.record(_case("www.kmk.org"), path, tmp_path / "d", at=NOW)
    se.record(_eval("www.studycheck.de", "studycheck", "https://www.studycheck.de/x/",
                    {"kind": "field", "key": "next_degree", "quote": NEXT}, REF_ALL),
              path, tmp_path / "d", at=NOW)
    rows = se.results(path)
    assert {r["host"]: r["status"] for r in rows} == {"www.kmk.org": "approved",
                                                      "www.studycheck.de": "rejected"}
    assert all("evals" in r and "publisher" in r for r in rows)


def test_suite_ignores_repo_approvals():
    """conftest points the approvals file to a missing path: tests never read data/."""
    assert not se.APPROVALS_PATH.exists() and "data" not in se.APPROVALS_PATH.parts[-3:-1]


# ---------------- runner: fetch through fetch_all, fake HTTP ----------------

def _transport(pages, robots="User-agent: *\nAllow: /\n"):
    def handler(req):
        url = str(req.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text=robots)
        if url in pages:
            return httpx.Response(200, text=pages[url])
        return httpx.Response(404, text="")
    return httpx.MockTransport(handler)


def _run(tmp_path, robots="User-agent: *\nAllow: /\n", url="https://fbts-ev.de/qr/"):
    pages = {"https://fbts-ev.de/qr/": _f("fbts_page"),
             "https://fbts-ev.de/impressum/": _f("fbts_impressum")}
    return se.run_host_evals(url, CASES["fbts-ev.de"][2],
                             [{"url": "https://verwaltung.bund.de/x",
                               "html": _f("ref_land_names_fbts")}],
                             BASE, tmp_path / "evals", transport=_transport(pages, robots),
                             pause_seconds=0, backoff_seconds=0)


def test_runner_fetches_page_and_impressum(tmp_path):
    res = _run(tmp_path)
    assert res["approved"], res["evals"]
    assert res["impressum_url"] == "https://fbts-ev.de/impressum/" and res["impressum_hash"]
    assert not (tmp_path / "evals").joinpath("..", "sources").exists()


def test_runner_robots_disallow_fails_technical(tmp_path):
    res = _run(tmp_path, robots="User-agent: *\nDisallow: /\n")
    assert not res["approved"] and "technical" in res["failed"]


def test_runner_never_fetches_a_forum(tmp_path):
    res = se.run_host_evals("https://www.fernstudi.net/x/", CASES["fbts-ev.de"][2], REF_ALL,
                            BASE, tmp_path / "e", transport=_transport({}), pause_seconds=0)
    assert not res["approved"] and "kind" in res["failed"]


def test_refresh_reruns_only_when_impressum_changes(tmp_path):
    path, ddir = tmp_path / "a.json", tmp_path / "d"
    se.record(_run(tmp_path), path, ddir, at=NOW)
    calls = []

    def rerun(entry):
        calls.append(entry["host"])
        return _run(tmp_path)

    same = {"https://fbts-ev.de/impressum/": _f("fbts_impressum")}
    assert se.refresh(path, ddir, fetch_impressum=same.get, rerun=rerun) == []
    changed = {"https://fbts-ev.de/impressum/": _f("fbts_impressum").replace("Musterweg 1",
                                                                             "Neuer Weg 2")}
    assert se.refresh(path, ddir, fetch_impressum=changed.get, rerun=rerun) == ["fbts-ev.de"]
    assert calls == ["fbts-ev.de"]


def test_evaluate_new_host_fetches_referrers_and_records(tmp_path):
    """The one call for term research, discover and facts research: referrer pages by URL."""
    from pipeline import decisions
    pages = {"https://fbts-ev.de/qr/": _f("fbts_page"),
             "https://fbts-ev.de/impressum/": _f("fbts_impressum"),
             "https://verwaltung.bund.de/x": _f("ref_land_names_fbts")}
    path, ddir = tmp_path / "a.json", tmp_path / "d"
    entry = se.evaluate_new_host("https://fbts-ev.de/qr/", CASES["fbts-ev.de"][2],
                                 ["https://verwaltung.bund.de/x"], sources_cfg=BASE,
                                 out_dir=tmp_path / "e", path=path, decisions_dir=ddir,
                                 transport=_transport(pages), pause_seconds=0,
                                 backoff_seconds=0)
    assert entry["status"] == "approved" and entry["terms"]
    assert decisions.load_decisions(ddir, se.LOG_SLUG)[-1]["action"] == "approve"


def test_cli_lists_results(tmp_path, monkeypatch, capsys):
    from pipeline import run
    path = tmp_path / "a.json"
    se.record(_case("www.kmk.org"), path, tmp_path / "d", at=NOW)
    monkeypatch.setattr(se, "APPROVALS_PATH", path)
    assert run.main(["source-evals", "--list"]) == 0
    assert "www.kmk.org" in capsys.readouterr().out


# ---------------- the checks live in config/source_evals.yaml (the user: "track the checks
# somewhere so they can be reviewed and maybe edited") ----------------

def _rules():
    return copy.deepcopy(se.load_eval_rules())


def _fbts(rules):
    name, url, need, refs = CASES["fbts-ev.de"]
    page = {"url": url, "html": _f("fbts_page"), "ok": True, "reason": ""}
    imp = {"url": "https://fbts-ev.de/impressum/", "html": _f("fbts_impressum")}
    return se.evaluate_host(page, imp, need, [{"url": u, "html": _f(n)} for u, n in refs],
                            _cfg_without("fbts-ev.de"), rules)


def test_every_eval_has_a_plain_description():
    rules = se.load_eval_rules()
    assert se.eval_ids(rules) == ALL
    assert all(len(d) > 20 for d in se.descriptions(rules).values())
    assert all(e["description"] for e in _case("www.kmk.org")["evals"])


def test_editing_the_yaml_adds_a_blocked_kind():
    assert _fbts(_rules())["approved"]
    rules = _rules()
    rules["kind"]["reject"]["subject_associations"] = "Fachbereichstag"
    res = _fbts(rules)
    assert not res["approved"] and res["failed"] == ["kind"]
    assert "subject_associations" in json.dumps(res["evals"])


def test_editing_the_yaml_changes_required_items_and_vouching_tiers():
    rules = _rules()
    rules["publisher"]["required"] = ["publisher", "address", "legal_form", "register"]
    assert _fbts(rules)["failed"] == ["publisher"]
    rules = _rules()
    rules["trust_chain"]["vouching_tiers"] = [1]
    assert _fbts(rules)["failed"] == ["trust_chain"]


def test_switching_an_eval_off_in_the_yaml():
    rules = _rules()
    rules["evals"] = [e for e in rules["evals"] if e["id"] != "trust_chain"]
    name, url, need, _ = CASES["fbts-ev.de"]
    res = se.evaluate_host({"url": url, "html": _f("fbts_page"), "ok": True}, {
        "url": "https://fbts-ev.de/impressum/", "html": _f("fbts_impressum")}, need, [],
        _cfg_without("fbts-ev.de"), rules)
    assert res["approved"] and "trust_chain" not in [e["eval"] for e in res["evals"]]


def test_unknown_eval_in_yaml_is_an_error():
    rules = _rules()
    rules["evals"].append({"id": "vibes", "description": "x"})
    with pytest.raises(ValueError):
        se.eval_ids(rules)


def test_results_file_holds_per_eval_result_date_decision_and_overrule(tmp_path):
    path = tmp_path / "sources" / "host_evals.json"
    se.record(_case("www.kmk.org"), path, tmp_path / "d", at=NOW)
    se.overrule("www.kmk.org", False, "the user says no", path, tmp_path / "d", at=NOW)
    e = json.loads(path.read_text(encoding="utf-8"))["hosts"]["www.kmk.org"]
    assert [x["eval"] for x in e["evals"]] == ALL
    assert all({"passed", "snippet", "at", "description"} <= set(x) for x in e["evals"])
    assert e["decision"]["action"] == "approve" and e["decision"]["who"] == "pipeline"
    assert e["overruled"]["approve"] is False
    import inspect
    assert '"sources" / "host_evals.json"' in inspect.getsource(se)


# ---------------- code review 2026-12-04: planted cases ----------------

def test_rerun_keeps_the_users_overrule(tmp_path):
    path, ddir = tmp_path / "a.json", tmp_path / "d"
    se.record(_case("www.kmk.org"), path, ddir, at=NOW)
    se.overrule("www.kmk.org", False, "no", path, ddir, at=NOW)
    se.record(_case("www.kmk.org"), path, ddir, at=NOW)          # e.g. a refresh
    cfg = se.with_approved_hosts(_cfg_without("www.kmk.org"), se.load_approvals(path))
    assert "www.kmk.org" not in cfg["tiers"][2]["domains"]


def test_overrule_never_adds_an_iu_field(tmp_path):
    path, ddir = tmp_path / "a.json", tmp_path / "d"
    name, url, need, refs = CASES["fbts-ev.de"]
    res = _eval("fbts-ev.de", name, url, {"kind": "field", "key": "price", "quote": need["quote"]},
                [{"url": u, "html": _f(n)} for u, n in refs])
    se.record(res, path, ddir, at=NOW)
    se.overrule("fbts-ev.de", True, "yes", path, ddir, at=NOW)
    cfg = se.with_approved_hosts(BASE, se.load_approvals(path))
    assert "price" not in (cfg["independent_fields"].get("fbts-ev.de") or [])


@pytest.mark.parametrize("url", ["https://fernstudi.net/x/", "https://www.fernstudi.net:443/x/",
                                 "https://www.fernstudi.net./x/"])
def test_forum_spelling_variants_are_still_forums(url):
    res = se.evaluate_host({"url": url, "html": _f("fbts_page"), "ok": True},
                           {"url": url, "html": _f("fbts_impressum")}, CASES["fbts-ev.de"][2],
                           [{"url": "https://verwaltung.bund.de/x", "html": "<p>fernstudi.net</p>"}],
                           BASE)
    assert not res["approved"] and "kind" in res["failed"]


def test_impressum_redirect_to_another_host_is_not_used(tmp_path):
    def handler(req):
        url = str(req.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if url == "https://fbts-ev.de/qr/":
            return httpx.Response(200, text=_f("fbts_page"))
        if url.startswith("https://fbts-ev.de/impressum"):
            return httpx.Response(301, headers={"location": "https://web.arbeitsagentur.de/impressum/"})
        if url == "https://web.arbeitsagentur.de/impressum/":
            return httpx.Response(200, text=_f("ba_impressum"))
        return httpx.Response(404, text="")
    res = se.run_host_evals("https://fbts-ev.de/qr/", CASES["fbts-ev.de"][2],
                            [{"url": "https://verwaltung.bund.de/x", "html": _f("ref_land_names_fbts")}],
                            BASE, tmp_path / "e", transport=httpx.MockTransport(handler),
                            pause_seconds=0, backoff_seconds=0)
    assert not res["approved"] and "publisher" in res["failed"]


def test_title_alone_does_not_make_a_public_body():
    host = "www.mein-studienblog.de"
    page = _f("blog_page").replace("Mein Weg ins Studium - Studienblog",
                                   "Bundesagentur für Arbeit Körperschaft des öffentlichen Rechts")
    page = page.replace("Ein Blog über das Studium", "")
    res = _eval(host, "blog", f"https://{host}/x/", {"kind": "field", "key": "next_degree",
                                                     "quote": NEXT}, REF_ALL, page_html=page)
    assert not _by(res)["kind"]["passed"]


def test_association_with_only_generic_study_words_fails_kind():
    imp = (_f("fbts_impressum").replace("Fachbereichstag Soziale Arbeit e.V.", "Studium Infos e.V.")
           .replace("Der Fachbereichstag ist der Zusammenschluss der Hochschulen mit Studiengängen "
                    "der Sozialen Arbeit.", "Wir informieren über Studium und Lehre."))
    assert "kind" in _case("fbts-ev.de", imp_html=imp)["failed"]


@pytest.mark.parametrize("form", ["OHG", "e.K.", "Ltd", "SE"])
def test_more_commercial_forms_are_rejected(form):
    imp = _f("fbts_impressum").replace("Fachbereichstag Soziale Arbeit e.V.",
                                       f"Fachbereichstag Soziale Arbeit {form}")
    assert "kind" in _case("fbts-ev.de", imp_html=imp)["failed"]


def test_state_recognised_university_without_private_word_is_rejected():
    imp = _f("private_uni_impressum").replace("staatlich anerkannte private Hochschule",
                                              "staatlich anerkannte Hochschule")
    res = _eval("www.beispiel-hochschule.de", "private_uni", "https://www.beispiel-hochschule.de/x/",
                {"kind": "field", "key": "next_degree", "quote": NEXT}, REF_ALL, imp_html=imp)
    assert "private_university" in json.dumps(_by(res)["kind"]["evidence"])


def test_handelsregister_is_no_legal_form_and_is_commercial():
    imp = (_f("fbts_impressum").replace(" e.V.", "")
           .replace("Eingetragen im Vereinsregister des Amtsgerichts Musterstadt",
                    "Handelsregister: HRA 1"))
    res = _case("fbts-ev.de", imp_html=imp)
    assert {"publisher", "kind"} <= set(res["failed"])


def test_fit_quote_must_be_about_the_field():
    name, url, need, refs = CASES["www.wissenschaftsrat.de"]
    res = _eval("www.wissenschaftsrat.de", name, url, {**need, "key": "career_pay"},
                [{"url": u, "html": _f(n)} for u, n in refs])
    assert res["failed"] == ["fit"]


def test_malformed_approvals_file_is_ignored(tmp_path):
    for bad in ("[]", '"x"', '{"hosts": []}', '{"hosts": {"a.de": "x"}}',
                '{"hosts": {"a.de": {"status": "approved", "overruled": {}}}}'):
        p = tmp_path / "a.json"
        p.write_text(bad, encoding="utf-8")
        se.with_approved_hosts(BASE, se.load_approvals(p))      # never crashes a step


def test_fit_only_failure_keeps_earlier_evidence(tmp_path):
    path, ddir = tmp_path / "a.json", tmp_path / "d"
    se.record(_case("www.kmk.org"), path, ddir, at=NOW)
    name, url, need, refs = CASES["www.kmk.org"]
    res = _eval("www.kmk.org", name, url, {**need, "key": "career_pay"},
                [{"url": u, "html": _f(n)} for u, n in refs])
    se.record(res, path, ddir, at=NOW)
    e = se.load_approvals(path)["hosts"]["www.kmk.org"]
    assert e["status"] == "approved" and e["need"]["key"] == "next_degree"
    assert e["fields"] == ["next_degree"] and e["last_attempt"]["failed"] == ["fit"]


def test_lost_impressum_is_re_evaluated(tmp_path):
    path, ddir = tmp_path / "a.json", tmp_path / "d"
    se.record(_run(tmp_path), path, ddir, at=NOW)
    assert se.refresh(path, ddir, fetch_impressum=lambda u: None,
                      rerun=lambda e: _run(tmp_path)) == ["fbts-ev.de"]


def test_refresh_all_fetches_the_impressum_and_reruns_on_change(tmp_path):
    """refresh_all with real fetch_all calls (fake HTTP): a changed Impressum re-runs every
    eval with the stored page, need and referrers (code audit 2026-12-05: coverage)."""
    path, ddir = tmp_path / "a.json", tmp_path / "d"
    se.record(_run(tmp_path), path, ddir, at=NOW)
    pages = {"https://fbts-ev.de/qr/": _f("fbts_page"),
             "https://fbts-ev.de/impressum/": _f("fbts_impressum").replace("Musterweg 1",
                                                                           "Neuer Weg 2"),
             "https://verwaltung.bund.de/x": _f("ref_land_names_fbts")}
    redone = se.refresh_all(path, ddir, sources_cfg=BASE, out_dir=tmp_path / "e2",
                            transport=_transport(pages), pause_seconds=0, backoff_seconds=0)
    assert redone == ["fbts-ev.de"]
    assert se.load_approvals(path)["hosts"]["fbts-ev.de"]["status"] == "approved"
    assert se.refresh_all(path, ddir, sources_cfg=BASE, out_dir=tmp_path / "e3",
                          transport=_transport(pages), pause_seconds=0,
                          backoff_seconds=0) == []
