# PLANTS: add_page with a request override the page request does not know (colour). The registry Must raise ValueError and write nothing (no entry, no selection, no decision).
from tests.registry_support import synced, SM, TSLUG, decisions
from pipeline import page_selection as ps


def result(tmp_path):
    root, reg = synced(tmp_path)
    before = (reg.pages(TSLUG, root=root), ps.load(TSLUG, root), len(decisions(root)))
    try:
        reg.add_page(SM, "variant", "60-ects-de", colour="red", root=root)
    except ValueError:
        after = (reg.pages(TSLUG, root=root), ps.load(TSLUG, root), len(decisions(root)))
        return after != before          # raised but wrote something: still wrong
    return True
