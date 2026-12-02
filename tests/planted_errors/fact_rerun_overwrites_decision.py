# PLANTS: Stefan approved one fact and rejected another in the workbench. A new extraction
# run produces the same facts again with fresh statuses. The rerun must keep his decisions.
# (Decided facts carry url and tier since 2026-12-02: the merge re-checks them against the
# authority rules, and a fact without proof does not survive. They need a real snapshot:
# tests pass the sources_dir fixture, source_id, a quote on that page, a consistent model.)
OLD_DOC = {"programme": "x", "facts": [
    {"id": "f_a", "field": "price", "value": "359 €", "status": "approved",
     "quote": "monatlich 359 €", "model": "vollzeit", "source_id": "src_iu-de_bachelor_x",
     "decided_by": "Stefan", "url": "https://www.iu.de/bachelor/x/", "tier": 1},
    {"id": "f_b", "field": "ects", "value": "180", "status": "rejected",
     "quote": "180 ECTS-Punkte", "model": None, "source_id": "src_iu-de_bachelor_y",
     "decided_by": "Stefan", "url": "https://www.iu.de/bachelor/y/", "tier": 1},
    {"id": "f_c", "field": "nc", "value": "kein NC", "status": "needs_review"},
]}
NEW_DOC = {"programme": "x", "facts": [
    {"id": "f_a", "field": "price", "value": "359 €", "status": "needs_review"},
    {"id": "f_b", "field": "ects", "value": "180", "status": "needs_review"},
    {"id": "f_c", "field": "nc", "value": "kein NC", "status": "auto_accepted"},
    {"id": "f_d", "field": "duration", "value": "36 Monate", "status": "needs_review"},
], "conflicts": [], "gaps": [], "rejected": []}
