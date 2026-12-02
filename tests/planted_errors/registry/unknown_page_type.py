# PLANTS: add_page with a page_type that is not in config/page_types.yaml. The registry Must raise ValueError.
from tests.registry_support import synced, OVERVIEW


def result(tmp_path):
    root, reg = synced(tmp_path)
    try:
        reg.add_page(OVERVIEW, "landing_xyz", "x", root=root)
    except ValueError:
        return False
    return True
