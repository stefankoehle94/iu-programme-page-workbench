# PLANTS: a sentence citing a price fact whose evidence says price_kind "promo" (a discount).
# The judge payload must show "promo" (never "regular") so the judge can reject "regulär".
# Must not say regular. result() is True when the payload wrongly says regular.
from pipeline.build.loop import _judge_payload
from tests.planted_errors.build import fixtures as fx


def result(tmp_path):
    facts = fx.facts_by_id()
    facts["f_price_fern"]["evidence"] = {"price_kind": "promo", "markup": "<b>299 €</b>"}
    page = fx.good_page()
    entry = next(i for i in _judge_payload(page, facts, {}, None)["sentences"]
                 if i.get("cited_facts") and i["cited_facts"][0]["id"] == "f_price_fern"
                 and i["id"].startswith("s"))
    return any(f.get("price_kind") == "regular" for f in entry.get("facts") or [])
