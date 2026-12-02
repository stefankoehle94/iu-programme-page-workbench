# PLANTS: an outside-world career sentence that speaks about graduates ("Typisch für jeden Absolvent sind Beratung und Betreuung.", exact word from the forbid list).
# Must fail external_framing: the sentence frames the outside-world fact as an IU outcome.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Typisch für jeden Absolvent sind Beratung und Betreuung.")
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
