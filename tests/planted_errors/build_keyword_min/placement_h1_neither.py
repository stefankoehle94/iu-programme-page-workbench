# PLANTS: a page whose H1 holds neither the primary keyword nor variant 1 (title is fine).
# Must fail keyword_placement (status "fail", an issue about the H1), not "not run".
from pipeline.build.gates import check_keyword_placement
from tests.planted_errors.build import fixtures as fx

CHECK = "keyword_placement"


def result(tmp_path):
    html = fx.set_head(fx.render_with_sources(), h1="Dein Überblick")
    return check_keyword_placement(fx.good_page(), html, fx.keyword_map_primary())
