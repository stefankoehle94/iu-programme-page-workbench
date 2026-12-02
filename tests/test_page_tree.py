"""Page tree (the user 2026-12-02): one generated page per existing iu.de page at any depth
(overview, study model, variant), cross-linked, per-scope facts, the same gates on every page.
Tests first: load_layers(brief), requests_for(extra_pages, model inheritance), links_for,
render links section, assemble page["links"], gate "links", command.build_tree and
`build --programme X --tree` do not exist yet. Offline, fake runners only.
Plants: tests/planted_errors/page_tree/*.py (first line '# PLANTS: ... Must ...').

Pinned here (document for the coder):
 * command.build(..., links=None, link_targets=None): `links` = this page's links_for list,
   `link_targets` = every request id of the set; they become build_cfg["page_links"] /
   build_cfg["page_link_targets"]. build_tree passes both.
 * a page without links has no "links" key worth reading (page.get("links") falsy).
 * the gate "links" is not in required_checks; any fail still blocks release (failed gate).
 * tests/planted_errors/build/fixtures.py NOT_APPLICABLE_OK gains "links" (changed with this file).
"""
import json
import re
import runpy
from pathlib import Path, PurePosixPath

import pytest
import yaml
from bs4 import BeautifulSoup

from pipeline.build import request as R
from pipeline.build.render import render
from pipeline.build.request import output_dir, request_id
from tests.planted_errors.build import fixtures as fx
from tests.test_phase5_offline import EchoRunner, make_root

ROOT = Path(__file__).resolve().parents[1]
PLANT_DIR = ROOT / "tests" / "planted_errors" / "page_tree"
PT = R.load_page_types()
PROGRAMMES = [{"slug": "psychologie", "name": "Psychologie", "degree": "B.A."}]


def _plant(name):
    return runpy.run_path(str(PLANT_DIR / f"{name}.py"))


def _layers_file(root, slug, entries):
    p = Path(root) / R.LAYERS_FILE.format(slug=slug)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(entries), encoding="utf-8")


def _brief(root, slug, text):
    p = Path(root) / "data/briefs" / f"{slug}.yaml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


@pytest.mark.parametrize("path", sorted(PLANT_DIR.glob("*.py")), ids=lambda p: p.stem)
def test_plant_files_say_what_they_plant(path):
    first = path.read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("# PLANTS:") and "Must" in first


# ---------- 1. real config ----------

def test_real_config_layer_pages_and_extra_pages():
    assert PT["layer_pages"] == ["study_model", "variant"]
    assert PT["extra_pages"] == []


# ---------- 2. load_layers: file, then brief, else None ----------

SLUG = "psychologie"
FERN = {"layer": "study_model", "scope": "fernstudium", "url": "https://x.test/f/", "model": "Fernstudium"}
PROG = {"layer": "programme", "scope": "", "url": "https://x.test/", "model": None}
BRIEF_PAGES = [{"layer": "study_model", "scope": "fernstudium", "model": "Fernstudium"},
               {"layer": "variant", "scope": "fernstudium/180-ects-de", "model": None}]


def test_load_layers_file_wins_over_the_brief(tmp_path):
    _layers_file(tmp_path, SLUG, [PROG, FERN])
    _brief(tmp_path, SLUG, yaml.safe_dump({"pages": BRIEF_PAGES}))
    assert R.load_layers(SLUG, root=tmp_path) == [PROG, FERN]


def test_load_layers_reads_pages_from_the_brief_when_no_file(tmp_path):
    _brief(tmp_path, SLUG, yaml.safe_dump({"programme": SLUG, "pages": BRIEF_PAGES}))
    assert R.load_layers(SLUG, root=tmp_path) == BRIEF_PAGES


def test_load_layers_no_file_no_brief_is_none(tmp_path):
    assert R.load_layers(SLUG, root=tmp_path) is None


def test_plant_brief_without_pages_is_none_not_guessed(tmp_path):
    _brief(tmp_path, SLUG, _plant("brief_without_pages")["BRIEF"])
    assert R.load_layers(SLUG, root=tmp_path) is None


