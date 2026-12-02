# PLANTS: a fact sentence that cites a price fact but never says "regulär" ("Das Fernstudium kostet 359 € im Monat.").
# Must fail price_label: a price sentence names the price as the regular price.
from pipeline.build.gates import check_price_label
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_price as fp

CHECK = "price_label"


def result(tmp_path):
    page = fx.edit_sentence(fp.labelled_page(), "s4", text=fp.PLAIN_SENTENCE)
    return check_price_label(page, fp.facts_by_id(), fp.PRICE_LABEL_CFG)
