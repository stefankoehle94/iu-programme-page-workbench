# PLANTS: a page with no sentences and no numbers anywhere. Nothing can be checked.
# Must fail (status "not_run", never "pass") numbers_in_facts.
from pipeline.build.gates import check_numbers
from tests.planted_errors.build import fixtures as fx

CHECK = "numbers_in_facts"


def result(tmp_path):
    return check_numbers(fx.page_without_sentences(), fx.facts_by_id())
