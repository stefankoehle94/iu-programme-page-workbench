# PLANTS: add_page with the segment 'Foo Bar' (not [a-z0-9]+(-[a-z0-9]+)*). The registry Must raise ValueError.
from tests.registry_support import synced, OVERVIEW, SM


def result(tmp_path):
    root, reg = synced(tmp_path)
    try:
        reg.add_page(SM, "variant", "Foo Bar", root=root)
    except ValueError:
        return False
    return True
