# PLANTS: a heading template that drops the "?" ("Kann ich {programme} studieren"), filled with the programme name and shown on the page.
# Must fail the headings gate (status "fail", an issue naming section admission), not "not run".
from tests.planted_errors.build import fixtures_headings as hx

CHECK = "headings"


def result(tmp_path):
    template = hx.TEMPLATES["admission"].rstrip("?")
    page = hx.with_heading("admission", template.format(programme=hx.NAME))
    return hx.run_headings(page, hx.map_with_cost_word())
