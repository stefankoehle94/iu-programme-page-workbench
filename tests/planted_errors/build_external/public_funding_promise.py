# PLANTS: a sentence citing an external public_funding fact (general BAföG statement) that promises it to the reader ("Du wirst BAföG erhalten.").
# Must fail external_framing: public_funding is a listed field, so the sentence needs "typisch" and may not promise anything to IU students.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_career_sentence("Du wirst BAföG erhalten.")
    return check_external_framing(page, fx.facts_with_external(field="public_funding"), fx.external_cfg())
