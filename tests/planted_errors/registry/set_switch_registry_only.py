# PLANTS: set_switch that changes only the registry. It Must also write data/page_selection (today readers) and log the decision; leaving page_selection on is the error.
from tests.registry_support import synced, ID1, TSLUG, V1
from pipeline import page_selection as ps


def result(tmp_path):
    root, reg = synced(tmp_path)
    reg.set_switch(ID1, False, "user said no", root=root)
    return ps.state(ps.load(TSLUG, root), "variant", V1) != "off"
