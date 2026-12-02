# PLANTS: a programme-wide fact (scope "") of another study model ("Duales Studium") on a Fernstudium variant page; this is the only place the model filter still applies.
# Must be dropped by facts_for_scope.
FACTS = [{"id": "ok", "scope": "", "model": "Fernstudium"}, {"id": "wild", "scope": "", "model": None},
         {"id": "bad", "scope": "", "model": "Duales Studium"}]
SCOPE, MODEL = "fernstudium/180-ects-de", "Fernstudium"
KEPT = {"ok", "wild"}
FORBIDDEN = {"bad"}
