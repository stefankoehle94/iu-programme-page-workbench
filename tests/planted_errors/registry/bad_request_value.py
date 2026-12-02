# PLANTS: add_page with an override outside the allowed values (market "XX"). The registry Must raise ValueError (validate()) and write nothing.
from tests.registry_support import synced, SM, TSLUG


def result(tmp_path):
    root, reg = synced(tmp_path)
    before = reg.pages(TSLUG, root=root)
    try:
        reg.add_page(SM, "variant", "60-ects-de", market="XX", root=root)
    except ValueError:
        return reg.pages(TSLUG, root=root) != before
    return True
