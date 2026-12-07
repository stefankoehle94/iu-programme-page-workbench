"""Term research during a build (Control 2026-12-04, the user: "Yes"). Plan:
docs/superpowers/plans/2026-12-04-term-research.md.

A term the judge asks to explain without a glossary entry is researched on approved hosts only
(saved snapshots, then the sitemaps in config), verified word for word, written to the
researched glossary and usable by the reviser in the same build. A term only an unapproved
host defines is an approval item; that host is never requested. No network: fetch is a fake
or an httpx MockTransport."""
import json
from pathlib import Path

import httpx

from pipeline.build import terms as T
from pipeline.build import term_research as R
from pipeline.build.stop_card import stop_card
from pipeline.fetch import write_snapshot
from tests.planted_errors.build import fixtures as fx
from tests.test_build_loop import FakeRunner, run
from pipeline.util import read_yaml

CFG = {"tiers": {1: {"domains": ["www.iu.de"]}, 2: {"domains": ["www.kmk.org"]}, 3: {"domains": []}},
       "blocked": {"domains": ["blog.example"]},
       "publishers": {"www.kmk.org": {"publisher": "Kultusministerkonferenz"}}}
TR = {"sitemaps": ["https://www.iu.de/sitemap.xml"], "max_pages": 3}
TODAY = "2026-12-04"

DEF_PAGE = ("<html><body><main><h1>Was ist Microlearning?</h1>"
            "<p>Viele fragen danach. Microlearning ist an der IU eine Lernform, bei der Du Wissen in sehr kleinen "
            "Einheiten von wenigen Minuten lernst.</p><p>Mehr dazu im Magazin.</p></main></body></html>")
LINK_PAGE = ("<html><body><main><p>Der Kerncurriculum-Rahmen wird vom Fachverband festgelegt: "
             '<a href="https://www.fachverband-test.de/kerncurriculum">Kerncurriculum beim Fachverband</a>.</p>'
             "</main></body></html>")
SITEMAP = ('<?xml version="1.0"?><urlset>'
           "<url><loc>https://www.iu.de/magazin/was-ist-microlearning/</loc></url>"
           "<url><loc>https://www.iu.de/magazin/kerncurriculum-erklaert/</loc></url>"
           "<url><loc>https://www.iu.de/bachelor/testprogramm/</loc></url>"
           "<url><loc>https://other.example/microlearning/</loc></url></urlset>")


class FakeFetch:
    """fetch(urls) -> {url: source dir name or None}: writes the fixture page like fetch_all."""

    def __init__(self, root: Path, pages: dict):
        self.root, self.pages, self.calls = root, pages, []

    def __call__(self, urls):
        out = {}
        for u in urls:
            self.calls.append(u)
            if u in self.pages:
                d = write_snapshot(self.root / "data" / "glossary" / "sources", u, self.pages[u], TODAY, 1)
                out[u] = d.name
            else:
                out[u] = None
        return out


def researcher(tmp_path, pages=None, tr=TR, name="Testprogramm"):
    fetch = FakeFetch(tmp_path, pages if pages is not None else {
        "https://www.iu.de/sitemap.xml": SITEMAP,
        "https://www.iu.de/magazin/was-ist-microlearning/": DEF_PAGE,
        "https://www.iu.de/magazin/kerncurriculum-erklaert/": LINK_PAGE})
    return R.Researcher(tmp_path, CFG, tr, fetch=fetch, programme_name=name, today=TODAY), fetch


# ---------- finding a definition ----------

def test_a_definition_sentence_is_found_word_for_word():
    text = "Viele fragen danach. Microlearning ist eine Lernform, bei der Du Wissen in sehr kleinen Einheiten von wenigen Minuten lernst.\nMehr dazu."
    q = R.find_definition(text, ["Microlearning"])
    assert q == "Microlearning ist eine Lernform, bei der Du Wissen in sehr kleinen Einheiten von wenigen Minuten lernst."
    assert R.find_definition("Unter Microlearning versteht man das Lernen in kurzen Einheiten am Smartphone.",
                             ["Microlearning"]).startswith("Unter Microlearning versteht man")


def test_plant_a_mention_without_a_definition_is_no_quote():
    assert R.find_definition("Im Studium nutzt Du auch Microlearning auf dem Smartphone jeden Tag.",
                             ["Microlearning"]) is None
    assert R.find_definition("Microlearning ist toll.", ["Microlearning"]) is None      # too short to define


def test_plant_a_price_or_loose_sentence_is_no_definition():
    assert R.find_definition("Das Studium bei IU ist ab 199 € im Monat möglich, auch in Teilzeit.",
                             ["Studium"]) is None
    assert R.find_definition("Microlearning auf dem Smartphone mit Lernkarten und kurzen Quizzen ist beliebt.",
                             ["Microlearning"]) is None                          # verb too far from the term
    assert R.find_definition("ECTS (European Credit Transfer System) ist ein System für Leistungspunkte.",
                             ["ECTS"]).startswith("ECTS (European")


