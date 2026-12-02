# PLANTS: a page whose <title> does not hold the primary keyword "Testprogramm studieren" (the H1 does).
# Must fail keyword_placement (status "fail", an issue naming the primary keyword), not "not run".
from pipeline.build.gates import check_keyword_placement
from tests.planted_errors.build import fixtures as fx

CHECK = "keyword_placement"


def result(tmp_path):
    html = fx.set_head(fx.render_with_sources(), title="Alle Infos zum Studium: Zugang, Kosten, Dauer")
    return check_keyword_placement(fx.good_page(), html, fx.keyword_map_primary())
