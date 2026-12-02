# PLANTS: a page whose fact box is long, hard IU source wording but whose sentences are short and easy.
# Must score readability on the sentences only: prose_score clearly above page_score, and score()["parts"]["readability"] equal to the prose score.
from tests.planted_errors.build import fixtures_price as fp

CHECK = "readability"


def page():
    return fp.hard_box_page(fp.easy_page())
