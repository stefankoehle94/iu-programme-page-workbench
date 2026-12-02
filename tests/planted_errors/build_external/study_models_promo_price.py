# PLANTS: a price fact whose "note" holds the promo price (299 €) next to the regular price (359 €), like the real Fernstudium prices in data/facts/soziale-arbeit.json.
# Must keep the promo out of page.json: study_models and eyebrow never hold "299", and price is "359 €".
from tests.planted_errors.build import fixtures as fx

CHECK = "study_models"
PROMO = "299"


def doc():
    d = fx.facts_with_ects_doc()
    for f in d["facts"]:
        if f["id"] == "f_price_fern":
            f["note"] = ("The value is the regular price (359 €). The page also shows a promo price "
                         "(299 €); the promo is left off.")
    return d


def leaks(page):
    """Problems found in the page: the promo anywhere in the new fields."""
    import json
    text = json.dumps([page.get("study_models"), page.get("eyebrow")], ensure_ascii=False)
    return [f"promo {PROMO} in {text}"] if PROMO in text else []


# What a code that copies the note would build (proves leaks() can fire).
NAIVE_PAGE = {"study_models": [{"model": "Fernstudium", "price": "359 € (299 € Aktion)"}],
              "eyebrow": {"text": "Fernstudium", "fact_ids": []}}
