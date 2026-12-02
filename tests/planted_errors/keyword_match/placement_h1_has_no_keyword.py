# PLANTS: H1 "Testfach" (no "studieren"/"studium"); primary "testfach studieren", variant "testfach studium".
# Must fail keyword_placement (H1 holds neither). result() is True when the check passes.
from pipeline.build.gates import check_keyword_placement, status
from tests.planted_errors.build import fixtures as fx


def result(tmp_path):
    html = fx.set_head(fx.render_with_sources(), title="Testfach studieren: Infos", h1="Testfach")
    km = fx.keyword_map([fx.primary_entry("testfach studieren"), fx.variant_entry("testfach studium")])
    return status(check_keyword_placement(fx.good_page(), html, km)) == "pass"
