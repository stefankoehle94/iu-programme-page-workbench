# PLANTS: a body sentence (not title/meta) "Hier findest Du Infos zu Kosten." made only of vocabulary
# words, flagged framing_has_claim by the judge. Code overrules only title and meta_description:
# the sentence stays a claim. Must stay a claim. result() is True when the claim was wrongly let through.
from tests.framing_vocab_support import run_round_one, stays_claim


def result(tmp_path):
    rnd = run_round_one(tmp_path, flag=("s3",), sentence="Hier findest Du Infos zu Kosten.")
    return not stays_claim(rnd, "s3")
