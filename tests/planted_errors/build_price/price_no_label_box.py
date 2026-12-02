# PLANTS: a fact-box price entry that still has the old field label ("Preis je Studien- und Zeitmodell") instead of the regular label.
# Must fail price_label: a code-built price value is shown without the configured regular label.
from pipeline.build.gates import check_price_label
from tests.planted_errors.build import fixtures_price as fp

CHECK = "price_label"


def result(tmp_path):
    page = fp.labelled_page()
    for e in page["fact_box"]:
        if e["field"] == "price":
            e["label"] = fp.OLD_BOX_LABEL
    return check_price_label(page, fp.facts_by_id(), fp.PRICE_LABEL_CFG)
