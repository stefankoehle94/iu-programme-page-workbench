# PLANTS: a cost-table row built from a price fact whose evidence is missing (no price_kind), labelled "Regulärer Preis pro Monat".
# Must fail price_label: the value cannot be told apart from a promo amount.
from pipeline.build.gates import check_price_label
from tests.planted_errors.build import fixtures_price as fp
from tests.planted_errors.build import fixtures as fx

CHECK = "price_label"


def result(tmp_path):
    page = fp.labelled_page()
    facts = fp.facts_by_id()
    facts["f_price_dual"].pop("evidence")            # a fact the code should never have shown
    return check_price_label(page, facts, fp.PRICE_LABEL_CFG)
