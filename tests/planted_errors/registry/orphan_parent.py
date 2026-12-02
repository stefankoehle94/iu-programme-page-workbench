# PLANTS: add_page under a parent id that does not exist. The registry Must raise ValueError (an orphan page has no place in the tree).
from tests.registry_support import synced, TSLUG


def result(tmp_path):
    root, reg = synced(tmp_path)
    try:
        reg.add_page(f"{TSLUG}__variant__nope", "variant", "x", model="Fernstudium", root=root)
    except ValueError:
        return False
    return True
