# PLANTS: the fact of a sibling variant ("fernstudium/120-ects-de") and of another study model's variant ("duales-studium/dms") next to the page's own scope "fernstudium/180-ects-de".
# Must be dropped by facts_for_scope, whatever their model names say (also with children=True).
FACTS = [{"id": "own", "scope": "fernstudium/180-ects-de", "model": "Fernstudium Vollzeit"},
         {"id": "bad_sibling", "scope": "fernstudium/120-ects-de", "model": "Fernstudium Vollzeit"},
         {"id": "bad_other_model", "scope": "duales-studium/dms", "model": "Fernstudium"},
         {"id": "bad_lookalike", "scope": "fernstudium/180-ects-de-x", "model": "Fernstudium"}]
SCOPE, MODEL = "fernstudium/180-ects-de", "Fernstudium"
KEPT = {"own"}
FORBIDDEN = {"bad_sibling", "bad_other_model", "bad_lookalike"}
