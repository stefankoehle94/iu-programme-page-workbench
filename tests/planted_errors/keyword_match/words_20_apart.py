# PLANTS: "Soziale Arbeit" and "Duales Studium" 20 words apart; the keyword "soziale arbeit duales studium".
# Must NOT match with the default max_gap (config keywords.max_gap = 3). result() is True when matched.
from pipeline.build.keyword_match import matches

TEXT = "Soziale Arbeit " + " ".join(f"wort{i}" for i in range(1, 21)) + " Duales Studium"


def result(tmp_path):
    return matches("soziale arbeit duales studium", TEXT)
