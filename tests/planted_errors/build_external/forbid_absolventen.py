# PLANTS: a career sentence with the plural "Absolventen" ("Typische Arbeitsfelder für Absolventen sind Beratung und Betreuung.").
# Must fail external_framing. NOTE: the spec says "matches whole words"; this plant assumes a forbid word matches at its start, so "Absolvent" in the config catches "Absolventen". See the report: if the code matches whole words only, the real config needs the plural forms too.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Typische Arbeitsfelder für Absolventen sind Beratung und Betreuung.")
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
