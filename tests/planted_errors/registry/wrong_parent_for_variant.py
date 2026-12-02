# PLANTS: a variant whose parent is the overview instead of its study model. The registry Must set parent to the study_model entry (nearest parent scope).
from tests.registry_support import synced, ID1, SM, TSLUG


def result(tmp_path):
    root, reg = synced(tmp_path)
    return reg.get(ID1, root=root)["parent"] != SM
