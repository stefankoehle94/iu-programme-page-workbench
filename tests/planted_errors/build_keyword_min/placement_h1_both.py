# PLANTS: a page whose H1 holds the primary keyword AND variant 1 ("Testprogramm studieren" + "Testprogramm Bachelor").
# Must fail keyword_placement (status "fail", an issue saying the H1 holds both), not "not run".
from pipeline.build.gates import check_keyword_placement
from tests.planted_errors.build import fixtures as fx

CHECK = "keyword_placement"


def result(tmp_path):
    html = fx.set_head(fx.render_with_sources(), h1="Testprogramm studieren: Bachelor")
    return check_keyword_placement(fx.good_page(), html, fx.keyword_map_primary())
