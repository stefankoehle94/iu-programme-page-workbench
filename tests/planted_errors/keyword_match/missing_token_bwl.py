# PLANTS: keyword "bwl studium" against a text with "Studium" only ("bwl" is missing).
# Must NOT match (every keyword token must be there). result() is True when matched.
from pipeline.build.keyword_match import matches


def result(tmp_path):
    return matches("bwl studium", "Das Studium dauert 36 Monate.")
