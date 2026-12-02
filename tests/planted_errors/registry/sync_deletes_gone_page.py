# PLANTS: a page that disappears from the layers file. sync Must keep its registry entry (never deletes); dropping it is the error.
from tests.registry_support import synced, ID2, TSLUG, TREE_LAYERS, make_troot
from tests.test_page_tree import _layers_file


def result(tmp_path):
    root, reg = synced(tmp_path)
    _layers_file(root, TSLUG, [e for e in TREE_LAYERS if not e["scope"].endswith("120-ects-de")])
    reg.sync(TSLUG, root=root)
    return reg.get(ID2, root=root) is None