def test_plant_a_general_definition_on_iu_de_does_not_count(tmp_path):
    """iu.de proves only IU's own offer: a definition there must be about IU's usage."""
    page = DEF_PAGE.replace("ist an der IU eine", "ist eine")
    rs, _ = researcher(tmp_path, {"https://www.iu.de/sitemap.xml": SITEMAP,
                                  "https://www.iu.de/magazin/was-ist-microlearning/": page})
    assert rs("Microlearning")["result"] == "not_found"


def test_plant_a_sentence_naming_the_programme_is_no_glossary_quote():
    s = "Microlearning ist im Testprogramm eine Lernform in kleinen Einheiten von wenigen Minuten."
    assert R.find_definition(s, ["Microlearning"], programme_name="Testprogramm") is None


def test_sitemap_candidates_are_approved_pages_naming_every_word_of_the_term():
    got = R.sitemap_candidates(SITEMAP, "Microlearning", CFG, max_pages=3)
    assert got == ["https://www.iu.de/magazin/was-ist-microlearning/"]          # other.example: not approved
    assert R.sitemap_candidates(SITEMAP, "Qualifikationsrahmen", CFG, 3) == []


def test_link_hosts_name_unapproved_hosts_whose_link_mentions_the_term():
    assert R.link_hosts(LINK_PAGE, ["Kerncurriculum"], CFG) == ["www.fachverband-test.de"]
    assert R.link_hosts(LINK_PAGE, ["Microlearning"], CFG) == []
    blocked = LINK_PAGE.replace("www.fachverband-test.de", "blog.example")
    assert R.link_hosts(blocked, ["Kerncurriculum"], CFG) == []                 # blocked on purpose


# ---------- research ----------

def test_a_term_defined_on_an_approved_page_gets_a_verified_entry(tmp_path):
    rs, fetch = researcher(tmp_path)
    res = rs("Microlearning")
    assert res["result"] == "found", res
    e = res["entry"]
    assert e["url"] == "https://www.iu.de/magazin/was-ist-microlearning/"
    assert e["quote"].startswith("Microlearning ist an der IU eine Lernform") and e["definition"] == e["quote"]
    assert e["added_by"] == "research" and e["checked"] == TODAY and e["authority"] == "term"
    saved = read_yaml(tmp_path / "data/glossary/researched.yaml")
    assert saved["terms"][0]["id"] == e["id"]
    usable, gaps = T.usable_terms(T.load_researched(tmp_path), CFG)
    assert [t["id"] for t in usable] == [e["id"]] and not gaps
    assert T.verify_terms(usable, lambda u: R.saved_text(tmp_path, u))[0]["ok"]


def test_an_external_definition_names_its_publisher(tmp_path):
    page = DEF_PAGE.replace("Microlearning", "Modularisierung")
    rs, _ = researcher(tmp_path, {"https://www.kmk.org/sitemap.xml": SITEMAP.replace(
        "https://www.iu.de/magazin/was-ist-microlearning/", "https://www.kmk.org/modularisierung/"),
        "https://www.kmk.org/modularisierung/": page}, tr={"sitemaps": ["https://www.kmk.org/sitemap.xml"]})
    e = rs("Modularisierung")["entry"]
    assert e["authority"] == "external" and e["publisher"] == "Kultusministerkonferenz"
    assert e["definition"].startswith("Laut Kultusministerkonferenz") and e["quote"] in page


def test_a_saved_approved_snapshot_is_read_before_any_request(tmp_path):
    write_snapshot(tmp_path / "data" / "sources", "https://www.iu.de/faq/", DEF_PAGE, TODAY, 1)
    rs, fetch = researcher(tmp_path)
    assert rs("Microlearning")["result"] == "found" and fetch.calls == []


def test_plant_a_term_only_an_unapproved_host_defines_is_an_approval_item(tmp_path):
    rs, fetch = researcher(tmp_path)
    res = rs("Kerncurriculum")
    assert res["result"] == "unapproved_host" and res["hosts"] == ["www.fachverband-test.de"]
    assert res["questions"] == ["Approve www.fachverband-test.de as a source?"]
    assert "entry" not in res and not (tmp_path / "data/glossary/researched.yaml").exists()
    assert not any("fachverband-test" in u for u in fetch.calls)               # never requested


def test_plant_a_not_found_term_is_not_researched_again_until_a_source_changes(tmp_path):
    rs, fetch = researcher(tmp_path)
    assert rs("Wahlpflichtbereich")["result"] == "not_found"
    n = len(fetch.calls)
    assert rs("Wahlpflichtbereich")["cached"] is True and len(fetch.calls) == n   # once per build
    rs2, fetch2 = researcher(tmp_path)                                           # the next build
    res = rs2("Wahlpflichtbereich")
    assert res["result"] == "not_found" and res["cached"] is True and fetch2.calls == []
    write_snapshot(tmp_path / "data" / "sources", "https://www.iu.de/neu/", "<p>neu</p>", TODAY, 1)
    rs3, fetch3 = researcher(tmp_path)                                           # a source changed
    assert rs3("Wahlpflichtbereich").get("cached") is not True and fetch3.calls


# ---------- the fetch path ----------

