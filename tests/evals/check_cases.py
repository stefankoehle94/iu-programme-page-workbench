"""Check evals (the user's plan 2026-12-03, item 2): per Workbench check one known-good page
and one planted-bad page. good() passes every check; BAD[row]() breaks exactly that check's
rule. Offline, no model: the judge answer is part of the inputs."""
import copy
import json
from pathlib import Path

from bs4 import BeautifulSoup

from pipeline.build.render import render
from pipeline.lighthouse import load_lighthouse_config, summarize
from tests.planted_errors.build import fixtures as fx

LH = Path(__file__).resolve().parent.parent / "planted_errors" / "lighthouse"
SOURCE_URLS = {**{sid: m["url"] for sid, m in fx.SOURCE_META.items()}, fx.EXT_SRC: fx.EXT_URL}


def good_facts():
    """Every fact the good page cites: the fixture facts, the fact box's ECTS fact and one
    outside-world career fact (so external_framing runs instead of being not_run)."""
    facts = fx.facts_with_ects()
    facts[fx.EXT_FACT_ID] = fx.external_fact()
    return facts


FAQ_Q = "Kann ich ohne Abitur studieren?"


def with_faq(page, answered=True):
    """The FAQ section (pipeline/build/faq.py): one picked question, answered from its fact."""
    page = copy.deepcopy(page)
    sec = {"key": "faq", "heading": "Häufige Fragen", "table": [],
           "sentences": [{"id": "s90", "text": "Du kannst mit Abitur oder Fachabitur studieren.",
                          "type": "fact", "fact_ids": ["f_abitur"]}] if answered else [],
           "faq": [{"question": FAQ_Q, "sentence_ids": ["s90"]}] if answered else []}
    keys = [s["key"] for s in page["sections"]]
    page["sections"].insert(keys.index("next_step") if "next_step" in keys else len(keys), sec)
    page["faq_plan"] = [{"id": "q_1", "question": FAQ_Q, "fact_ids": ["f_abitur"]}]
    return page


def good_page():
    page = fx.edit_sentence(fx.good_page_with_fact_box(), "s7", text=fx.GOOD_EXTERNAL_SENTENCE,
                            fact_ids=[fx.EXT_FACT_ID])
    return with_faq(page)


def _lighthouse(name="good.json"):
    cfg = load_lighthouse_config()
    lhr = json.loads((LH / name).read_text(encoding="utf-8"))
    res = {}
    for ff in cfg.get("form_factors") or []:
        s = summarize(lhr, cfg)
        s["form_factor"] = ff
        res[ff] = s
    return {"page": {"slug": "testprogramm", "rel": ""}, "audited_at": "2026-12-03T00:00:00Z",
            "label": "built page", "results": res}, cfg


def inputs(page=None, html=None, judge=None, facts=None, keyword_map=None, top_gaps=(),
           lighthouse="good.json"):
    page = page or good_page()
    facts = facts or good_facts()
    lh, lh_cfg = _lighthouse(lighthouse)
    return {"page": page, "html": html or render(page, facts, SOURCE_URLS),
            "facts_by_id": facts, "judge": judge or fx.judge_ok(page),
            "keyword_map": keyword_map or fx.keyword_map_primary(), "allowed": fx.ALLOWED,
            "source_urls": SOURCE_URLS, "sources_cfg": fx.sources_cfg_with_external(), "top_gaps": list(top_gaps),
            "lighthouse": lh, "lighthouse_cfg": lh_cfg, "programme_name": fx.PROGRAMME["name"]}


def good():
    return inputs()


def _edit(sid, **changes):
    return fx.edit_sentence(good_page(), sid, **changes)


def _html_edit(fn):
    page = good_page()
    soup = BeautifulSoup(render(page, good_facts(), SOURCE_URLS), "html.parser")
    fn(soup)
    return inputs(page=page, html=str(soup))


def bad_claims_backed():
    page = good_page()
    return inputs(page=page, judge=fx.judge_ok(page, {"s3": "unsupported"}))


def bad_facts_allowed():
    return inputs(page=_edit("s3", fact_ids=["f_price_fern", "f_rejected"]))


def bad_numbers_in_facts():
    return inputs(page=_edit("s3", text="Regulär kostet das Fernstudium 299 € im Monat."))


def bad_external_framing():
    return inputs(page=_edit("s7", text="Nach dem Studium wirst Du Beratung und Betreuung machen."))


def bad_price_label():
    return inputs(page=_edit("s3", text="Das Fernstudium kostet 359 € im Monat."))


def bad_top_facts():
    return inputs(top_gaps=["price"])


def bad_no_proof_on_page():
    return _html_edit(lambda s: s.find("main").append(BeautifulSoup("<p>Quelle: iu.de</p>", "html.parser")))


def bad_tone_voice():
    return inputs(page=_edit("s2", text="Hier sehen Sie die Kosten."))


def bad_readability():
    long = ("Durch die Kombination professionsspezifischer und transdisziplinärer "
            "Wissenschaftsbestände erhältst Du einen Abschluss, der Dich zur eigenverantwortlichen "
            "Gestaltung komplexer Handlungsfelder in unterschiedlichsten Organisationsformen befähigt.")
    page = good_page()
    for sec in page["sections"]:
        for s in sec["sentences"]:
            if s["type"] == "framing":
                s["text"] = long
    return inputs(page=page)


def bad_keywords_on_page():
    return inputs(keyword_map=fx.keyword_map_primary(extra=[
        fx.keyword_entry("testprogramm gebuehren stipendium", "section", section="cost"),
        fx.keyword_entry("testprogramm auslandssemester partner", "section", section="admission"),
        fx.keyword_entry("testprogramm karriere gehalt aufstieg", "section", section="career"),
        fx.keyword_entry("testprogramm praxisphase betrieb", "section", section="time_model")]))


def bad_title_meta_h1():
    page = good_page()
    return inputs(page=page, html=fx.set_head(render(page, good_facts(), SOURCE_URLS),
                                              title="Dein Weg"))


def bad_no_keyword_stuffing():
    kw = "Testprogramm studieren"
    return inputs(page=_edit("s2", text=" ".join([f"{kw}."] * 5)))


def bad_one_primary_cta():
    return _html_edit(lambda s: s.find("main").append(BeautifulSoup(
        '<a class="cta" data-cta="primary" href="/bewerben">Jetzt bewerben</a>', "html.parser")))


def bad_headings():
    page = good_page()
    next(s for s in page["sections"] if s["key"] == "cost")["heading"] = "Deine Zukunft. Startet durch."
    return inputs(page=page)


def bad_page_design():
    return _html_edit(lambda s: s.find("header").find("a").__setitem__("data-cta", "primary"))


def bad_faq():
    """Planted: the most asked question is picked but missing from the page."""
    page = fx.edit_sentence(fx.good_page_with_fact_box(), "s7", text=fx.GOOD_EXTERNAL_SENTENCE,
                            fact_ids=[fx.EXT_FACT_ID])
    return inputs(page=with_faq(page, answered=False))


def bad_lighthouse():
    return inputs(lighthouse="tbt_high.json")


BAD = {name[len("bad_"):]: fn for name, fn in dict(globals()).items() if name.startswith("bad_")}