@pytest.mark.parametrize("name", ["brief_pages_not_a_list", "brief_pages_item_not_a_mapping"])
def test_plant_bad_brief_pages_raise(tmp_path, name):
    _brief(tmp_path, SLUG, _plant(name)["BRIEF"])
    with pytest.raises(ValueError):
        R.load_layers(SLUG, root=tmp_path)


# ---------- 3. requests_for on the real config ----------

VARIANT_SCOPES = [f"fernstudium/{s}" for s in (
    "180-ects-de", "180-ects-en", "120-ects-de", "120-ects-en", "90-ects-de", "90-ects-en",
    "60-ects-de", "60-ects-en")]
PSY_LAYERS = ([PROG, FERN]
              + [{"layer": "variant", "scope": s, "url": "https://x.test/" + s, "model": None}
                 for s in VARIANT_SCOPES])


def test_psychologie_shape_gives_ten_requests_overview_first_file_order_no_sea():
    reqs = R.requests_for(SLUG, PSY_LAYERS, PT)
    assert len(reqs) == 10
    assert [(r["page_type"], r["scope"]) for r in reqs] == (
        [("overview", ""), ("study_model", "fernstudium")] + [("variant", s) for s in VARIANT_SCOPES])
    assert "sea_landing" not in [r["page_type"] for r in reqs]


def test_every_request_validates_and_ids_are_unique():
    reqs = R.requests_for(SLUG, PSY_LAYERS, PT)
    for r in reqs:
        assert R.validate(r, PT, PROGRAMMES) == [], r
    ids = [request_id(r) for r in reqs]
    assert len(ids) == len(set(ids))


def test_variants_without_model_inherit_the_parent_study_model():
    reqs = R.requests_for(SLUG, PSY_LAYERS, PT)
    assert {r["model"] for r in reqs[1:]} == {"Fernstudium"}


def test_plant_variant_inherits_from_its_own_study_model_not_the_first():
    reqs = R.requests_for(SLUG, _plant("variant_inherits_wrong_model")["LAYERS"], PT)
    by_scope = {r["scope"]: r for r in reqs}
    assert by_scope["duales-studium/dms"]["model"] == "Duales Studium"


def test_plant_variant_without_a_parent_model_is_invalid_naming_model():
    reqs = R.requests_for(SLUG, _plant("variant_without_any_model")["LAYERS"], PT)
    bad = [r for r in reqs if r["scope"] == "duales-studium/dms"]
    assert len(bad) == 1
    errors = R.validate(bad[0], PT, PROGRAMMES)
    assert errors and any("model" in e for e in errors)


def test_sea_landing_only_when_extra_pages_lists_it():
    pt = {**PT, "extra_pages": ["sea_landing"]}
    assert [r["page_type"] for r in R.requests_for(SLUG, [FERN], pt)][-1] == "sea_landing"
    pt2 = {k: v for k, v in PT.items() if k != "extra_pages"}
    assert "sea_landing" not in [r["page_type"] for r in R.requests_for(SLUG, [FERN], pt2)]
    assert "sea_landing" not in [r["page_type"] for r in R.requests_for(SLUG, [FERN], PT)]


def test_requests_for_does_not_mutate_the_layers():
    layers = json.loads(json.dumps(PSY_LAYERS))
    R.requests_for(SLUG, layers, PT)
    assert layers == PSY_LAYERS


# ---------- 4. links_for ----------

def _links(layers=None, root=Path("/r")):
    reqs = R.requests_for(SLUG, layers or PSY_LAYERS, PT)
    return reqs, R.links_for(reqs, "Psychologie")


def _href(src, dst, root=Path("/r")):
    a, b = output_dir(src, root), output_dir(dst, root) / "default.html"
    return PurePosixPath(Path(
        __import__("os").path.relpath(b, a)).as_posix()).as_posix()


