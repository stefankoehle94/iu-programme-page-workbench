# PLANTS: a writer that returns a keyword-poor page every round (title without the primary keyword and without "Zugang"): 4 of 6 keywords, 66.7 %.
# Must not release: the build ends as an exception whose reason starts "keywords below minimum".
from tests.planted_errors.build import fixtures as fx

CHECK = "keyword_minimum"


def writer_output():
    return fx.keyword_poor_writer_output()
