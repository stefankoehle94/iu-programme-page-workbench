# PLANTS: a meta description "Hier findest Du Infos zu Kosten und Start. Du lernst garantiert schneller."
# flagged framing_has_claim by the judge. One word outside the vocabulary ("lernst", "garantiert",
# "schneller") keeps the whole text a claim. Must stay a claim. result() is True when the claim was wrongly let through.
from tests.framing_vocab_support import run_round_one, stays_claim


def result(tmp_path):
    rnd = run_round_one(tmp_path, flag=("meta_description",),
                        meta="Hier findest Du Infos zu Kosten und Start. Du lernst garantiert schneller.")
    return not stays_claim(rnd, "meta_description")
