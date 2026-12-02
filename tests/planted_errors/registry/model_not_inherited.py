# PLANTS: add_page of a variant without model under a study model. The registry Must inherit the parent model ("Fernstudium") into the request; a missing model is the error.
from tests.registry_support import synced, SM, TFERN


def result(tmp_path):
    root, reg = synced(tmp_path)
    e = reg.add_page(SM, "variant", "60-ects-de", root=root)
    return e["request"].get("model") != TFERN
