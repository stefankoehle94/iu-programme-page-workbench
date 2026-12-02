# PLANTS: a sentence that cites an IU fact AND the external career fact, and says "Absolvent" ("Typisch für jeden Absolvent: Abschluss B.A. und Beratung.").
# Must fail external_framing: one external fact among the cited facts is enough to check the sentence.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Typisch für jeden Absolvent: Abschluss B.A. und Beratung.", ("f_deg", fx.EXT_FACT_ID))
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
