# PLANTS: the promo amount (299 €, a fact without price_kind "regular") shown in the fact box as the price, WITH the regular label on it.
# Must fail price_label: a price value must come from a fact with price_kind "regular", a label alone is not enough.
from pipeline.build.gates import check_price_label
from tests.planted_errors.build import fixtures_price as fp

CHECK = "price_label"


def result(tmp_path):
    return check_price_label(fp.page_with_promo_in_box(), fp.facts_with_promo(), fp.PRICE_LABEL_CFG)
