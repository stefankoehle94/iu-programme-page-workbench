# PLANTS: a page with no question section at all (only hero and next_step), so there is no heading to check.
# Must be "not run" (status "not_run", passed False, first issue starting "not run"), never "pass".
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_headings as hx

CHECK = "headings"


def result(tmp_path):
    page = fx.good_page()
    page["sections"] = [s for s in page["sections"] if s["key"] in ("hero", "next_step")]
    return hx.run_headings(page, hx.map_with_cost_word())
