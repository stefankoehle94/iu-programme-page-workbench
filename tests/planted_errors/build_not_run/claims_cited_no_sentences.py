# PLANTS: a page with no sentences at all. Nothing can be checked for a citation.
# Must fail (status "not_run", never "pass") claims_cited.
from pipeline.build.gates import check_claims_cited
from tests.planted_errors.build import fixtures as fx

CHECK = "claims_cited"


def result(tmp_path):
    return check_claims_cited(fx.page_without_sentences(), fx.judge_ok(fx.good_page()))
