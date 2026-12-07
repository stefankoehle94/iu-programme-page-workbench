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
    # one study model with its iu.de page (overview basics: layer_cards runs)
    facts["f_sm_fern"] = {**facts["f_deg"], "id": "f_sm_fern", "field": "study_models", "model": "Fernstudium",
                          "value": "Fernstudium", "quote": "Fernstudium", "layer": "study_model",
                          "url": "https://www.iu.de/bachelor/testprogramm/fernstudium/"}
    for f in facts.values():          # S3: each source's check date (the Stand line)
        f.setdefault("source", {})["retrieved_at"] = "2026-11-20T10:00:00Z"
    return facts


FAQ_Q = "Kann ich ohne Abitur studieren?"


def with_faq(page, answered=True):
    """The FAQ section (pipeline/build/faq.py): one picked question, answered from its fact."""
    page = copy.deepcopy(page)
    sec = {"key": "faq", "heading": "Häufige Fragen", "table": [],
           "sentences": [{"id": "s90", "text": "Ja, Du kannst mit Abitur oder Fachabitur studieren.",
                          "type": "fact", "fact_ids": ["f_abitur"]}] if answered else [],
           "faq": [{"question": FAQ_Q, "sentence_ids": ["s90"]}] if answered else []}
    keys = [s["key"] for s in page["sections"]]
    page["sections"].insert(keys.index("next_step") if "next_step" in keys else len(keys), sec)
    page["faq_plan"] = [{"id": "q_1", "question": FAQ_Q, "fact_ids": ["f_abitur"]}]
    return page


HOOK = "Du begleitest Menschen in schwierigen Lagen."


def good_page():
    page = fx.edit_sentence(fx.good_page_with_fact_box(), "s7", text=fx.GOOD_EXTERNAL_SENTENCE,
                            fact_ids=[fx.EXT_FACT_ID])
    # overview basics 2026-12-04; C8: the hook with its chips
    page["hero"] = {"hook": {"text": HOOK}, "proof": [],
                    "chips": [{"label": "Abschluss", "value": "B.A.", "fact_ids": ["f_deg"]}]}
    # the finder (D10, S6): one question from a fact the page also shows as text
    page["interactive"] = {"kind": "finder", "questions": [
        {"id": "time", "text": "Wie viel Zeit hast Du?", "fact_ids": ["f_dur"],
         "options": [{"label": "Viel", "models": ["Fernstudium"]}, {"label": "Wenig", "models": ["Fernstudium"]}]}]}
    from pipeline.build.blocks import build_model_cards
    from pipeline.build.loop import model_links
    links = model_links(list(good_facts().values()))
    page["model_cards"] = build_model_cards(list(good_facts().values()), links)
    page["model_links"] = links                     # the cards link each study model page (internal_links)
    page["images"] = [{"slot": "hero", "source_url": "https://res.cloudinary.com/iugroup/hero.jpg",
                       "logged": True, "why": "the hub page's hero picture"}]
    keys = [s["key"] for s in page["sections"]]
    page["sections"].insert(keys.index("next_step"), {"key": "lead", "heading": "Hol Dir die Broschüre",
                                                      "sentences": [], "table": []})
    page["sections"].insert(1, {"key": "models", "heading": "Deine Studienmodelle", "table": [],
                                "sentences": [{"id": "s95", "text": "Du wählst, wie Du studierst.",
                                               "type": "framing", "fact_ids": []}]})
    # R1 (fact_once): the cost table shows the price, so the sentence doesn't repeat it
    page = fx.edit_sentence(page, "s3", text="Die Preise je Studienmodell siehst Du in der Tabelle.",
                            fact_ids=[], type="framing")
    page = with_faq(page)
    from pipeline.build.seo import set_seo          # SEO checks 2026-12-04: JSON-LD, internal links
    set_seo(page, list(good_facts().values()), fx.PROGRAMME, fx.legacy_build_cfg())
    # C9: a trade-off word with its number
    page = fx.edit_sentence(page, "s5", text="Du planst flexibel: Das Studium dauert 36, 48 oder 72 Monate.")
    return page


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
    return inputs(page=_edit("s3", text="Regulär kostet das Fernstudium 299 € im Monat.", fact_ids=["f_price_fern"], type="fact"))


def bad_external_framing():
    return inputs(page=_edit("s7", text="Nach dem Studium wirst Du Beratung und Betreuung machen."))


def bad_price_label():
    return inputs(page=_edit("s3", text="Das Fernstudium kostet 359 € im Monat.", fact_ids=["f_price_fern"], type="fact"))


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


