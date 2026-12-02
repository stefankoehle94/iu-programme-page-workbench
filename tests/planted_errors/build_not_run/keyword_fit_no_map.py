# PLANTS: no keyword map at all (None).
# Must fail (status "not_run", never "pass") keyword_fit.
from pipeline.build.gates import check_keyword_fit
from pipeline.build.render import render
from tests.planted_errors.build import fixtures as fx

CHECK = "keyword_fit"


def result(tmp_path):
    page = fx.good_page()
    html = render(page, fx.facts_by_id(), fx.make_sources(tmp_path))
    return check_keyword_fit(page, html, None)
