# PLANTS: title "Testprogramm M.Sc. studieren: Infos zu Kosten und Start" while the degree fact says B.A.
# The degree short form is not backed: the judge's claim stands. Must stay a claim. result() is True when the claim was
# wrongly let through.
from tests.framing_vocab_support import run_round_one, stays_claim


def result(tmp_path):
    rnd = run_round_one(tmp_path, flag=("title",),
                        title="Testprogramm M.Sc. studieren: Infos zu Kosten und Start")
    return not stays_claim(rnd, "title")