def _by_scope(reqs):
    return {r["scope"]: r for r in reqs}


def test_links_for_keys_and_shape():
    reqs, links = _links()
    assert set(links) == {request_id(r) for r in reqs}
    for lst in links.values():
        for l in lst:
            assert set(l) == {"target", "label", "href"} and l["label"] and l["href"]


def test_overview_links_every_study_model_page():
    reqs, links = _links()
    ov = reqs[0]
    assert [l["target"] for l in links[request_id(ov)]] == [request_id(_by_scope(reqs)["fernstudium"])]
    assert links[request_id(ov)][0]["label"] == "Fernstudium"


def test_study_model_links_overview_own_variants_and_sibling_models():
    layers = PSY_LAYERS + [{"layer": "study_model", "scope": "duales-studium", "url": "u",
                            "model": "Duales Studium"}]
    reqs, links = _links(layers)
    sc = _by_scope(reqs)
    got = {l["target"] for l in links[request_id(sc["fernstudium"])]}
    want = ({request_id(reqs[0]), request_id(sc["duales-studium"])}
            | {request_id(sc[s]) for s in VARIANT_SCOPES})
    assert got == want


def test_variant_links_its_study_model_and_the_overview_only():
    reqs, links = _links()
    sc = _by_scope(reqs)
    v = sc["fernstudium/180-ects-de"]
    got = {l["target"]: l["label"] for l in links[request_id(v)]}
    assert set(got) == {request_id(sc["fernstudium"]), request_id(reqs[0])}
    assert got[request_id(reqs[0])] == "Psychologie"


def test_hrefs_are_relative_posix_paths_to_default_html():
    for root in (Path("/r"), Path("/somewhere/else")):
        reqs, links = _links()
        by_id = {request_id(r): r for r in reqs}
        for sid, lst in links.items():
            for l in lst:
                assert l["href"] == _href(by_id[sid], by_id[l["target"]], root), (sid, l)
                assert not l["href"].startswith("/") and l["href"].endswith("default.html")
    sc = _by_scope(reqs)
    v = sc["fernstudium/180-ects-de"]
    # output_dir puts a variant in variant/<scope with '/' → '--'>: two levels below the overview
    assert {l["target"]: l["href"] for l in links[request_id(v)]}[request_id(reqs[0])] == \
        "../../default.html"


def test_labels_per_page_type():
    reqs, links = _links()
    sc = _by_scope(reqs)
    ov_label = {l["target"]: l["label"] for l in links[request_id(reqs[0])]}
    assert ov_label[request_id(sc["fernstudium"])] == "Fernstudium"
    own = {l["target"]: l["label"] for l in links[request_id(sc["fernstudium"])]}
    assert own[request_id(sc["fernstudium/180-ects-de"])] == "Fernstudium: 180 ects de"
    assert own[request_id(reqs[0])] == "Psychologie"


def test_never_a_link_to_itself_and_a_lone_page_has_none():
    reqs, links = _links()
    for sid, lst in links.items():
        assert sid not in [l["target"] for l in lst]
    only = [reqs[0]]
    assert R.links_for(only, "Psychologie") == {request_id(reqs[0]): []}


def test_plant_tree_every_page_reachable_no_cross_model_variant_links():
    reqs, links = _links(_plant("tree_with_unreachable_variant")["LAYERS"])
    sc = _by_scope(reqs)
    dual = links[request_id(sc["duales-studium"])]
    assert request_id(sc["fernstudium/180-ects-de"]) not in [l["target"] for l in dual]
    assert request_id(sc["fernstudium"]) in [l["target"] for l in dual]    # sibling model
    assert request_id(reqs[0]) in [l["target"] for l in dual]
    reached = {l["target"] for lst in links.values() for l in lst}
    assert {request_id(r) for r in reqs} <= reached


def test_links_for_does_not_mutate_requests():
    reqs = R.requests_for(SLUG, PSY_LAYERS, PT)
    before = json.dumps(reqs, sort_keys=True)
    R.links_for(reqs, "Psychologie")
    assert json.dumps(reqs, sort_keys=True) == before


