# PLANTS: a study_models tile with a price but no price_label (null).
# Must fail price_label: the tile shows a price value without the regular label.
from pipeline.build.gates import check_price_label
from tests.planted_errors.build import fixtures_price as fp

CHECK = "price_label"


def result(tmp_path):
    page = fp.labelled_page()
    page["study_models"][1]["price_label"] = None
    return check_price_label(page, fp.facts_by_id(), fp.PRICE_LABEL_CFG)
