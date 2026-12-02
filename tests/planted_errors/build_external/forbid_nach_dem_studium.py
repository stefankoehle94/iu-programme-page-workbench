# PLANTS: a career sentence that says "nach dem Studium" ("Typische Arbeitsfelder nach dem Studium sind Beratung und Betreuung.").
# Must fail external_framing: outcome framing.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Typische Arbeitsfelder nach dem Studium sind Beratung und Betreuung.")
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
