# PLANTS: Stefan approved one fact and rejected another in the workbench. A new extraction
# run produces the same facts again with fresh statuses. The rerun must keep his decisions.
OLD_DOC = {"programme": "x", "facts": [
    {"id": "f_a", "field": "price", "value": "359 €", "status": "approved",
     "decided_by": "Stefan"},
    {"id": "f_b", "field": "ects", "value": "180", "status": "rejected",
     "decided_by": "Stefan"},
    {"id": "f_c", "field": "nc", "value": "kein NC", "status": "needs_review"},
]}
NEW_DOC = {"programme": "x", "facts": [
    {"id": "f_a", "field": "price", "value": "359 €", "status": "needs_review"},
    {"id": "f_b", "field": "ects", "value": "180", "status": "needs_review"},
    {"id": "f_c", "field": "nc", "value": "kein NC", "status": "auto_accepted"},
    {"id": "f_d", "field": "duration", "value": "36 Monate", "status": "needs_review"},
], "conflicts": [], "gaps": [], "rejected": []}