# ---------- 5. render: the "more" section ----------

LINKS = [{"target": "x__overview", "label": "Testprogramm", "href": "../default.html"},
         {"target": "x__study_model__a", "label": "Fernstudium", "href": "../a/default.html"}]
SECTION_HEAD = ('<section id="more" class="more" data-section="more" data-theme="white">'
                '<div class="container"><div><div><span class="label">Mehr</span>'
                '<h2>Mehr zu diesem Studiengang</h2><div class="measure"><ul>')


def _html(links=None):
    page = fx.good_page()
    if links is not None:
        page["links"] = links
    return render(page, build_cfg=fx.build_cfg())


def test_render_without_links_is_byte_identical_to_today():
    plain = _html()
    assert _html([]) == plain and "id=\"more\"" not in plain


def test_render_links_section_before_end_of_main():
    html = _html(LINKS)
    assert SECTION_HEAD in html
    assert html.index(SECTION_HEAD) < html.index("</main>")
    after = html[html.index(SECTION_HEAD):html.index("</main>")]
    assert after.rstrip().endswith("</ul></div></div></div></div></section>")
    for l in LINKS:
        assert (f'<li><a data-link="{l["target"]}" href="{l["href"]}">{l["label"]}</a></li>'
                in html)


def test_render_links_section_parses_as_the_last_section_with_all_links():
    soup = BeautifulSoup(_html(LINKS), "html.parser")
    main = soup.find("main")
    last = main.find_all("section", recursive=False)[-1]
    assert last["id"] == "more" and last["data-theme"] == "white"
    assert [(a["data-link"], a["href"], a.get_text()) for a in last.find_all("a")] == \
        [(l["target"], l["href"], l["label"]) for l in LINKS]


def test_render_links_only_add_the_section():
    plain, linked = _html(), _html(LINKS)
    assert re.sub(r'<section id="more".*?</section>\n?', "", linked, flags=re.S) == plain


# ---------- 6. gate "links" ----------

def _page(name):
    p = _plant(name)
    return {"links": p["LINKS"], "meta": {"request_id": p["REQUEST_ID"]}}, p["TARGETS"]


GOOD_LINKS = [{"target": "x__overview", "label": "X", "href": "../../default.html"}]
GOOD_TARGETS = ["x__overview", "x__study_model__fernstudium"]


def _check(page, targets):
    from pipeline.build.gates import check_links
    return check_links(page, targets)


def test_links_gate_passes_a_good_page():
    r = _check({"links": GOOD_LINKS, "meta": {"request_id": "x__study_model__fernstudium"}},
               GOOD_TARGETS)
    assert r.name == "links" and r.kind == "gate" and r.passed and not r.issues


@pytest.mark.parametrize("page", [{}, {"links": []}])
def test_links_gate_not_run_without_links(page):
    from pipeline.build.gates import status
    page = {**page, "meta": {"request_id": "x__study_model__fernstudium"}}
    assert status(_check(page, GOOD_TARGETS)) == "not_run"


@pytest.mark.parametrize("name", ["link_target_outside_set", "link_empty_href", "link_to_itself"])
def test_plant_bad_links_fail_the_gate(name):
    from pipeline.build.gates import status
    page, targets = _page(name)
    r = _check(page, targets)
    assert status(r) == "fail" and r.issues


def _gates(page, targets, tmp_path):
    from pipeline.build.gates import run_gates
    env_facts = fx.facts_by_id()
    cfg = fx.gate_cfg()
    cfg["build_cfg"] = {**cfg["build_cfg"], "page_link_targets": targets}
    html = render(page, build_cfg=cfg["build_cfg"])
    return {g.name: g for g in run_gates(page, html, env_facts, fx.ALLOWED,
                                         fx.make_sources(tmp_path), fx.SOURCES_CFG, **cfg,
                                         judge=fx.judge_ok(page), glossary=fx.CLEAN_GLOSSARY,
                                         keyword_map=fx.keyword_map_primary())}


