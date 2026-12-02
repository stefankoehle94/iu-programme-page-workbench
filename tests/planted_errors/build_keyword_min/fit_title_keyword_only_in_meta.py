# PLANTS: a keyword with target "title" that appears only in the meta description ("wichtigen Infos"), not in <title>.
# Must fail keyword_fit (status "fail", an issue naming the keyword): today it passes because title, H1 and meta count as one text.
from pipeline.build.gates import check_keyword_fit
from tests.planted_errors.build import fixtures as fx

CHECK = "keyword_fit"


def result(tmp_path):
    km = fx.keyword_map([fx.keyword_entry("wichtigen Infos", "title", section="head")])
    return check_keyword_fit(fx.good_page(), fx.render_with_sources(), km)
