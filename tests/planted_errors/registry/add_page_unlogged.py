# PLANTS: add_page that writes no decision. The registry Must log step define, subject page:<id>, action add, who user, evidence {request_id, parent}; no log line is the error.
from tests.registry_support import synced, SM, TSLUG, decisions


def result(tmp_path):
    root, reg = synced(tmp_path)
    e = reg.add_page(SM, "variant", "60-ects-de", root=root)
    hits = [d for d in decisions(root) if d["subject"] == f"page:{e['id']}" and d["action"] == "add"
            and d["evidence"].get("request_id") == e["id"] and d["evidence"].get("parent") == SM]
    return not hits
