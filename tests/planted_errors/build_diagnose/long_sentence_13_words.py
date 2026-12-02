# PLANTS: a question section with one sentence of 13 words (the limit is 12). Must fail short_sentences in refinement for that section; the same section with 12 words must pass it.
from tests.planted_errors.build import fixtures_diagnose as fd

CHECK = "short_sentences"


def page(n_words=13):
    return fd.page_with({"time_model": [(fd.words(n_words), []), ("Das ist kurz.", ["f_dur"])]})
