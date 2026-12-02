# PLANTS: "Testprogramm (B.A.) studieren" four times in the admission section; the keyword is
# "Testprogramm studieren". Must fail no_keyword_stuffing (max 3): the degree in brackets is no escape.
# result() is True when the check passes.
from pipeline.build.gates import check_no_keyword_stuffing, status
from tests.planted_errors.build import fixtures as fx


def result(tmp_path):
    page = fx.page_with_repeated_keyword("Testprogramm (B.A.) studieren", 4, "admission")
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry("Testprogramm studieren", "section", section="admission"))
    return status(check_no_keyword_stuffing(page, fx.render_faq(page), km, limit=3)) == "pass"
