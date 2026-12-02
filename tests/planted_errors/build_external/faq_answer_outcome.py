# PLANTS: an FAQ answer that cites the outside-world career fact and promises an outcome ("Nach dem Studium arbeitest Du in Beratung und Betreuung.").
# Must fail external_framing: FAQ answers are checked like every fact sentence.
from pipeline.build.gates import check_external_framing
from tests.planted_errors.build import fixtures as fx

CHECK = "external_framing"


def result(tmp_path):
    page = fx.page_with_faq_answer("Nach dem Studium arbeitest Du in Beratung und Betreuung.")
    return check_external_framing(page, fx.facts_with_external(), fx.external_cfg())
