# PLANTS: an FAQ question the keyword map does not have, with a fact-backed answer.
# Must fail to reach the page: the question is dropped and listed in report["faq_dropped"].
from tests.planted_errors.build import fixtures as fx

QUESTION = "Wie ist das Wetter in Testhausen?"


def writer_output():
    out = fx.good_writer_output_faq()
    out["faq"].append({"question": QUESTION,
                       "sentences": [fx._s("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"])]})
    return out
