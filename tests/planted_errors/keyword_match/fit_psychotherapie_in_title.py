# PLANTS: title "Psychotherapie studieren: Infos", keyword map wants "psychologie studieren" at the title.
# Must fail keyword_fit (the stems differ). result() is True when the check passes.
from pipeline.build.gates import check_keyword_fit, status
from tests.planted_errors.build import fixtures as fx


def result(tmp_path):
    html = fx.set_head(fx.render_with_sources(), title="Psychotherapie studieren: Infos")
    km = fx.keyword_map([fx.keyword_entry("psychologie studieren", "title", section="head")])
    return status(check_keyword_fit(fx.good_page(), html, km)) == "pass"
