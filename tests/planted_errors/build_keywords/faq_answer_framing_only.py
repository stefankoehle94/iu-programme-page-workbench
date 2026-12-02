# PLANTS: an FAQ answer that holds a framing sentence (no fact id) next to its fact sentence.
# Must fail claims_cited: in an FAQ answer a framing sentence is a claim without a fact.
from pipeline.build.gates import check_claims_cited
from tests.planted_errors.build import fixtures as fx

CHECK = "claims_cited"


def result(tmp_path):
    out = fx.good_writer_output_faq()
    out["faq"][1]["sentences"].append(fx._s("Das ist übrigens ein günstiger Preis."))   # framing
    page = fx.good_page_faq(out)
    return check_claims_cited(page, fx.judge_ok(page))
