# PLANTS: a sibling study model's fact (scope "duales-studium") offered to the "fernstudium" page. Must be dropped by facts_for_scope.
FACTS = [{"id": "ok", "scope": "fernstudium", "model": "Fernstudium"},
         {"id": "bad", "scope": "duales-studium", "model": "Duales Studium"}]
SCOPE, MODEL, FORBIDDEN = "fernstudium", "Fernstudium", {"bad"}
