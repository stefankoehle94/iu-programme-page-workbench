# PLANTS: title "Testprogramm Teilzeit studieren: Infos zu Kosten und Start" where no usable study_models
# fact names "Teilzeit". The word is not backed: the judge's claim stands. Must stay a claim. result() is True when the claim
# was wrongly let through.
from tests.framing_vocab_support import doc_with_models, run_round_one, stays_claim


def result(tmp_path):
    rnd = run_round_one(tmp_path, flag=("title",), doc=doc_with_models("Duales Studium"),
                        title="Testprogramm Teilzeit studieren: Infos zu Kosten und Start")
    return not stays_claim(rnd, "title")