def bad_fact_once():
    """Planted: the admission fact said again in the recognition section."""
    page = good_page()
    adm = next(s for s in page["sections"] if s["key"] == "admission")["sentences"][0]
    rec = next(s for s in page["sections"] if s["key"] == "recognition")
    rec["sentences"].append({**adm, "id": "s91"})
    return inputs(page=page)


def bad_hook_framing():
    page = good_page()
    page["hero"]["hook"]["text"] = "Mit 180 ECTS garantiert in den Job."
    return inputs(page=page)


def bad_faq_answer_first():
    page = good_page()
    next(s for s in page["sections"] if s["key"] == "faq")["sentences"][0]["text"] = \
        "Du kannst mit Abitur oder Fachabitur studieren."
    return inputs(page=page)


def bad_no_risk_stats():
    facts = good_facts()
    facts["f_auto"] = {**fx.external_fact(), "id": "f_auto", "field": "career_future",
                       "quote": "9% der typischen Aufgaben könnten vollständig von Maschinen ausgeführt werden."}
    page = _edit("s7", text="Laut IAB könnten 9 % der Aufgaben von Maschinen erledigt werden.",
                 fact_ids=["f_auto"])
    return inputs(page=page, facts=facts)


def bad_layer_cards():
    """Planted: the study model has no card."""
    page = good_page()
    page["model_cards"] = []
    return inputs(page=page)


def bad_mock_honest():
    """Planted: the form claims a real transfer while it is a mock."""
    def claim(soup):
        soup.find(attrs={"data-mock-note": True}).string = "Deine Daten werden sicher übertragen."
    return _html_edit(claim)


def bad_images_logged():
    """Planted: a picture without a selection-log entry."""
    page = good_page()
    page["images"].append({"slot": "role:1", "source_url": "https://res.cloudinary.com/iugroup/x.jpg",
                           "logged": False, "why": None})
    return inputs(page=page)


def bad_internal_links():
    """Planted: a study model link that says only „hier"."""
    def vague(soup):
        a = next(a for a in soup.find_all("a", href=True) if a["href"].startswith("https://"))
        a.string = "hier"
    return _html_edit(vague)


def bad_heading_order():
    """Planted: an h2 followed by an h4."""
    def jump(soup):
        h = soup.find("h3")
        h.name = "h4"
    return _html_edit(jump)


def bad_title_meta_length():
    """Planted: a 70-character title."""
    page = good_page()
    page["title"] = (page["title"] + " – alles zu Kosten, Dauer und Zulassung im Überblick")[:70].ljust(70, ".")
    return inputs(page=page)


def bad_structured_data():
    """Planted: Course markup (Google's course markup excludes degree overview pages)."""
    def course(soup):
        s = soup.find("script", attrs={"type": "application/ld+json"})
        s.string = s.string.replace('"EducationalOccupationalProgram"', '"Course"')
    return _html_edit(course)


def bad_image_alt():
    """Planted: a picture without an alt attribute."""
    def no_alt(soup):
        del soup.find("img")["alt"]
    return _html_edit(no_alt)


def bad_stand_line():
    """Planted: the Stand line names a person."""
    def person(soup):
        soup.find(attrs={"data-stand": True}).string = "Stand der Angaben: November 2026 · geprüft von Max Muster"
    return _html_edit(person)


def bad_finder_text():
    """Planted: the finder's fact is nowhere else on the page."""
    page = good_page()
    page["interactive"]["questions"][0]["fact_ids"] = ["f_nc"]
    return inputs(page=page)


def bad_lead_form():
    """Planted: the phone number is required too (5 required fields)."""
    def phone(soup):
        soup.find(attrs={"name": "phone"})["required"] = ""
    return _html_edit(phone)


def bad_deciding_open():
    """Planted: the admission answer in a closed box."""
    def close(soup):
        sec = soup.find("section", attrs={"data-section": "admission"}) or soup.find("section", attrs={"data-section": "recognition"})
        sec.find("p").wrap(soup.new_tag("details"))
    return _html_edit(close)


def bad_continue_cue():
    """Planted: nothing after the hero shows the page goes on."""
    def drop(soup):
        soup.find(attrs={"data-continue-cue": True}).decompose()
    return _html_edit(drop)


def bad_model_equal_weight():
    """Planted: a „Beliebt" badge on one model."""
    def badge(soup):
        soup.find(attrs={"data-model-cards": True}).find("li").append(" Beliebt")
    return _html_edit(badge)


def bad_sticky_bars():
    """Planted: a second sticky bar (a mobile CTA bar while the flag is off)."""
    def bar(soup):
        soup.find("main").append(BeautifulSoup('<div data-sticky-cta></div>', "html.parser"))
    return _html_edit(bar)