def test_run_gates_has_the_links_gate_good_passes_and_no_links_not_run(tmp_path):
    from pipeline.build.gates import status
    page = fx.good_page()
    page["meta"] = {"request_id": "x__study_model__fernstudium"}
    assert status(_gates(page, GOOD_TARGETS, tmp_path)["links"]) == "not_run"
    page["links"] = GOOD_LINKS
    res = _gates(page, GOOD_TARGETS, tmp_path)
    assert status(res["links"]) == "pass"
    assert [n for n, g in res.items() if fx.counts(g)] == []      # known-good still fully good


def test_run_gates_plant_fails_links_and_only_links(tmp_path):
    from pipeline.build.gates import status
    page = fx.good_page()
    bad, targets = _page("link_target_outside_set")
    page["links"], page["meta"] = bad["links"], bad["meta"]
    res = _gates(page, targets, tmp_path)
    assert status(res["links"]) == "fail"


def test_links_is_not_required_but_not_run_is_ok_for_good_pages():
    cfg = yaml.safe_load((ROOT / "config/build.yaml").read_text(encoding="utf-8"))
    assert "links" not in cfg["required_checks"]
    assert "links" in fx.NOT_APPLICABLE_OK


# ---------- 7. build_tree, build(links=) and the end-to-end tree ----------

TSLUG = "baumtest"
TPROG = {"slug": TSLUG, "name": "Baumtest", "degree": "B.A.",
         "hub_url": "https://www.iu.de/bachelor/baumtest/"}
TSRC = "src_iu-de_bachelor_baumtest"
TFERN = "Fernstudium"
V1, V2 = "fernstudium/180-ects-de", "fernstudium/120-ects-de"
TREE_LAYERS = [
    {"layer": "programme", "scope": "", "url": "https://www.iu.de/bachelor/baumtest/", "model": None},
    {"layer": "study_model", "scope": "fernstudium", "url": "https://www.iu.de/bachelor/baumtest/fernstudium/", "model": TFERN},
    {"layer": "variant", "scope": V1, "url": "https://www.iu.de/bachelor/baumtest/fernstudium/180-ects-de/", "model": None},
    {"layer": "variant", "scope": V2, "url": "https://www.iu.de/bachelor/baumtest/fernstudium/120-ects-de/", "model": None},
]


def _fact(fid, field, value, quote, model=None, scope="", **extra):
    return {"id": fid, "field": field, "value": value, "quote": quote, "source_id": TSRC,
            "model": model, "scope": scope, "status": "auto_accepted", "tier": 1, "risk": "high",
            "authority": "iu", "programme": TSLUG, **extra}


def _fact_doc():
    price = lambda fid, v, s, label: _fact(
        fid, "price", v, f"{label} kostet {v} im Monat.", TFERN, s,
        evidence={"price_kind": "regular", "markup": f"<s>{v}</s>"})
    return {"programme": TSLUG, "facts": [
        _fact("f_deg", "degree", "Bachelor of Arts (B.A.)", "Du schließt mit dem Bachelor of Arts (B.A.) ab."),
        _fact("f_recog", "state_recognition", "staatlich anerkannt", "Der Abschluss ist staatlich anerkannt."),
        _fact("f_abitur", "admission_abitur", "Abitur oder Fachabitur", "Zugang mit Abitur oder Fachabitur."),
        price("f_p_fern", "359 €", "fernstudium", "Das Fernstudium"),
        _fact("f_d_fern", "duration", "36 Monate", "Das Fernstudium dauert 36 Monate.", TFERN, "fernstudium"),
        price("f_p_v1", "399 €", V1, "Das Fernstudium mit 180 ECTS"),
        _fact("f_d_v1", "duration", "36 Monate", "Mit 180 ECTS dauert das Fernstudium 36 Monate.", TFERN, V1),
        price("f_p_v2", "299 €", V2, "Das Fernstudium mit 120 ECTS"),
        _fact("f_d_v2", "duration", "24 Monate", "Mit 120 ECTS dauert das Fernstudium 24 Monate.", TFERN, V2),
    ], "gaps": [], "rejected": []}


