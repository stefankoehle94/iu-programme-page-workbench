# PLANTS: set_switch on the overview. The registry Must raise ValueError (the overview has no switch, it is always on).
from tests.registry_support import synced, OVERVIEW


def result(tmp_path):
    root, reg = synced(tmp_path)
    try:
        reg.set_switch(OVERVIEW, False, "turn it off", root=root)
    except ValueError:
        return False
    return True
