# PLANTS: a keyword map that wants "Raumfahrttechnik" in the admission section; the page never says it.
# Must fail keyword_fit (status "fail", an issue naming the keyword), not merely score lower.
from pipeline.build.gates import check_keyword_fit
from tests.planted_errors.build import fixtures as fx

CHECK = "keyword_fit"
KEYWORD = "Raumfahrttechnik"


def result(tmp_path):
    page = fx.good_page_faq()
    html = fx.render_faq(page)
    km = fx.keyword_map_faq()
    km["keywords"].append(fx.keyword_entry(KEYWORD, "section", section="admission"))
    return check_keyword_fit(page, html, km)
