# PLANTS: keyword "psychologie studieren" checked against the text "Psychotherapie studieren: Infos".
# Must NOT match (the stemmer may not fold two different subjects into one). result() is True when matched.
from pipeline.build.keyword_match import matches


def result(tmp_path):
    return matches("psychologie studieren", "Psychotherapie studieren: Infos")
