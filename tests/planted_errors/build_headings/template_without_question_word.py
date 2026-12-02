# PLANTS: a heading template that starts with a noun, not a question word ("Kosten hat das Studium {programme}?"), filled and shown on the page; the map backs "Kosten".
# Must fail the headings gate (status "fail", an issue naming section cost), not "not run".
from tests.planted_errors.build import fixtures_headings as hx

CHECK = "headings"


def result(tmp_path):
    page = hx.with_heading("cost", "Kosten hat das Studium {programme}?".format(programme=hx.NAME))
    return hx.run_headings(page, hx.map_with_cost_word())
