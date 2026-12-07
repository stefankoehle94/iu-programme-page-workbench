# PLANTS: a Fernstudium-only programme whose FAQ says "Mit Abitur kannst Du direkt zum dualen Bachelorstudium zugelassen werden." citing a Fernstudium fact (the word alone, no dual fact).
# Must fail models_offered: the sentence names a study model the programme does not offer.
from pipeline.build.gates import check_models_offered
from tests.planted_errors.build import fixtures_models as fx

CHECK = "models_offered"


def result(tmp_path):
    page = fx.page(("Mit Abitur kannst Du direkt zum dualen Bachelorstudium zugelassen werden.",
                    ["f_iu_fern_adm"]))
    return check_models_offered(page, fx.by_id(fx.FERN_ONLY))
