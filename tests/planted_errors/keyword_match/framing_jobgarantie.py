# PLANTS: a title "Testprogramm studieren: Jetzt 100 % Jobgarantie" that the judge calls framing_has_claim.
# Must stay a claim (code may not overrule: "jetzt", "jobgarantie", "100" are not in the vocabulary);
# claims_cited fails. result() is True when the claim was wrongly overruled / let through.
from tests.framing_vocab_support import run_round_one, stays_claim


def result(tmp_path):
    rnd = run_round_one(tmp_path, flag=("title",), title="Testprogramm studieren: Jetzt 100 % Jobgarantie")
    return not stays_claim(rnd, "title")
