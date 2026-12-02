# PLANTS: a career sentence with "danach" ("Danach sind typische Arbeitsfelder Beratung und Betreuung.").
# Must fail external_framing: "danach" makes the field an outcome.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Danach sind typische Arbeitsfelder Beratung und Betreuung.")
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
