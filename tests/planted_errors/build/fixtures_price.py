"""Helpers for the "Regular price, labelled" and "Readability on our own prose" tests
(tests/test_build_price_readability.py). Built on tests/planted_errors/build/fixtures.py; that
file is not changed. Every helper returns fresh copies.
"""
import copy
import re

from tests.planted_errors.build import fixtures as fx

REGULAR_LABEL = "Regulärer Preis pro Monat"
PRICE_LABEL_CFG = {"fields": ["price"], "regular": REGULAR_LABEL}      # config/build.yaml price_label
OLD_BOX_LABEL = "Preis je Studien- und Zeitmodell"   # the pre-2026-12-02 label: not the regular one
OLD_TABLE_LABEL = "Preis pro Monat"                                    # what fx.good_page() has today

REGULAR_SENTENCE = "Regulär kostet das Fernstudium 359 € im Monat."
PLAIN_SENTENCE = "Das Fernstudium kostet 359 € im Monat."              # fx.good_writer_output()'s

PROMO_ID = "f_price_a_promo"        # sorts BEFORE f_price_fern: a naive "first fact wins" picks it


def regular_evidence(amount: str) -> dict:
    return {"price_kind": "regular", "markup": f"<s>{amount}</s>"}


def regular_fact_doc() -> dict:
    """fx.fact_doc() whose two price facts carry the regular-price evidence."""
    doc = fx.fact_doc()
    for f in doc["facts"]:
        if f["field"] == "price":
            f["evidence"] = regular_evidence(f["value"])
    return doc


def promo_fact() -> dict:
    """A promo amount for the same model as f_price_fern: approved, no price_kind."""
    f = fx._fact(PROMO_ID, "price", "299 €", "Aktuell nur 299 € im Monat.", "approved", "Fernstudium")
    f["evidence"] = {"markup": "299 €"}          # no price_kind
    return f


def doc_with_promo() -> dict:
    doc = regular_fact_doc()
    doc["facts"].append(promo_fact())
    return doc


def doc_without_price_evidence() -> dict:
    """fx.fact_doc() with the price evidence taken off (fx._fact adds it since 2026-12-02)."""
    doc = fx.fact_doc()
    for f in doc["facts"]:
        f.pop("evidence", None)
    return doc


def facts_by_id(doc=None) -> dict:
    return fx.facts_by_id(doc or regular_fact_doc())


def price_build_cfg() -> dict:
    """fx.build_cfg() with price_label configured and required, whether or not
    config/build.yaml has it yet (like fx.faq_build_cfg)."""
    cfg = fx.build_cfg()
    cfg["price_label"] = copy.deepcopy(PRICE_LABEL_CFG)
    if "price_label" not in cfg["required_checks"]:
        cfg["required_checks"] = list(cfg["required_checks"]) + ["price_label"]
    return cfg


def regular_writer_output() -> dict:
    out = fx.good_writer_output()
    for sec in out["sections"]:
        for s in sec["sentences"]:
            if s["text"] == PLAIN_SENTENCE:
                s["text"] = REGULAR_SENTENCE
    return out


def _entry(fid, model, value, label=REGULAR_LABEL) -> dict:
    return {"field": "price", "label": label, "model": model, "value": value, "fact_id": fid}


def labelled_page() -> dict:
    """fx.good_page() with the regular label on every price (box, table) and "Regulär" in the
    price sentence. Known good for check_price_label."""
    page = copy.deepcopy(fx.good_page())
    fx.sentence(page, "s4")["text"] = REGULAR_SENTENCE
    cost = next(s for s in page["sections"] if s["key"] == "cost")
    for row in cost["table"]:
        row["label"] = REGULAR_LABEL
    page["fact_box"] = [fx._box("f_deg", "degree", None, "B.A."),
                        _entry("f_price_dual", "Duales Studium", "699 €"),
                        _entry("f_price_fern", "Fernstudium", "359 €")]
    page["study_models"] = [
        {"model": "Duales Studium", "family": "Duales Studium", "duration": None, "price": "699 €",
         "price_label": REGULAR_LABEL, "ects": None, "fact_ids": {"price": "f_price_dual"}, "gaps": []},
        {"model": "Fernstudium", "family": "Fernstudium", "duration": None, "price": "359 €",
         "price_label": REGULAR_LABEL, "ects": None, "fact_ids": {"price": "f_price_fern"}, "gaps": []}]
    return page


def page_with_promo_in_box() -> dict:
    """labelled_page() whose Fernstudium price entry comes from the promo fact (299 €)."""
    page = labelled_page()
    for e in page["fact_box"]:
        if e["fact_id"] == "f_price_fern":
            e.update(fact_id=PROMO_ID, value="299 €")
    return page


def facts_with_promo() -> dict:
    return facts_by_id(doc_with_promo())


# ---------- readability on our own prose ----------

HARD_WORDS = ("Hochschulzugangsberechtigungsvoraussetzungen Studienfinanzierungsmöglichkeiten "
              "Berufsqualifizierungsnachweisverfahren Regelstudienzeitüberschreitungsgebühren "
              "Prüfungsleistungsanerkennungsbescheinigungen Auslandssemesterkooperationsvereinbarungen")
HARD_SENTENCE = HARD_WORDS + "."


def hard_box_page(page=None) -> dict:
    """A page with easy sentences and a long, hard fact box (IU source wording the reviser
    can't rewrite). Duration, ECTS and degree values are very hard."""
    page = copy.deepcopy(page or fx.good_page_with_fact_box())
    page["fact_box"] = [fx._box("f_deg", "degree", None, HARD_WORDS),
                        fx._box("f_dur", "duration", "Fernstudium", HARD_WORDS),
                        fx._box("f_ects_fern", "ects", "Fernstudium", HARD_WORDS),
                        _entry("f_price_fern", "Fernstudium", "359 €", OLD_BOX_LABEL)]
    return page


def easy_page() -> dict:
    """fx.good_page() with short, simple sentences only (no table, no box)."""
    page = copy.deepcopy(fx.good_page())
    easy = ["Du lernst gern.", "Du startest mit dem Abitur.", "Das Studium ist fair.",
            "Du hast viel Zeit.", "Der Abschluss ist gut.", "Du findest Arbeit.", "Du kannst jetzt starten."]
    n = 0
    for sec in page["sections"]:
        sec["table"] = []
        for s in sec["sentences"]:
            s["text"], s["type"], s["fact_ids"] = easy[n % len(easy)], "framing", []
            n += 1
    return page


def hard_sentences_page() -> dict:
    """easy_page() where every sentence is a long run of very hard words."""
    page = easy_page()
    for sec in page["sections"]:
        for s in sec["sentences"]:
            s["text"] = HARD_SENTENCE
    return page


def render_page(page, cfg=None) -> str:
    from pipeline.build.render import render
    urls = {sid: m["url"] for sid, m in fx.SOURCE_META.items()}
    return render(page, fx.facts_by_id(), urls, fx.source_info(), cfg or fx.build_cfg())


def count_words(text: str) -> int:
    return len(re.findall(r"[A-Za-zÄÖÜäöüß]+", text))
