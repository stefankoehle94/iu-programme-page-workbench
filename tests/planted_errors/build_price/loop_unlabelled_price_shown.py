# PLANTS: a fact doc whose price facts have no evidence (no price_kind), like the data before IU 2's price gate.
# Must leave the price off fact_box, tables and study_models, and list both facts in report["price_unlabelled"].
from tests.planted_errors.build import fixtures_price as fp

CHECK = "price_unlabelled"
SHOWN = ("359 €", "699 €")


def doc():
    return fp.doc_without_price_evidence()


def leaks(result):
    """Problems a wrong builder leaves: a price on the page, or no log entry."""
    import json
    page, out = result["page"], []
    shown = json.dumps([page["fact_box"], [s["table"] for s in page["sections"]],
                        page["study_models"]], ensure_ascii=False)
    out += [f"{v} shown without the regular label" for v in SHOWN if v in shown]
    logged = {e["fact_id"] for e in result["report"].get("price_unlabelled", [])}
    out += [f"{i} not listed in price_unlabelled" for i in ("f_price_fern", "f_price_dual") if i not in logged]
    return out
