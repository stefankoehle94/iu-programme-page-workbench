# PLANTS: a page discovered after the first sync. Its switch Must be "waits" for the user (seed rules unchanged); starting it "on" is the error.
from tests.registry_support import synced, ID3, TSLUG, TREE_LAYERS, V3
from tests.test_page_tree import _layers_file


def result(tmp_path):
    root, reg = synced(tmp_path)
    extra = {"layer": "variant", "scope": V3, "url": "https://www.iu.de/bachelor/baumtest/" + V3 + "/", "model": None}
    _layers_file(root, TSLUG, TREE_LAYERS + [extra])
    reg.sync(TSLUG, root=root)
    return reg.get(ID3, root=root)["switch"]["build"] != "waits"
