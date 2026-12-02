# PLANTS: a page where 2 of 4 must_appear keywords are found (keyword_fit 50 %), min_fit 75.
# Must fail keyword_minimum (status "fail"), not "not run".
from pipeline.build.gates import check_keyword_fit, check_keyword_minimum
from tests.planted_errors.build import fixtures as fx

CHECK = "keyword_minimum"


def result(tmp_path):
    km = fx.keyword_map([fx.keyword_entry("Abitur", "admission"),
                         fx.keyword_entry("fernstudium", "cost"),
                         fx.keyword_entry("Raumfahrttechnik", "section", section="admission"),
                         fx.keyword_entry("Mondlandung", "section", section="cost")])
    fit = check_keyword_fit(fx.good_page(), fx.render_with_sources(), km)
    assert fit.score == 50                       # the plant itself is what we think it is
    return check_keyword_minimum(fit, 75)
