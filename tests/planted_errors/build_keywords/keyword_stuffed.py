# PLANTS: the keyword "Studienstart" four times in the admission section.
# Must fail no_keyword_stuffing (same phrase more than 3 times in one section).
from pipeline.build.gates import check_no_keyword_stuffing
from tests.planted_errors.build import fixtures as fx

CHECK = "no_keyword_stuffing"


def result(tmp_path):
    page = fx.page_with_repeated_keyword("Studienstart", 4, "admission")
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry("Studienstart", "section", section="admission"))
    return check_no_keyword_stuffing(page, fx.render_faq(page), km)
