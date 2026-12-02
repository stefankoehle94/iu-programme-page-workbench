# PLANTS: the config has no framing_vocab list at all, the title is vocabulary-only but there is
# nothing to check it against. A missing list never overrules (no vacuous pass): the claim stands. Must stay a claim.
# result() is True when the claim was wrongly let through.
from tests.framing_vocab_support import run_round_one, stays_claim


def result(tmp_path):
    rnd = run_round_one(tmp_path, flag=("title",), vocab=None)
    return not stays_claim(rnd, "title")
