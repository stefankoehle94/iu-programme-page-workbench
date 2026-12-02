# PLANTS: an approved promo price (299 €, no price_kind) for the same model as the regular 359 €; its id sorts first, so "first fact wins" shows it.
# Must show 359 € and never 299 € in fact_box, tables, study_models and eyebrow; the promo is listed in price_unlabelled.
from tests.planted_errors.build import fixtures_price as fp

CHECK = "price_unlabelled"


def doc():
    return fp.doc_with_promo()


def leaks(result):
    import json
    page = result["page"]
    shown = json.dumps([page["fact_box"], [s["table"] for s in page["sections"]],
                        page["study_models"], page.get("eyebrow")], ensure_ascii=False)
    out = ["promo 299 shown as the price"] if "299" in shown else []
    if "359 €" not in shown:
        out.append("regular 359 € missing")
    if [e["fact_id"] for e in result["report"].get("price_unlabelled", [])] != [fp.PROMO_ID]:
        out.append("promo not listed in price_unlabelled")
    return out
