# PLANTS: a cost-table price row that still has the old label "Preis pro Monat" (no "Regulärer Preis pro Monat").
# Must fail price_label: a code-built price value is shown without the configured regular label.
from pipeline.build.gates import check_price_label
from tests.planted_errors.build import fixtures_price as fp

CHECK = "price_label"


def result(tmp_path):
    page = fp.labelled_page()
    cost = next(s for s in page["sections"] if s["key"] == "cost")
    cost["table"][0]["label"] = fp.OLD_TABLE_LABEL
    return check_price_label(page, fp.facts_by_id(), fp.PRICE_LABEL_CFG)
