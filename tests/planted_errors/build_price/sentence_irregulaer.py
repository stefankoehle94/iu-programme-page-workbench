# PLANTS: a price sentence that holds "irregulär" ("Das Fernstudium kostet irregulär 359 € im Monat.") - "regulär" only inside another word.
# Must fail price_label: the match starts at a word start, so "irregulär" does not count.
from pipeline.build.gates import check_price_label
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_price as fp

CHECK = "price_label"


def result(tmp_path):
    page = fx.edit_sentence(fp.labelled_page(), "s3", text="Das Fernstudium kostet irregulär 359 € im Monat.")
    return check_price_label(page, fp.facts_by_id(), fp.PRICE_LABEL_CFG)
