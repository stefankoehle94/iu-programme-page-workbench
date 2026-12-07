# PLANTS: a Fernstudium-only programme whose personalised hook alternative says "Studiere dual und verdiene ab Tag 1." (a variant text, no sentence).
# Must fail models_offered: hooks of every interest are checked, not only the page's sentences.
from pipeline.build.gates import check_models_offered
from tests.planted_errors.build import fixtures_models as fx

CHECK = "models_offered"


def result(tmp_path):
    page = fx.page(("Im Fernstudium dauert es 36 Monate.", ["f_dur"]))
    page["hero"] = {"hook": {"text": "Du willst flexibel studieren?"}}
    page["variants"] = {"slots": {"hero_hook": {"alternatives": {
        "geld": {"text": "Studiere dual und verdiene ab Tag 1.", "fact_ids": []}}}}}
    return check_models_offered(page, fx.by_id(fx.FERN_ONLY))
