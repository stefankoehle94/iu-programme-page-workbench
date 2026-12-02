# PLANTS: an FAQ answer sentence (s9, the price answer) that the judge calls unsupported.
# Must fail no_unsupported, naming s9. An FAQ answer is a normal page sentence.
from pipeline.build.gates import check_no_unsupported
from tests.planted_errors.build import fixtures as fx

CHECK = "no_unsupported"
SENTENCE_ID = "s9"


def result(tmp_path):
    page = fx.good_page_faq()
    return check_no_unsupported(fx.judge_ok(page, {SENTENCE_ID: "unsupported"}))
