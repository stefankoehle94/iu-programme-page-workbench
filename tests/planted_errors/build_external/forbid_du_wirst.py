# PLANTS: a career sentence with a promise to the reader ("Typisch: Du wirst in der Beratung arbeiten.").
# Must fail external_framing: a promise about the reader is an IU outcome.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Typisch: Du wirst in der Beratung und Betreuung arbeiten.")
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
