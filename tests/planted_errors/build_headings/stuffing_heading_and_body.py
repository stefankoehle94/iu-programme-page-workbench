# PLANTS: keyword "Studienstart" twice in the admission heading and twice in its body sentences (4 > max 3); the body alone would be fine.
# Must fail no_keyword_stuffing (status "fail", an issue naming the keyword and section admission), because headings count.
from pipeline.build.gates import check_no_keyword_stuffing
from tests.planted_errors.build import fixtures as fx

CHECK = "no_keyword_stuffing"
KEYWORD = "Studienstart"


def result(tmp_path):
    page = fx.page_with_repeated_keyword(KEYWORD, times=2, section="admission")
    page["sections"][next(i for i, s in enumerate(page["sections"]) if s["key"] == "admission")][
        "heading"] = f"Wann ist der {KEYWORD}, und was heißt {KEYWORD}?"
    km = fx.keyword_map([fx.keyword_entry(KEYWORD, "section", section="admission")])
    return check_no_keyword_stuffing(page, fx.render_faq(page), km, limit=3)
