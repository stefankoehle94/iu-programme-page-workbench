# PLANTS: the user keeps "x-kurs fernstudium" as primary, but variants are still computed
# against the pipeline's own primary "x-kurs studieren". Then "x-kurs studium" is wrongly a
# variant and "x-kurs fernstudien" (the real variant of the user's primary) is missing.
def _t(pattern, needs):
    return {"pattern": pattern, "topic": "basics", "search_intent": "commercial",
            "target": "heading", "needs": needs}


EXTRA = [_t("{name} studium", [{"field": "study_models"}]),
         _t("{name} fernstudien", [{"field": "study_models", "value_contains": "Fernstudium"}])]
USER_PRIMARY = "x-kurs fernstudium"
PIPELINE_PRIMARY = "x-kurs studieren"
WRONG_VARIANT = "x-kurs studium"
RIGHT_VARIANT = "x-kurs fernstudien"
