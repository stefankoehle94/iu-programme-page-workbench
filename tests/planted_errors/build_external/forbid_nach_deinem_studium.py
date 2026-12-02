# PLANTS: a career sentence that says "nach Deinem Studium", written "Nach Deinem Studium" (capital letter).
# Must fail external_framing: phrase match, case-insensitive.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Nach Deinem Studium sind typische Arbeitsfelder Beratung und Betreuung.")
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
