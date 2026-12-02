# PLANTS: a page with a hard fact box and a CTA but no sentence at all (nothing the writer wrote).
# Must make readability "not_run" (never full marks, never the fact box's score): it is listed in score()["not_run"].
from tests.planted_errors.build import fixtures as fx
from tests.planted_errors.build import fixtures_price as fp

CHECK = "readability"


def page():
    p = fp.hard_box_page(fx.page_without_sentences())
    return p
