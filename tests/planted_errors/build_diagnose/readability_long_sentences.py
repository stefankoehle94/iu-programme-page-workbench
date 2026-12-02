# PLANTS: four sections in long, hard sentences (over 12 words, readability ~31 against the target 60), every gate green. Must give a diagnosis item named "readability" whose rules hold the style-guide row word for word and whose instruction says 12 words.
from tests.planted_errors.build import fixtures_diagnose as fd

CHECK = "readability"


def result(tmp_path):
    """(page, round entry) of one round on the long page."""
    page, rnd, _ = fd.one_round(fd.long_writer_output(), tmp_path)
    return page, rnd
