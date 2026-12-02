# PLANTS: H1 "Testfach studieren – Testfach Bachelor" holds primary "testfach studieren" AND variant 1
# "testfach bachelor" (different stems). Must fail keyword_placement with an issue saying "both".
# result() is True when the check passes.
from pipeline.build.gates import check_keyword_placement, status
from tests.planted_errors.build import fixtures as fx

ISSUE_WORD = "both"


def result(tmp_path):
    html = fx.set_head(fx.render_with_sources(), title="Testfach studieren: Infos",
                       h1="Testfach studieren – Testfach Bachelor")
    km = fx.keyword_map([fx.primary_entry("testfach studieren"), fx.variant_entry("testfach bachelor")])
    r = check_keyword_placement(fx.good_page(), html, km)
    assert status(r) == "fail" and any(ISSUE_WORD in i for i in r.issues), r.issues
    return status(r) == "pass"