def test_the_fetch_path_never_requests_an_unapproved_host_and_obeys_robots(tmp_path):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /intern/\n")
        return httpx.Response(200, text=DEF_PAGE, headers={"content-type": "text/html"})

    out = R.fetch_pages(["https://www.iu.de/magazin/a/", "https://www.iu.de/intern/b/",
                         "https://www.fachverband-test.de/x", "https://www.kmk.org/c/"],
                        CFG, tmp_path / "g", transport=httpx.MockTransport(handler), pause_seconds=0)
    assert out["https://www.iu.de/magazin/a/"] and out["https://www.kmk.org/c/"]
    assert out["https://www.iu.de/intern/b/"] is None and out["https://www.fachverband-test.de/x"] is None
    assert not any("fachverband-test" in u for u in seen)
    meta = json.loads((tmp_path / "g" / out["https://www.iu.de/magazin/a/"] / "meta.json").read_text())
    assert meta["hash"].startswith("sha256:") and meta["fetched_at"]


# ---------- in the build ----------

EXPLAIN = {"rule": "plain_words", "evidence": "Microlearning", "fix": "Erkläre kurz, was Microlearning ist."}
SENT = "Du lernst mit Microlearning in kleinen Schritten."


class ExplainJudge(FakeRunner):
    """The first judge call asks to explain a term on the page."""

    def __call__(self, *, system, user, schema, model):
        out = super().__call__(system=system, user=user, schema=schema, model=model)
        if "sentences" in out and sum(c["role"] == "judge" for c in self.calls) == 1:
            items = json.loads(user).get("sentences", [])
            out["tone"] = [{**EXPLAIN, "id": it["id"]} for it in items if "Microlearning" in (it.get("text") or "")]
        return out


def _with_term_sentence():
    out = fx.good_writer_output()
    out["sections"][0]["sentences"].append({"text": SENT, "type": "framing", "fact_ids": []})
    return out


def test_a_researched_term_is_used_by_the_reviser_in_the_same_build(tmp_path):
    rs, _ = researcher(tmp_path)
    # a style note alone never starts a reviser round (2026-12-07): a partly sentence does
    runner = ExplainJudge(writer_outputs=[_with_term_sentence()], verdicts=[{2: "partly"}, {}])
    result = run(runner, tmp_path=tmp_path, max_rounds=2, research=rs)
    tr = result["report"]["term_research"]
    assert tr[0]["term"] == "Microlearning" and tr[0]["result"] == "found"
    tid = "term:" + tr[0]["entry"]["id"]
    rev = [json.loads(c["user"]) for c in runner.calls if c["role"] == "reviser"][0]
    assert tid in [t["id"] for t in rev["terms"]]
    fixes = [t["fix"] for t in result["report"]["rounds"][0]["judge"]["tone"]]
    assert any(tid in f for f in fixes)                       # "explain with the glossary"
    assert tid in result["report"]["terms"]


def test_plant_an_unapproved_host_term_gives_a_plainer_word_fix_and_an_approval(tmp_path):
    rs, _ = researcher(tmp_path, {"https://www.iu.de/sitemap.xml": SITEMAP.replace("was-ist-microlearning", "microlearning-links"),
                                  "https://www.iu.de/magazin/microlearning-links/": LINK_PAGE.replace("Kerncurriculum", "Microlearning")})
    runner = ExplainJudge(writer_outputs=[_with_term_sentence()])
    result = run(runner, tmp_path=tmp_path, max_rounds=1, research=rs)
    tr = result["report"]["term_research"][0]
    assert tr["result"] == "unapproved_host" and "entry" not in tr
    fix = result["report"]["rounds"][0]["judge"]["tone"][0]["fix"].lower()
    assert "einfacheres wort" in fix and "term:" not in fix
    card = stop_card({**result["report"], "status": "exception", "open_checks": []}, {})
    assert card["approvals"] == [{"host": "www.fachverband-test.de", "term": "Microlearning",
                                  "question": "Approve www.fachverband-test.de as a source?"}]


def test_a_phrase_is_not_researched(tmp_path):
    rs, fetch = researcher(tmp_path)
    assert rs("Qualifikationsrahmen der Sozialen Arbeit in Deutschland heute")["result"] == "skipped"
    assert fetch.calls == []


def test_the_rationale_lists_each_research_result():
    from pipeline.build.rationale import _decisions
    rows = _decisions("p", {"term_research": [{"term": "Microlearning", "result": "found", "round": 1,
                                                "why": "defined on https://www.iu.de/magazin/x/"}]}, [], {})
    row = next(r for r in rows if isinstance(r, dict) and r["subject"] == "Microlearning")
    assert row["action"] == "term research: found" and "iu.de" in row["reason"]


def test_the_real_config_lists_sitemaps_on_approved_hosts_only():
    root = Path(__file__).resolve().parent.parent
    cfg = read_yaml(root / "config/build.yaml")["term_research"]
    sources = read_yaml(root / "config/sources.yaml")
    from pipeline.fetch import tier_for
    assert cfg["sitemaps"] and all(tier_for(u, sources) in (1, 2) for u in cfg["sitemaps"])
