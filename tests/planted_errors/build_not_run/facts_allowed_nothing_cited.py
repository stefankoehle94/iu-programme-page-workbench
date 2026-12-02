# PLANTS: a page that cites no fact (no sentence ids, no h1 id, no fact box, no table).
# Must fail (status "not_run", never "pass") facts_allowed.
from pipeline.build.gates import check_facts_allowed
from tests.planted_errors.build import fixtures as fx

CHECK = "facts_allowed"


def result(tmp_path):
    return check_facts_allowed(fx.page_without_sentences(), fx.facts_by_id(), fx.ALLOWED,
                               fx.make_sources(tmp_path), fx.SOURCES_CFG)
