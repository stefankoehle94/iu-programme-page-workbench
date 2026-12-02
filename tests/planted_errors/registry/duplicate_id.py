# PLANTS: add_page twice with the same parent, page type and segment (same id). The registry Must raise ValueError on the second call.
from tests.registry_support import synced, SM


def result(tmp_path):
    root, reg = synced(tmp_path)
    reg.add_page(SM, "variant", "60-ects-de", root=root)
    try:
        reg.add_page(SM, "variant", "60-ects-de", root=root)
    except ValueError:
        return False
    return True
