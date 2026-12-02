# PLANTS: a career heading that carries "Gehalt" although no keyword of the map has that word ("Was ist das Gehalt nach Testprogramm?"); starts with a question word and ends with "?".
# Must fail the headings gate (status "fail", an issue naming section career), not "not run".
from tests.planted_errors.build import fixtures_headings as hx

CHECK = "headings"


def result(tmp_path):
    page = hx.with_heading("career", f"Was ist das Gehalt nach {hx.NAME}?")
    return hx.run_headings(page, hx.map_with_cost_word())
