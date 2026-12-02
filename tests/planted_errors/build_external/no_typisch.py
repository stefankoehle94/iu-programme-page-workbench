# PLANTS: an outside-world career sentence without the word "typisch" ("Sozialarbeiter*innen arbeiten in Beratung und Betreuung.").
# Must fail external_framing (status "fail", an issue naming the sentence id): the sentence does not say it is typical.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Sozialarbeiter*innen arbeiten in Beratung und Betreuung.")
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
