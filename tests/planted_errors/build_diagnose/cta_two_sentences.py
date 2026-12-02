# PLANTS: a next_step section with two sentences, and one whose only sentence is a fact sentence. Must fail cta_clarity in refinement for next_step; one framing sentence passes it.
from tests.planted_errors.build import fixtures_diagnose as fd

CHECK = "cta_clarity"


def page_two_sentences():
    return fd.page_with({"next_step": [("Lies in Ruhe nach.", []), ("Fordere die Broschüre an.", [])]})


def page_fact_sentence():
    return fd.page_with({"next_step": [("Du kannst mit Abitur oder Fachabitur starten.", ["f_abitur"])]})
