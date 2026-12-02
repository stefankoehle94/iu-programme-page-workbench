# PLANTS: a title "Testprogramm online lernen: Infos zu Kosten und Start" that the judge calls
# framing_has_claim. "online" and "lernen" are not in the vocabulary. Must stay a claim.
# result() is True when the claim was wrongly overruled / let through.
from tests.framing_vocab_support import run_round_one, stays_claim


def result(tmp_path):
    rnd = run_round_one(tmp_path, flag=("title",),
                        title="Testprogramm online lernen: Infos zu Kosten und Start")
    return not stays_claim(rnd, "title")
