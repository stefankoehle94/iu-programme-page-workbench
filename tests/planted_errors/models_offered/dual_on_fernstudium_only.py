# PLANTS: a Fernstudium-only programme (like Psychologie) whose page says "Im Dualen Studium startest Du am 1. Oktober." citing an IU-wide dual-study fact.
# Must fail models_offered: the programme offers no dual study.
from pipeline.build.gates import check_models_offered
from tests.planted_errors.build import fixtures_models as fx

CHECK = "models_offered"


def result(tmp_path):
    page = fx.page(("Im Fernstudium dauert es 36 Monate.", ["f_dur"]),
                   ("Im Dualen Studium startest Du am 1. Oktober.", ["f_iu_dual_start"]))
    return check_models_offered(page, fx.by_id(fx.FERN_ONLY))
