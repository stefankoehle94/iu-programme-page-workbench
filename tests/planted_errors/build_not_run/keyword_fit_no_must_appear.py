# PLANTS: a keyword map whose keywords are all must_appear=False.
# Must fail (status "not_run", never "pass") keyword_fit.
from pipeline.build.gates import check_keyword_fit
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx

CHECK = "keyword_fit"


def result(tmp_path):
    page = fx.good_page()
    html = render(page, fx.facts_by_id(), fx.make_sources(tmp_path))
    kmap = fx.keyword_map([fx.keyword_entry("Testprogramm", "head", must_appear=False)])
    return check_keyword_fit(page, html, kmap)
