# PLANTS: a fact with model "Duales Studium" and no scope on a page whose model is "Fernstudium". Must be dropped.
FACTS = [{"id": "ok", "model": "Fernstudium"}, {"id": "bad", "model": "Duales Studium"}]
SCOPE, MODEL, FORBIDDEN = "fernstudium", "Fernstudium", {"bad"}