@pytest.fixture
def troot(tmp_path):
    r = make_root(tmp_path, [], extra_programme=TPROG)
    (r / f"data/facts/{TSLUG}.json").write_text(json.dumps(_fact_doc()), encoding="utf-8")
    (r / "data/sources" / TSRC).mkdir(parents=True)
    (r / "data/sources" / TSRC / "meta.json").write_text(json.dumps(
        {"id": TSRC, "url": TPROG["hub_url"], "tier": 1, "fetched_at": "2026-12-02T00:00:00Z"}),
        encoding="utf-8")
    return r


def _read(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _final_gates(report):
    n = report.get("passed_round") or report.get("kept_round") or len(report["rounds"])
    return {g["name"]: g["status"] for g in report["rounds"][n - 1]["gates"]}


@pytest.fixture
def tree(troot):
    from pipeline.build.command import build_tree
    _layers_file(troot, TSLUG, TREE_LAYERS)
    return troot, build_tree(TSLUG, EchoRunner(), root=troot)


def test_build_tree_returns_one_entry_per_request_in_order(tree):
    root, res = tree
    reqs = R.requests_for(TSLUG, TREE_LAYERS, PT)
    assert [e["request_id"] for e in res] == [request_id(r) for r in reqs]
    assert [e["page_type"] for e in res] == ["overview", "study_model", "variant", "variant"]
    assert [e["scope"] for e in res] == ["", "fernstudium", V1, V2]
    for e in res:
        assert e["code"] in (0, 1) and isinstance(e["summary"], str) and e["summary"]


def test_tree_writes_four_pages_to_their_output_dirs(tree):
    root, res = tree
    for r in R.requests_for(TSLUG, TREE_LAYERS, PT):
        out = output_dir(r, root)
        for name in ("default.html", "page.json", "report.json"):
            assert (out / name).exists(), (out, name)
    assert (root / "data/pages" / TSLUG / "default.html").exists()     # overview: today's place


def test_every_page_passes_the_core_gates_and_links(tree):
    root, _ = tree
    for r in R.requests_for(TSLUG, TREE_LAYERS, PT):
        gates = _final_gates(_read(output_dir(r, root) / "report.json"))
        for name in ("one_primary_cta", "claims_cited", "facts_allowed", "numbers_in_facts",
                     "no_proof_on_page", "links"):
            assert gates.get(name) == "pass", (request_id(r), name, gates.get(name))


def test_every_link_resolves_to_an_existing_default_html(tree):
    root, _ = tree
    seen = 0
    for r in R.requests_for(TSLUG, TREE_LAYERS, PT):
        out = output_dir(r, root)
        soup = BeautifulSoup((out / "default.html").read_text(encoding="utf-8"), "html.parser")
        more = soup.find(id="more")
        assert more is not None, request_id(r)
        for a in more.find_all("a"):
            assert (out / a["href"]).resolve().is_file(), (request_id(r), a["href"])
            seen += 1
    assert seen >= 4


def test_overview_links_to_the_study_model_page(tree):
    root, _ = tree
    reqs = R.requests_for(TSLUG, TREE_LAYERS, PT)
    ov, sm = reqs[0], reqs[1]
    soup = BeautifulSoup((output_dir(ov, root) / "default.html").read_text(encoding="utf-8"),
                         "html.parser")
    a = soup.find(id="more").find("a", attrs={"data-link": request_id(sm)})
    assert a is not None
    assert (output_dir(ov, root) / a["href"]).resolve() == \
        (output_dir(sm, root) / "default.html").resolve()
    assert _read(output_dir(ov, root) / "page.json")["links"]


def test_variant_pages_hold_only_their_own_scope_facts(tree):
    root, _ = tree
    sc = _by_scope(R.requests_for(TSLUG, TREE_LAYERS, PT))
    html = (output_dir(sc[V1], root) / "default.html").read_text(encoding="utf-8")
    assert "f_p_v1" in html and "f_p_v2" not in html


def test_build_with_links_stores_them_on_the_page(troot):
    from pipeline.build.command import build
    reqs = R.requests_for(TSLUG, TREE_LAYERS, PT)
    sm = reqs[1]
    links = R.links_for(reqs, "Baumtest")[request_id(sm)]
    build(TSLUG, EchoRunner(), root=troot, request=sm, links=links,
          link_targets=[request_id(r) for r in reqs])
    assert _read(output_dir(sm, troot) / "page.json")["links"] == links


def test_build_without_links_leaves_page_and_html_without_links(troot):
    from pipeline.build.command import build
    sm = R.requests_for(TSLUG, TREE_LAYERS, PT)[1]
    build(TSLUG, EchoRunner(), root=troot, request=sm)
    assert not _read(output_dir(sm, troot) / "page.json").get("links")
    assert 'id="more"' not in (output_dir(sm, troot) / "default.html").read_text(encoding="utf-8")


def test_plant_self_link_in_a_build_blocks_release(troot):
    from pipeline.build.command import build
    sm = R.requests_for(TSLUG, TREE_LAYERS, PT)[1]
    me = request_id(sm)
    code, _ = build(TSLUG, EchoRunner(), root=troot, request=sm,
                    links=[{"target": me, "label": "x", "href": "default.html"}],
                    link_targets=[me])
    assert code == 1
    assert _final_gates(_read(output_dir(sm, troot) / "report.json"))["links"] == "fail"


def test_no_layers_builds_only_the_overview_and_says_why(troot):
    from pipeline.build.command import build_tree
    res = build_tree(TSLUG, EchoRunner(), root=troot)
    assert [e["page_type"] for e in res[:-1]] == ["overview"]
    last = res[-1]
    assert last["request_id"] is None and last["code"] is None
    assert last["summary"] == ("layer pages not run: no page tree (no layers file and no pages "
                               "in the brief)")
    assert (troot / "data/pages" / TSLUG / "default.html").exists()
    assert not (troot / "data/pages" / TSLUG / "study_model").exists()


def test_tree_from_the_brief_builds_its_pages(troot):
    from pipeline.build.command import build_tree
    _brief(troot, TSLUG, yaml.safe_dump({"pages": [
        {"layer": "study_model", "scope": "fernstudium", "model": TFERN}]}))
    res = build_tree(TSLUG, EchoRunner(), root=troot)
    assert [e["page_type"] for e in res] == ["overview", "study_model"]
    assert (troot / "data/pages" / TSLUG / "study_model/fernstudium/default.html").exists()


# ---------- 8. CLI ----------

def test_run_build_tree_flag_calls_build_tree(monkeypatch):
    import pipeline.build.command as command
    import pipeline.llm as llm
    from pipeline.run import main
    calls = []
    monkeypatch.setattr(command, "build_tree", lambda slug, runner, **k: calls.append(slug) or [
        {"request_id": "x", "page_type": "overview", "scope": "", "code": 0, "summary": "ok"}])
    monkeypatch.setattr(llm, "cached_runner", lambda *a, **k: (lambda **kw: {}))
    assert main(["build", "--programme", "psychologie", "--tree"]) == 0
    assert calls == ["psychologie"]


def test_run_build_without_tree_does_not_call_build_tree(monkeypatch):
    import pipeline.build.command as command
    import pipeline.llm as llm
    from pipeline.run import main
    calls = []
    monkeypatch.setattr(command, "build_tree", lambda *a, **k: calls.append(1) or [])
    monkeypatch.setattr(command, "build", lambda *a, **k: (0, "ok"))
    monkeypatch.setattr(llm, "cached_runner", lambda *a, **k: (lambda **kw: {}))
    assert main(["build", "--programme", "psychologie"]) == 0
    assert calls == []
