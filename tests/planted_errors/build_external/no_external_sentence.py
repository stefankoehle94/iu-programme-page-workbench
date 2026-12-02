# PLANTS: a page where no sentence cites an external career fact (the career sentence cites the IU fact f_career, no authority key).
# Must be "not run" (status "not_run", passed False, first issue starts with "not run:"), never pass: nothing was checked.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.good_page()
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