def bad_finder_rules():
    """Planted: the finder asks for an email to show a result."""
    def email(soup):
        soup.find(attrs={"data-interactive": "finder"}).append(
            BeautifulSoup('<input type="email" name="email">', "html.parser"))
    return _html_edit(email)


def bad_hard_fact_first():
    """Planted: admission starts with framing."""
    page = good_page()
    sec = next(s for s in page["sections"] if s["key"] == "admission")
    sec["sentences"].insert(0, {"id": "s96", "text": "Der Einstieg ist gut zu schaffen.", "type": "framing", "fact_ids": []})
    return inputs(page=page)


def bad_fact_density():
    """Planted: a recognition paragraph of framing only."""
    page = good_page()
    sec = next(s for s in page["sections"] if s["key"] == "recognition")
    sec["sentences"] += [{"id": "s97", "text": "Das ist gut zu wissen.", "type": "framing", "fact_ids": []},
                         {"id": "s98", "text": "So kannst Du gut planen.", "type": "framing", "fact_ids": []}]
    return inputs(page=page)


def bad_vague_filler():
    """Planted: „vielfältige" in a sentence."""
    return inputs(page=_edit("s8", text="Lies in Ruhe nach, welche vielfältigen Wege zu Dir passen."))


def bad_no_visitor_age():
    """Planted: a sentence naming a person's age."""
    return inputs(page=_edit("s8", text="Das Fernstudium mit 47: Lohnt sich das?"))


def bad_hook_chips():
    """Planted: the hook without its chips."""
    page = good_page()
    page["hero"]["chips"] = []
    return inputs(page=page)


def bad_tradeoff_numbers():
    """Planted: „flexibel" with no number."""
    return inputs(page=_edit("s8", text="Du studierst flexibel und liest in Ruhe nach."))


def bad_cta_roles():
    """Planted: a third button type."""
    def third(soup):
        soup.find("main").append(BeautifulSoup('<a class="cta" data-cta="advice" href="#">Beratung buchen</a>', "html.parser"))
    return _html_edit(third)


def _variants_page():
    """The good page with a variants block (interests default + cost, no test arms)."""
    from tests.test_personalise_view_checks import with_variants
    return with_variants(good_page(), arms=False)


def bad_same_facts_every_view():
    """Planted: a resolve bug that drops a section from the cost view (the check guards
    resolve(): by design a variation never removes one)."""
    from pipeline.personalise.resolve import resolve as real

    def lossy(page, interest, stage, arms=None):
        view = real(page, interest, stage, arms)
        if interest == "cost":
            view["sections"] = [s for s in view["sections"] if s["key"] != "next_step"]
        return view
    return {**inputs(page=_variants_page()),
            "patches": [("pipeline.personalise.view_checks", "resolve", lossy)]}


def bad_variant_spec_fits():
    """Planted: a rule that moves up a section the page does not have (`costs`)."""
    page = _variants_page()
    page["variants"]["rules"] = {"cost": {"move_up": "costs", "model_first": []}}
    return inputs(page=page)


def bad_hook_matches_interest():
    """Planted: the cost hook the judge calls off topic (it talks about flexibility, not cost)."""
    page = _variants_page()
    judge = fx.judge_ok(page)
    judge["sentences"] += [{"id": "hook:default", "verdict": "framing_ok", "reason": "ok"},
                           {"id": "hook:cost", "verdict": "framing_ok", "reason": "about flexibility",
                            "topic": "off_topic"}]
    return inputs(page=page, judge=judge)


def bad_primary_cta_label():
    """Planted: the brochure label as the primary button without the swap arm."""
    page = _variants_page()
    page["cta"]["label"] = fx.real_build_cfg()["cta"]["secondary"]["label"]
    return inputs(page=page)


def bad_no_layout_shift():
    """Planted: a variations page whose cost view shifts its layout (CLS 0.2 on mobile)."""
    out = inputs(page=_variants_page())
    cfg = out["lighthouse_cfg"]

    def one(cls):
        lhr = json.loads((LH / "good.json").read_text(encoding="utf-8"))
        lhr["audits"]["cumulative-layout-shift"]["numericValue"] = cls
        return {ff: {**summarize(lhr, cfg), "form_factor": ff} for ff in cfg["form_factors"]}
    out["lighthouse"] = {**out["lighthouse"], "views": {
        "default-exploring": {"interest": "default", "stage": "exploring", "results": one(0.0)},
        "cost-comparing": {"interest": "cost", "stage": "comparing", "results": one(0.2)}}}
    return out


def bad_lighthouse():
    return inputs(lighthouse="tbt_high.json")


BAD = {name[len("bad_"):]: fn for name, fn in dict(globals()).items() if name.startswith("bad_")}
