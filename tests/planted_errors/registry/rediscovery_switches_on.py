# PLANTS: a user switches a page off, then discovery runs again (sync). The registry Must keep it off with who "user"; rediscovery turning it back on is the error.
from tests.registry_support import synced, ID1, TSLUG


def result(tmp_path):
    root, reg = synced(tmp_path)
    reg.set_switch(ID1, False, "user said no", root=root)
    reg.sync(TSLUG, root=root)
    sw = reg.get(ID1, root=root)["switch"]
    return not (sw["build"] == "off" and sw["who"] == "user")
