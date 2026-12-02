# PLANTS: a study-model-scope fact whose model is a time model ("Fernstudium Teilzeit I", scope "fernstudium") offered to its variant page "fernstudium/180-ects-de" (model "Fernstudium").
# Must be kept: a parent-scope fact is kept whatever its model.
FACTS = [{"id": "parent_time_model", "scope": "fernstudium", "model": "Fernstudium Teilzeit I"},
         {"id": "ok", "scope": "fernstudium", "model": "Fernstudium"}]
SCOPE, MODEL = "fernstudium/180-ects-de", "Fernstudium"
KEPT = {"parent_time_model", "ok"}
FORBIDDEN = set()
