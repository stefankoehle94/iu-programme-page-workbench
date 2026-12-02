# PLANTS: sync after add_page when the layers file does not list the added page. The registry Must keep the added page; dropping it is the error.
from tests.registry_support import synced, SM, TSLUG


def result(tmp_path):
    root, reg = synced(tmp_path)
    e = reg.add_page(SM, "variant", "60-ects-de", root=root)
    reg.sync(TSLUG, root=root)
    return reg.get(e["id"], root=root) is None
