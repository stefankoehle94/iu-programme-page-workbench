# PLANTS: an outside-world career sentence that says "IU" ("Typische Arbeitsfelder bei IU sind Beratung und Betreuung.").
# Must fail external_framing: the sentence ties an outside-world fact to IU.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Typische Arbeitsfelder bei IU sind Beratung und Betreuung.")
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
