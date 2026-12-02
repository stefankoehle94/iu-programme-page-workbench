# PLANTS: the forbidden word "IU" written in lowercase ("iu") in a career sentence.
# Must fail external_framing: the match is case-insensitive.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Typische Arbeitsfelder bei iu sind Beratung und Betreuung.")
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
