# PLANTS: a page whose own sentences are long runs of very hard words (the fact box is fine).
# Must still score low: prose_score below the target (60), so the reviser is sent to fix it.
from tests.planted_errors.build import fixtures_price as fp

CHECK = "readability"


def page():
    return fp.hard_sentences_page()
