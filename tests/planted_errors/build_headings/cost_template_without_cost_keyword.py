# PLANTS: the cost template ("Welche Kosten hat das Studium Testprogramm?") shown on a page whose map has no cost keyword with "Kosten".
# Must fail the headings gate (status "fail", an issue naming section cost), not "not run".
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_headings as hx

CHECK = "headings"


def result(tmp_path):
    return hx.run_headings(hx.good_headings_page(), fx.keyword_map_primary())   # map without the cost word
