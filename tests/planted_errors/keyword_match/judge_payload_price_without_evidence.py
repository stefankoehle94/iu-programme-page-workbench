# PLANTS: a sentence citing a price fact with no evidence at all. The payload must not claim "regular".
# Must not say regular. result() is True when the payload wrongly says regular.
from pipeline.build.loop import _judge_payload
from tests.planted_errors.build import fixtures as fx


def result(tmp_path):
    facts = fx.facts_by_id()
    facts["f_price_fern"].pop("evidence")
    entry = next(i for i in _judge_payload(fx.good_page(), facts, {}, None)["sentences"]
                 if i["id"].startswith("s") and i.get("cited_facts")
                 and i["cited_facts"][0]["id"] == "f_price_fern")
    return any(f.get("price_kind") == "regular" for f in entry.get("facts") or [])
