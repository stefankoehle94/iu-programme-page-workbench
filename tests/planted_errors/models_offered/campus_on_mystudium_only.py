# PLANTS: a programme whose only dual model is Duales myStudium (like Wirtschaftspsychologie) with "Im Dualen Studium lernst Du vor Ort am IU Campus, mit festen Terminen." citing the IU-wide campus-model fact.
# Must fail models_offered: the IU-wide fact is about the campus model the programme does not offer.
from pipeline.build.gates import check_models_offered
from tests.planted_errors.build import fixtures_models as fx

CHECK = "models_offered"


def result(tmp_path):
    page = fx.page(("Im Dualen Studium lernst Du vor Ort am IU Campus, mit festen Terminen.",
                    ["f_iu_campus"]))
    return check_models_offered(page, fx.by_id(fx.MYSTUDIUM_ONLY))
